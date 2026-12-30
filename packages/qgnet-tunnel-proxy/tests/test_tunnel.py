import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import unquote, urlsplit

from qgnet_tunnel_proxy import Tunnel, compare_allowlist
from qgnet_tunnel_proxy.cli import main

SERVER = "tunnel.example:8080"
SNAP = {"Code": 0, "Num": 2, "Data": ["192.0.2.10", "2001:db8::1"]}


class TestTunnel(unittest.TestCase):
    def test_allowlist(self):
        mapping = Tunnel(SERVER).as_requests_proxies()
        self.assertEqual(mapping, {"http": "http://" + SERVER, "https": "http://" + SERVER})

    def test_invalid_hosts(self):
        for s in [
            "",
            ":",
            "example:0",
            "example:65536",
            "http://name:33",
            "u:p@name:33",
            "example..com:33",
            "1.256.1.1:8080",
            "host:8000?arg=1",
            "a.b:9/path",
        ]:
            with self.assertRaises(ValueError):
                Tunnel(s)
        self.assertTrue(Tunnel("[2001:db8::1]:8080").as_requests_proxies())

    def test_credentials(self):
        entry = Tunnel(SERVER, "user@test", "secret/?#")
        self.assertNotIn("secret", repr(entry))
        self.assertNotIn("user@test", repr(entry))
        url = urlsplit(entry.as_requests_proxies()["http"])
        self.assertEqual(unquote(url.username), "user@test")
        self.assertEqual(unquote(url.password), "secret/?#")
        for args in [(None, "demo"), ("x", None), ("x:y", "p"), ("", "p")]:
            with self.assertRaises(ValueError):
                Tunnel(SERVER, *args)

    def test_tag(self):
        t = Tunnel(SERVER, "user", "password")
        url = t.as_requests_proxies(channel="order-1", ttl=20)["https"]
        self.assertEqual(url, "http://user:password:order-1:20@" + SERVER)

    def test_global(self):
        t = Tunnel(SERVER, "user", "password")
        self.assertEqual(
            t.as_requests_proxies(area="990100")["http"],
            "http://user:password:A990100@" + SERVER,
        )

    def test_wrong_options(self):
        t = Tunnel(SERVER, "x", "y")
        for opts in [
            {"area": "US"},
            {"ttl": 10},
            {"channel": "t"},
            {"channel": "t", "ttl": True},
            {"channel": "bad:channel", "ttl": 10},
            {"channel": "test", "ttl": 10, "area": 990100},
        ]:
            with self.assertRaises(ValueError):
                t.as_requests_proxies(**opts)
        with self.assertRaises(ValueError):
            Tunnel(SERVER).as_requests_proxies(area=990100)

    def test_env(self):
        with patch.dict(os.environ, {"QGNET_TUNNEL_SERVER": SERVER}, clear=True):
            self.assertEqual(Tunnel.from_env(), Tunnel(SERVER))

    def test_diff(self):
        self.assertTrue(compare_allowlist(["192.0.2.10", "2001:0db8::1"], SNAP).matches)
        diff = compare_allowlist(["192.0.2.10", "192.0.2.11"], SNAP)
        self.assertEqual(diff.missing, ("192.0.2.11",))
        self.assertEqual(diff.unexpected, ("2001:db8::1",))

    def test_incomplete(self):
        for change in [
            {"Code": -1},
            {"Num": 1},
            {"Data": None},
            {"Data": ["bad", "192.0.2.9"]},
        ]:
            with self.assertRaises(ValueError):
                compare_allowlist([], {**SNAP, **change})
        with self.assertRaises(TypeError):
            compare_allowlist("192.0.2.10", SNAP)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as d:
            file = Path(d) / "list.json"
            expected = Path(d) / "wanted.txt"
            file.write_text(json.dumps(SNAP), encoding="utf8")
            expected.write_text("192.0.2.10", encoding="utf8")
            args = ["cli", "--expected", str(expected), "--snapshot", str(file)]
            with (
                patch.dict(os.environ, {"QGNET_TUNNEL_SERVER": SERVER}, clear=True),
                patch("sys.argv", args),
                patch("builtins.print") as out,
                self.assertRaises(SystemExit) as result,
            ):
                main()
            self.assertEqual(result.exception.code, 1)
            self.assertEqual(json.loads(out.call_args.args[0])["unexpected"], 1)
            self.assertNotIn("192.0.2.", str(out.call_args))
