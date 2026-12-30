"""Synchronous HTTPS client for the QG.NET shared proxy API."""

from __future__ import annotations

import http.client
import json
import math
import os
import re
from urllib.parse import urlencode

from .errors import APIError, ResponseError, TransportError
from .models import Channels, Proxy, Resource, _number

_HOST = "share.proxy.qg.net"
_MAX_BYTES = 8 * 1024 * 1024
Area = int | str | list[int | str] | tuple[int | str, ...]


def _areas(value: Area) -> str:
    if isinstance(value, str):
        codes = value.split(",")
    elif isinstance(value, (tuple, list)):
        codes = list(value)
    else:
        codes = [value]
    if not codes or any(
        not isinstance(code, (str, int)) or not re.fullmatch("[0-9]{6}", str(code).strip())
        for code in codes
    ):
        raise ValueError("Use six-digit area codes.")
    return ",".join(str(code).strip() for code in codes)


def _rows(data: object) -> list[dict]:
    if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
        raise ResponseError("Expected an array of records.")
    return data


def _decode(status: int, body: bytes, key: str) -> object:
    try:
        result = json.loads(body)
    except (ValueError, RecursionError):
        raise ResponseError(f"Expected a JSON response (HTTP {status}).") from None
    if not isinstance(result, dict):
        raise ResponseError("Expected a JSON object.")
    code = result.get("code")
    if not isinstance(code, str) or not re.fullmatch(r"[A-Z][A-Z0-9_]{0,79}", code):
        raise ResponseError(f"Missing or invalid response code (HTTP {status}).")
    if code != "SUCCESS":
        # Error messages and URLs can echo credentials. Only use short, validated fields.
        rid = result.get("request_id")
        if (
            not isinstance(rid, str)
            or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", rid)
            or key in rid
        ):
            rid = None
        raise APIError("API_ERROR" if key in code else code, rid, status)
    if not 200 <= status < 300 or "data" not in result:
        raise ResponseError(f"Invalid success response (HTTP {status}).")
    return result["data"]


class Client:
    """One product key per client. The key defaults to QGNET_KEY."""

    __slots__ = ("_key", "_timeout")

    def __init__(self, key: str | None = None, *, timeout: float = 10.0):
        if key is None:
            key = os.environ.get("QGNET_KEY")
        if not isinstance(key, str) or not key.strip():
            raise ValueError("Set QGNET_KEY or pass a product key to Client().")
        if (
            isinstance(timeout, bool)
            or not isinstance(timeout, (float, int))
            or not math.isfinite(timeout)
            or timeout <= 0
        ):
            raise ValueError("timeout must be a positive number of seconds.")
        self._key = key.strip()
        self._timeout = timeout

    def _call(self, path: str, **params: str | int) -> object:
        # A /get request can spend quota. Never retry or follow redirects automatically.
        query = urlencode({"key": self._key, **params})
        conn = http.client.HTTPSConnection(_HOST, timeout=self._timeout)
        try:
            conn.request("GET", f"/{path}?{query}", headers={"Accept": "application/json"})
            response = conn.getresponse()
            status = response.status
            if 300 <= status < 400:
                raise ResponseError("Refused an API redirect.")
            body = response.read(_MAX_BYTES + 1)
        except (OSError, http.client.HTTPException):
            raise TransportError(
                "QG.NET HTTPS request failed. Check quota before retrying."
            ) from None
        finally:
            conn.close()
        if len(body) > _MAX_BYTES:
            raise ResponseError("API response exceeds 8 MiB.")
        return _decode(status, body, self._key)

    def active(self) -> list[Proxy]:
        """Read the IPs currently held on a short-lived channel plan."""
        return [Proxy._parse(row) for row in _rows(self._call("query"))]

    def channels(self) -> Channels:
        """Read channel capacity without allocating addresses."""
        data = self._call("channels")
        if not isinstance(data, dict):
            raise ResponseError("Expected channel counters.")
        total, idle = _number(data, "total"), _number(data, "idle")
        if idle > total:
            raise ResponseError("Idle channels exceed capacity.")
        return Channels(total, idle)

    def balance(self) -> int:
        """Return the remaining extraction count for the plan's current window."""
        data = self._call("balance")
        if not isinstance(data, dict):
            raise ResponseError("Expected a balance object.")
        return _number(data, "balance")

    def resources(self, *, available_only: bool = False) -> list[Resource]:
        """List regions and providers, optionally hiding unavailable combinations."""
        if type(available_only) is not bool:
            raise ValueError("available_only must be a boolean.")
        rows = [Resource._parse(row) for row in _rows(self._call("resources"))]
        return [row for row in rows if row.available or not available_only]

    def extract(
        self,
        num: int = 1,
        *,
        area: Area | None = None,
        area_ex: Area | None = None,
        isp: int = 0,
        distinct: bool = False,
    ) -> list[Proxy]:
        """Request short-lived proxies once. This can consume product quota."""
        if type(num) is not int or num < 1:
            raise ValueError("num must be a positive integer.")
        if type(isp) is not int or isp not in (0, 1, 2, 3):
            raise ValueError("isp must be 0, 1, 2 or 3.")
        if type(distinct) is not bool:
            raise ValueError("distinct must be a boolean.")
        params: dict[str, str | int] = {
            "num": num,
            "isp": isp,
            "distinct": str(distinct).lower(),
        }
        if area is not None:
            params["area"] = _areas(area)
        if area_ex is not None:
            params["area_ex"] = _areas(area_ex)
        return [Proxy._parse(row) for row in _rows(self._call("get", **params))]
