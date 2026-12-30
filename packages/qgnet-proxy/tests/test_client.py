"""Offline contract tests. No account or network needed."""

import json
import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from qgnet_proxy import APIError, Client, ResponseError, TransportError

KEY = "test+key&only"
PROXY = {
    "server": "192.0.2.2:8080",
    "proxy_ip": "198.51.100.1",
    "area": "福建省泉州市",
    "isp": "电信",
    "deadline": "2099-10-10 08:00:00",
}
REGION = {
    "area": "福建省泉州市",
    "area_code": 350500,
    "isp": "电信",
    "isp_code": 1,
    "available": True,
}


class Tests(unittest.TestCase):
    def setUp(self):
        mocked = patch("qgnet_proxy.client.http.client.HTTPSConnection")
        self.connection = mocked.start()
        self.addCleanup(mocked.stop)
        self.conn = self.connection.return_value
        self.res = self.conn.getresponse.return_value
        self.res.status = 200
        self.client = Client(KEY)

    def reply(self, data):
        self.res.read.return_value = json.dumps({"code": "SUCCESS", "data": data}).encode()

    def path_and_params(self):
        method, path = self.conn.request.call_args.args
        self.assertEqual(method, "GET")
        url = urlsplit(path)
        self.assertFalse(url.netloc)
        return url.path, parse_qs(url.query, strict_parsing=True)

    def test_environment_and_timeout(self):
        self.reply({"balance": 71})
        with patch.dict(os.environ, {"QGNET_KEY": KEY}):
            c = Client(timeout=3)
            self.assertEqual(c.balance(), 71)
        self.connection.assert_called_once_with("share.proxy.qg.net", timeout=3)
        self.assertEqual(self.path_and_params(), ("/balance", {"key": [KEY]}))
        self.assertNotIn(KEY, repr(c))
        self.conn.close.assert_called_once()

    def test_invalid_setup(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(ValueError):
            Client()
        for key in ["", "  ", 12]:
            with self.assertRaises(ValueError):
                Client(key)
        for timeout in [0, -1.0, True, float("nan"), float("inf")]:
            with self.assertRaises(ValueError):
                Client(KEY, timeout=timeout)
        self.connection.assert_not_called()

    def test_zero_balance(self):
        self.reply({"balance": 0})
        self.assertEqual(self.client.balance(), 0)

    def test_resources(self):
        self.reply([REGION, dict(REGION, available=False, isp="移动", isp_code=2)])
        self.assertEqual(len(self.client.resources()), 2)
        self.assertEqual(self.path_and_params(), ("/resources", {"key": [KEY]}))
        active = self.client.resources(available_only=True)
        self.assertEqual(len(active), 1)
        self.assertEqual((active[0].area_code, active[0].isp), (350500, "电信"))

    def test_extraction(self):
        self.reply([PROXY])
        result = self.client.extract(
            2, area=[350500, "330700"], area_ex="440100, 450000", isp=1, distinct=True
        )
        self.assertEqual(
            self.path_and_params(),
            (
                "/get",
                {
                    "key": [KEY],
                    "area": ["350500,330700"],
                    "area_ex": ["440100,450000"],
                    "isp": ["1"],
                    "num": ["2"],
                    "distinct": ["true"],
                },
            ),
        )
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].proxy_ip, PROXY["proxy_ip"])
        self.assertEqual(result[0].area, PROXY["area"])

    def test_extract_defaults_and_empty_array(self):
        self.reply([])
        self.assertEqual(self.client.extract(), [])
        self.assertEqual(
            self.path_and_params(),
            ("/get", {"key": [KEY], "isp": ["0"], "num": ["1"], "distinct": ["false"]}),
        )

    def test_expiry(self):
        self.reply([PROXY])
        proxy = self.client.extract(area=350500)[0]
        limit = datetime(2099, 10, 10, tzinfo=timezone.utc)
        self.assertEqual(proxy.deadline, limit)
        self.assertFalse(proxy.is_expired(limit - timedelta(seconds=1)))
        self.assertTrue(proxy.is_expired(limit))
        with self.assertRaises(ValueError):
            proxy.is_expired(datetime(2026, 1, 1))
        self.reply([dict(PROXY, deadline="2020-02-12 10:01:02")])
        with self.assertRaises(ValueError):
            self.client.extract()[0].as_requests_proxies()

    def test_requests_mapping(self):
        self.reply([PROXY])
        proxy = self.client.extract()[0]
        plain = "http://192.0.2.2:8080"
        self.assertEqual(proxy.as_requests_proxies(), {"http": plain, "https": plain})
        auth = proxy.as_requests_proxies(username="a@b", password=":/?%")
        self.assertEqual(auth["https"], "http://a%40b:%3A%2F%3F%25@192.0.2.2:8080")
        self.assertNotIn(KEY, repr(auth))
        with self.assertRaises(ValueError):
            proxy.as_requests_proxies(username="u")

    def test_bad_parameters_no_request(self):
        for field, value in [
            ("num", True),
            ("num", -1),
            ("num", 1.5),
            ("isp", 4),
            ("isp", True),
            ("distinct", 1),
            ("area", ""),
            ("area", []),
            ("area", "00000a"),
            ("area_ex", "110000,"),
            ("area", "110000&num=9"),
        ]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                self.client.extract(**{field: value})
        self.connection.assert_not_called()

    def test_error_diagnostics(self):
        for status in (200, 400, 429):
            self.res.status = status
            self.res.read.return_value = json.dumps(
                {"code": "REQUEST_LIMIT_EXCEEDED", "request_id": "rid-12", "message": KEY}
            ).encode()
            with self.assertRaises(APIError) as error:
                self.client.balance()
            self.assertEqual(error.exception.status, status)
            self.assertEqual(error.exception.request_id, "rid-12")
            self.assertEqual(error.exception.code, "REQUEST_LIMIT_EXCEEDED")
            self.assertNotIn(KEY, str(error.exception))

    def test_network_failure_no_retry(self):
        self.conn.getresponse.side_effect = TimeoutError(KEY)
        with self.assertRaises(TransportError) as err:
            self.client.extract()
        self.conn.request.assert_called_once()
        self.conn.close.assert_called_once()
        self.assertNotIn(KEY, str(err.exception))

    def test_redirect_is_refused(self):
        self.res.status = 302
        with self.assertRaises(ResponseError):
            self.client.balance()
        self.conn.request.assert_called_once()
        self.res.read.assert_not_called()

    def test_envelopes(self):
        for raw in [b"not-json", b"[]", b"{}", b'{"code":"SUCCESS"}', b"x" * (8 * 1024**2 + 1)]:
            self.res.read.return_value = raw
            with self.assertRaises(ResponseError):
                self.client.balance()
        self.reply({"balance": 1})
        self.res.status = 500
        with self.assertRaises(ResponseError):
            self.client.balance()

    def test_untrusted_fields(self):
        for data in [{"balance": True}, {"balance": -1}, {"balance": "3"}, []]:
            self.reply(data)
            with self.assertRaises(ResponseError):
                self.client.balance()
        for item in [None, dict(REGION, available="false"), dict(REGION, area_code="x")]:
            self.reply([item])
            with self.assertRaises(ResponseError):
                self.client.resources()
        for change in [
            {"deadline": "noon"},
            {"server": "http://evil.test:10"},
            {"server": "user@example.test:123"},
            {"server": "example.test:65536"},
            {"server": "example.test:0"},
            {"proxy_ip": "bad"},
        ]:
            self.reply([dict(PROXY, **change)])
            with self.assertRaises(ResponseError):
                self.client.extract()


if __name__ == "__main__":
    unittest.main()
