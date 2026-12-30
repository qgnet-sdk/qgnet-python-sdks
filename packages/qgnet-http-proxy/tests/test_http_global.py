import json
import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from qgnet_http_proxy import Client, ProxyError

BASE = {
    "server": "192.0.2.5:8080",
    "proxy_ip": "198.51.100.7",
    "area": "新加坡",
    "deadline": "2099-02-01 20:00:00",
}
COUNTRY = {"area": "美国", "area_code": 990100, "country": "US", "available": True}
KEY = "example&local"


class TestGlobal(unittest.TestCase):
    def setUp(self):
        net = patch("http.client.HTTPSConnection")
        self.con = net.start()
        self.addCleanup(net.stop)
        self.socket = self.con.return_value
        self.res = self.socket.getresponse.return_value
        self.res.status = 200
        self.client = Client(KEY)

    def set_data(self, data):
        self.res.read.return_value = json.dumps({"code": "SUCCESS", "data": data}).encode()

    def test_filter(self):
        self.set_data([COUNTRY, {**COUNTRY, "available": False}])
        rows = self.client.countries(available_only=True)
        self.assertEqual([x.country for x in rows], ["US"])
        self.con.assert_called_once_with("overseas.proxy.qg.net", timeout=10)
        self.assertEqual(
            self.socket.request.call_args.args[1], "/resources?key=example%26local"
        )

    def test_capacity(self):
        self.set_data({"total": 7, "idle": 0})
        self.assertEqual(self.client.capacity().idle, 0)
        self.set_data({"total": 7, "idle": 8})
        with self.assertRaises(ProxyError):
            self.client.capacity()

    def test_active(self):
        self.set_data([BASE])
        item = self.client.active()[0]
        self.assertEqual(item.deadline.utcoffset().total_seconds(), 28800)
        self.assertEqual(item.as_requests_proxies()["https"], "http://192.0.2.5:8080")
        self.assertIn(
            "me:a%40b@", item.as_requests_proxies(username="me", password="a@b")["http"]
        )
        with self.assertRaises(ValueError):
            item.as_requests_proxies(username="me")

    def test_acquire(self):
        self.set_data([BASE])
        self.client.acquire(2, area=["us", "US", 990200], exclude="SG")
        uri = urlsplit(self.socket.request.call_args.args[1])
        self.assertEqual(uri.path, "/get")
        self.assertEqual(
            parse_qs(uri.query),
            {"key": [KEY], "area": ["US,990200"], "area_ex": ["SG"], "num": ["2"]},
        )

    def test_parameters(self):
        for kw in [
            {"num": 0},
            {"area": "1234"},
            {"area": "us", "exclude": "US"},
            {"exclude": []},
            {"area": "US+&num=9"},
        ]:
            with self.assertRaises(ValueError):
                self.client.acquire(**kw)
        self.con.assert_not_called()

    def test_expiry(self):
        self.set_data([{**BASE, "deadline": "2000-01-01 10:00:00"}])
        with self.assertRaises(ValueError):
            self.client.active()[0].as_requests_proxies()

    def test_errors(self):
        self.res.status = 403
        self.res.read.return_value = json.dumps(
            {"code": "API_AUTH_DENY", "message": KEY, "request_id": "abc"}
        ).encode()
        with self.assertRaises(ProxyError) as error:
            self.client.active()
        self.assertEqual(error.exception.request_id, "abc")
        self.assertNotIn(KEY, str(error.exception))

    def test_config(self):
        with patch.dict(os.environ, {"QGNET_HTTP_KEY": KEY}):
            self.assertNotIn(KEY, repr(Client()))
        for arg in ["", "  "]:
            with self.assertRaises(ValueError):
                Client(arg)
        for t in [True, -4, float("nan")]:
            with self.assertRaises(ValueError):
                Client("demo", timeout=t)

    def test_transport(self):
        self.socket.request.side_effect = TimeoutError(KEY)
        with self.assertRaises(ProxyError) as error:
            self.client.acquire()
        self.socket.request.assert_called_once()
        self.socket.close.assert_called_once()
        self.assertNotIn(KEY, str(error.exception))

    def test_reject_malformed_data(self):
        for item in [None, {**BASE, "server": "u@wrong:50"}, {**BASE, "deadline": "soon"}]:
            self.set_data([item])
            with self.assertRaises(ProxyError):
                self.client.active()
        self.set_data([{**COUNTRY, "available": "false"}])
        with self.assertRaises(ProxyError):
            self.client.countries()
        self.res.status = 302
        with self.assertRaises(ProxyError):
            self.client.countries()
