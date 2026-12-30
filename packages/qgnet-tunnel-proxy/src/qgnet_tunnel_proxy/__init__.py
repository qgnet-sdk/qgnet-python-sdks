"""Offline configuration and allowlist checks for QG.NET tunnel endpoints."""

import os
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from ipaddress import IPv6Address, ip_address
from urllib.parse import quote, urlsplit

__all__ = ["AllowlistDiff", "Tunnel", "compare_allowlist"]


def _validate(server: str) -> None:
    if not isinstance(server, str) or not re.fullmatch(
        r"(?:[a-zA-Z0-9.-]+|\[[a-fA-F0-9:.]+\]):[0-9]{1,5}", server
    ):
        raise ValueError(
            "Use the tunnel host and port only, without scheme, path or credentials"
        )
    try:
        addr = urlsplit("//" + server)
        if not addr.hostname or not addr.port:
            raise ValueError
        name = addr.hostname
        if server.startswith("["):
            IPv6Address(name)
        elif re.fullmatch("[0-9.]+", name):
            ip_address(name)
        elif len(name) > 253 or any(
            not re.fullmatch("[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
            for part in name.split(".")
        ):
            raise ValueError
    except ValueError:
        raise ValueError("Invalid tunnel host or port") from None


def _credential(text: str) -> bool:
    return (
        isinstance(text, str) and bool(text.strip()) and all(32 <= ord(c) < 127 for c in text)
    )


@dataclass(frozen=True, slots=True)
class Tunnel:
    """An HTTP tunnel. Authentication is separate from any website or API key."""

    server: str
    username: str | None = field(default=None, repr=False)
    password: str | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        _validate(self.server)
        if (self.username is not None or self.password is not None) and (
            not _credential(self.username)
            or not _credential(self.password)
            or ":" in self.username
        ):
            raise ValueError(
                "Provide both printable ASCII credentials, without colons in the username"
            )

    @classmethod
    def from_env(cls) -> "Tunnel":
        """Read one tunnel using QGNET_TUNNEL_SERVER and optional USER/PASSWORD."""
        return cls(
            os.getenv("QGNET_TUNNEL_SERVER", ""),
            os.getenv("QGNET_TUNNEL_USER"),
            os.getenv("QGNET_TUNNEL_PASSWORD"),
        )

    def as_requests_proxies(
        self,
        *,
        channel: str | None = None,
        ttl: int | None = None,
        area: int | str | None = None,
    ) -> dict[str, str]:
        """Build a Requests mapping offline. Treat returned URLs as secrets."""
        if area is not None and (channel is not None or ttl is not None):
            raise ValueError("Use one supported mode at a time")
        if (channel is None) != (ttl is None):
            raise ValueError("Provide both channel and ttl")
        suffix = ""
        if channel is not None:
            if not isinstance(channel, str) or not re.fullmatch("[a-zA-Z0-9_-]+", channel):
                raise ValueError("Use a channel label of letters, digits, '-' or '_'")
            if type(ttl) is not int or ttl < 1:
                raise ValueError("ttl must be a positive number of seconds")
            suffix = f":{channel}:{ttl}"
        elif area is not None:
            if not re.fullmatch("[0-9]{6}", str(area)):
                raise ValueError("Use a six-digit QG.NET global area code")
            suffix = f":A{area}"
        if suffix and self.username is None:
            raise ValueError("This mode requires proxy credentials")
        auth = ""
        if self.username is not None and self.password is not None:
            if suffix and ":" in self.password:
                raise ValueError("Mode parameters require a password without colons")
            auth = (
                quote(self.username, safe="")
                + ":"
                + quote(self.password, safe="")
                + suffix
                + "@"
            )
        url = "http://" + auth + self.server
        return {"http": url, "https": url}


@dataclass(frozen=True, slots=True)
class AllowlistDiff:
    """Normalized, sorted entries for reconciliation. No remote changes."""

    missing: tuple[str, ...]
    unexpected: tuple[str, ...]

    @property
    def matches(self) -> bool:
        return not self.missing and not self.unexpected


def _normalize(items: Iterable[str]) -> set[str]:
    if isinstance(items, (str, bytes, Mapping)):
        raise TypeError("Pass a collection of individual IP addresses")
    result = set()
    for item in items:
        if not isinstance(item, str) or "%" in item:
            raise ValueError("Invalid IP address")
        try:
            result.add(str(ip_address(item.strip())))
        except ValueError:
            raise ValueError("Invalid IP address in allowlist") from None
    return result


def compare_allowlist(expected: Iterable[str], snapshot: Mapping[str, object]) -> AllowlistDiff:
    """Compare desired addresses with the Code/Num/Data whitelist JSON response."""
    if not isinstance(snapshot, Mapping):
        raise TypeError("Expected a whitelist response object")
    code = snapshot.get("Code")
    rows = snapshot.get("Data")
    count = snapshot.get("Num")
    if (
        type(code) is not int
        or code != 0
        or not isinstance(rows, list)
        or type(count) is not int
        or count != len(rows)
    ):
        raise ValueError("Expected a successful, complete whitelist response")
    desired = _normalize(expected)
    actual = _normalize(rows)
    return AllowlistDiff(tuple(sorted(desired - actual)), tuple(sorted(actual - desired)))
