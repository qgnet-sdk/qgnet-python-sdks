import json
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from qgnet_proxy import Client, Proxy, ResponseError, summarize


class StatusTest(unittest.TestCase):
    def test_counters(self):
        with patch.object(Client, "_call", return_value={"total": 10, "idle": 7}) as call:
            self.assertEqual(Client("sample").channels().used, 3)
            call.assert_called_once_with("channels")

    def test_invalid_counts(self):
        for wrong in [{"total": 1, "idle": 2}, {"total": True, "idle": 0}, None]:
            with (
                patch.object(Client, "_call", return_value=wrong),
                self.assertRaises(ResponseError),
            ):
                Client("sample").channels()

    def test_query(self):
        with patch.object(Client, "_call", return_value=[]) as call:
            self.assertEqual(Client("sample").active(), [])
            call.assert_called_once_with("query")

    def test_boundaries(self):
        now = datetime(2030, 1, 1, tzinfo=timezone.utc)
        ps = [
            Proxy("example.com:80", "192.0.2.3", "City", "ISP", now + timedelta(seconds=i))
            for i in (-3, 0, 60, 61)
        ]
        self.assertEqual(
            summarize(ps, at=now), {"total": 4, "expired": 2, "expiring": 1, "remaining": 1}
        )
        self.assertEqual(summarize(ps, at=now, within=0)["expiring"], 0)

    def test_invalid_window(self):
        for n in (-1, True, 0.5):
            with self.assertRaises(ValueError):
                summarize([], within=n)
        with self.assertRaises(ValueError):
            summarize([], at=datetime(2026, 1, 1))

    def test_cli(self):
        from qgnet_proxy.status import main

        with (
            patch("sys.argv", ["ip-status"]),
            patch.dict("os.environ", {"QGNET_KEY": "offline-only"}),
            patch.object(Client, "_call", side_effect=[{"total": 4, "idle": 1}, []]),
            patch("builtins.print") as output,
        ):
            main()
            self.assertEqual(json.loads(output.call_args.args[0])["channels"]["used"], 3)
