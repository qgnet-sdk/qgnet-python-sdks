"""Check tunnel settings without making any network requests."""

import argparse
import json
from pathlib import Path

from . import Tunnel, compare_allowlist


def main() -> None:
    parser = argparse.ArgumentParser(description="Check QG.NET tunnel configuration locally.")
    parser.add_argument("--area", help="global HTTP area code")
    parser.add_argument("--channel", help="session label")
    parser.add_argument("--ttl", type=int, help="session time in seconds")
    parser.add_argument("--snapshot", type=Path, help="whitelist JSON file")
    parser.add_argument("--expected", type=Path, help="text file containing one IP per line")
    args = parser.parse_args()
    if bool(args.snapshot) != bool(args.expected):
        parser.error("--snapshot and --expected must be used together")
    try:
        tunnel = Tunnel.from_env()
        tunnel.as_requests_proxies(area=args.area, channel=args.channel, ttl=args.ttl)
        result = {"config": "valid", "auth": "credentials" if tunnel.username else "allowlist"}
        if args.snapshot and args.expected:
            body = json.loads(args.snapshot.read_text(encoding="utf-8-sig"))
            required = [
                x
                for x in args.expected.read_text(encoding="utf-8-sig").splitlines()
                if x.strip()
            ]
            diff = compare_allowlist(required, body)
            result.update(missing=len(diff.missing), unexpected=len(diff.unexpected))
            print(json.dumps(result))
            if not diff.matches:
                parser.exit(1)
        else:
            print(json.dumps(result))
    except (OSError, UnicodeError, json.JSONDecodeError):
        parser.exit(2, "Cannot read the UTF-8 input files. Check paths and JSON syntax.\n")
    except (TypeError, ValueError) as e:
        parser.exit(2, f"{e}\n")
