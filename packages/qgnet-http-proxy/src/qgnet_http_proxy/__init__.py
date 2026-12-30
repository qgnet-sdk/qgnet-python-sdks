"""QG.NET global HTTP proxy channel client."""

import http.client
import ipaddress
import json
import math
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, urlencode, urlsplit

__all__ = ["Capacity", "Client", "Country", "Endpoint", "ProxyError"]


class ProxyError(Exception):
    """A sanitized API, protocol or network failure."""

    def __init__(self, code: str, request_id: str | None = None):
        self.code = code
        self.request_id = request_id
        super().__init__(code if not request_id else f"{code} (request_id={request_id})")


@dataclass(frozen=True, slots=True)
class Country:
    country: str
    area_code: int
    area: str
    available: bool


@dataclass(frozen=True, slots=True)
class Capacity:
    total: int
    idle: int


@dataclass(frozen=True, slots=True)
class Endpoint:
    server: str
    proxy_ip: str
    area: str
    deadline: datetime

    def __post_init__(self) -> None:
        if not re.fullmatch(r"(?:[a-zA-Z0-9.-]+|\[[0-9a-fA-F:]+\]):[0-9]{1,5}", self.server):
            raise ValueError("Expected a host and port")
        parsed = urlsplit("//" + self.server)
        if not parsed.hostname or not parsed.port or self.deadline.utcoffset() is None:
            raise ValueError("Invalid server or naive deadline")
        ipaddress.ip_address(self.proxy_ip)

    def is_expired(self) -> bool:
        return datetime.now(timezone.utc) >= self.deadline

    def as_requests_proxies(
        self, *, username: str | None = None, password: str | None = None
    ) -> dict[str, str]:
        """Return a sensitive mapping for Requests using the service address."""
        if self.is_expired():
            raise ValueError("Proxy has expired")
        auth = ""
        if username is not None or password is not None:
            if not username or not password or ":" in username:
                raise ValueError("Provide both credentials and a username without colons")
            auth = quote(username, safe="") + ":" + quote(password, safe="") + "@"
        url = "http://" + auth + self.server
        return {"http": url, "https": url}


def _number(data: dict, field: str) -> int:
    n = data.get(field)
    if type(n) is not int or n < 0:
        raise ProxyError("INVALID_RESPONSE")
    return n


def _text(data: dict, field: str) -> str:
    value = data.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ProxyError("INVALID_RESPONSE")
    return value


def _rows(data: object) -> list[dict]:
    if not isinstance(data, list) or any(not isinstance(item, dict) for item in data):
        raise ProxyError("INVALID_RESPONSE")
    return data


def _endpoints(data: object) -> list[Endpoint]:
    endpoints = []
    for row in _rows(data):
        try:
            dt = datetime.strptime(_text(row, "deadline"), "%Y-%m-%d %H:%M:%S")
            endpoints.append(
                Endpoint(
                    _text(row, "server"),
                    _text(row, "proxy_ip"),
                    _text(row, "area"),
                    dt.replace(tzinfo=timezone(timedelta(hours=8))),
                )
            )
        except ValueError:
            raise ProxyError("INVALID_ENDPOINT") from None
    return endpoints


def _codes(items: str | int | Iterable[str | int]) -> str:
    if isinstance(items, str):
        items = items.split(",")
    elif isinstance(items, int):
        items = [items]
    result = []
    for item in items:
        value = str(item).strip().upper()
        if not re.fullmatch(r"[A-Z]{2}|[0-9]{6}", value):
            raise ValueError("Expected two letters or a six-digit QG.NET code")
        if value not in result:
            result.append(value)
    if not result:
        raise ValueError("Empty country selection")
    return ",".join(result)


class Client:
    """Client for overseas.proxy.qg.net. No implicit allocation or retries."""

    __slots__ = ("_key", "_timeout")

    def __init__(self, key: str | None = None, *, timeout: float = 10.0):
        if key is None:
            key = os.getenv("QGNET_HTTP_KEY")
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Set QGNET_HTTP_KEY to your global HTTP product key")
        if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("Expected a positive timeout")
        self._key = key.strip()
        self._timeout = timeout

    def _request(self, path: str, **kwargs: str) -> object:
        query = urlencode({"key": self._key, **kwargs})
        conn = http.client.HTTPSConnection("overseas.proxy.qg.net", timeout=self._timeout)
        try:
            conn.request(
                "GET", "/" + path + "?" + query, headers={"Accept": "application/json"}
            )
            response = conn.getresponse()
            if 300 <= response.status < 400:
                raise ProxyError("REDIRECT_REFUSED")
            body = response.read(4194305)
            if len(body) > 4194304:
                raise ProxyError("RESPONSE_TOO_LARGE")
            data = json.loads(body)
        except (OSError, http.client.HTTPException):
            raise ProxyError("NETWORK_ERROR") from None
        except (ValueError, RecursionError):
            raise ProxyError("INVALID_RESPONSE") from None
        finally:
            conn.close()
        if not isinstance(data, dict):
            raise ProxyError("INVALID_RESPONSE")
        code = data.get("code")
        if code != "SUCCESS":
            rid = data.get("request_id")
            if (
                not isinstance(code, str)
                or not re.fullmatch("[A-Z_0-9]{1,80}", code)
                or self._key in code
            ):
                raise ProxyError("INVALID_RESPONSE")
            if (
                not isinstance(rid, str)
                or not re.fullmatch("[a-zA-Z0-9_-]{1,120}", rid)
                or self._key in rid
            ):
                rid = None
            raise ProxyError(code, rid)
        if not 200 <= response.status < 300 or "data" not in data:
            raise ProxyError("INVALID_RESPONSE")
        return data["data"]

    def countries(self, *, available_only: bool = False) -> list[Country]:
        if type(available_only) is not bool:
            raise ValueError("available_only must be boolean")
        rows = []
        for item in _rows(self._request("resources")):
            flag = item.get("available")
            if type(flag) is not bool:
                raise ProxyError("INVALID_RESPONSE")
            row = Country(
                _text(item, "country"), _number(item, "area_code"), _text(item, "area"), flag
            )
            if not available_only or flag:
                rows.append(row)
        return rows

    def active(self) -> list[Endpoint]:
        """Read existing allocations without requesting new ones."""
        return _endpoints(self._request("query"))

    def capacity(self) -> Capacity:
        data = self._request("channels")
        if not isinstance(data, dict):
            raise ProxyError("INVALID_RESPONSE")
        counts = Capacity(_number(data, "total"), _number(data, "idle"))
        if counts.idle > counts.total:
            raise ProxyError("INVALID_RESPONSE")
        return counts

    def acquire(
        self,
        num: int = 1,
        *,
        area: str | int | Iterable[str | int] | None = None,
        exclude: str | int | Iterable[str | int] | None = None,
    ) -> list[Endpoint]:
        """Allocate explicitly. This can consume quota. Never retried automatically."""
        if type(num) is not int or num < 1:
            raise ValueError("num must be a positive integer")
        params = {"num": str(num)}
        if area is not None:
            params["area"] = _codes(area)
        if exclude is not None:
            params["area_ex"] = _codes(exclude)
        if (
            area is not None
            and exclude is not None
            and set(params["area"].split(",")) & set(params["area_ex"].split(","))
        ):
            raise ValueError("Included and excluded codes overlap")
        return _endpoints(self._request("get", **params))
