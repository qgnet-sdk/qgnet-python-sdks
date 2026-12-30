"""Read-only channel and proxy IP reporting."""

import argparse
import json
import os
from collections.abc import Iterable
from datetime import datetime, timezone
from getpass import getpass

from .client import Client
from .errors import QGError
from .models import Proxy


def summarize(
    proxies: Iterable[Proxy], *, within: int = 60, at: datetime | None = None
) -> dict[str, int]:
    """Count expired, soon-to-expire and other entries at one point in time."""
    if type(within) is not int or within < 0:
        raise ValueError("within must be a non-negative number of seconds")
    now = datetime.now(timezone.utc) if at is None else at
    if now.utcoffset() is None:
        raise ValueError("at must be timezone-aware")
    counts = dict.fromkeys(("total", "expired", "expiring", "remaining"), 0)
    for proxy in proxies:
        seconds = (proxy.deadline - now).total_seconds()
        counts["total"] += 1
        category = (
            "expired" if seconds <= 0 else ("expiring" if seconds <= within else "remaining")
        )
        counts[category] += 1
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Read QG.NET channel and IP expiry counts.")
    parser.add_argument(
        "--within", type=int, default=60, help="expiry window in seconds (default 60)"
    )
    args = parser.parse_args()
    if args.within < 0:
        parser.error("--within must be non-negative")
    try:
        client = Client(os.getenv("QGNET_KEY") or getpass("QG.NET product key: "))
        ch = client.channels()
        print(
            json.dumps(
                {
                    "channels": {"total": ch.total, "idle": ch.idle, "used": ch.used},
                    "ips": summarize(client.active(), within=args.within),
                }
            )
        )
    except (QGError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
