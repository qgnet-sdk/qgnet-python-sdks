"""Public value objects for proxy endpoints and advertised availability."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from ipaddress import ip_address
from urllib.parse import quote, urlsplit

from .errors import ResponseError

CHINA_TIME = timezone(timedelta(hours=8))


@dataclass(frozen=True, slots=True)
class Channels:
    """Channel counters from a single snapshot."""

    total: int
    idle: int

    @property
    def used(self) -> int:
        return self.total - self.idle


def _text(obj: dict, name: str) -> str:
    value = obj.get(name)
    if not isinstance(value, str) or not value.strip():
        raise ResponseError(f"Missing or invalid field: {name}")
    return value


def _number(obj: dict, name: str) -> int:
    value = obj.get(name)
    if type(value) is not int or value < 0:
        raise ResponseError(f"Invalid number: {name}")
    return value


def _validate_server(server: str) -> None:
    if not re.fullmatch(r"(?:[a-zA-Z0-9.-]+|\[[a-fA-F0-9:]+\]):[0-9]{1,5}", server):
        raise ValueError("Expected a proxy host and port.")
    addr = urlsplit("//" + server)
    if not addr.hostname or not addr.port:
        raise ValueError("Invalid proxy address.")


@dataclass(frozen=True, slots=True)
class Proxy:
    """Use server for connections. proxy_ip is the egress IP."""

    server: str
    proxy_ip: str
    area: str
    isp: str
    deadline: datetime

    def __post_init__(self) -> None:
        _validate_server(self.server)
        ip_address(self.proxy_ip)
        if self.deadline.utcoffset() is None:
            raise ValueError("Expected a timezone-aware deadline.")

    @classmethod
    def _parse(cls, row: dict) -> Proxy:
        try:
            deadline = datetime.strptime(_text(row, "deadline"), "%Y-%m-%d %H:%M:%S")
            return cls(
                _text(row, "server"),
                _text(row, "proxy_ip"),
                _text(row, "area"),
                _text(row, "isp"),
                deadline.replace(tzinfo=CHINA_TIME),
            )
        except ValueError:
            raise ResponseError("Invalid proxy endpoint, egress IP or deadline.") from None

    def is_expired(self, at: datetime | None = None) -> bool:
        """Check at the current time or at another timezone-aware instant."""
        now = datetime.now(timezone.utc) if at is None else at
        if now.utcoffset() is None:
            raise ValueError("Use a timezone-aware datetime.")
        return now >= self.deadline

    def as_requests_proxies(
        self, *, username: str | None = None, password: str | None = None
    ) -> dict[str, str]:
        """Build a Requests mapping for an HTTP proxy. Keep this mapping private."""
        if self.is_expired():
            raise ValueError("The proxy has expired.")
        auth = ""
        if username is not None or password is not None:
            if not username or not password:
                raise ValueError("Provide both proxy username and password.")
            auth = f"{quote(username, safe='')}:{quote(password, safe='')}@"
        url = f"http://{auth}{self.server}"
        return {"http": url, "https": url}


@dataclass(frozen=True, slots=True)
class Resource:
    """Availability for one area and ISP at the time of the call."""

    area: str
    area_code: int
    isp: str
    isp_code: int
    available: bool

    @classmethod
    def _parse(cls, row: dict) -> Resource:
        if type(row.get("available")) is not bool:
            raise ResponseError("Invalid availability flag.")
        return cls(
            _text(row, "area"),
            _number(row, "area_code"),
            _text(row, "isp"),
            _number(row, "isp_code"),
            row["available"],
        )
