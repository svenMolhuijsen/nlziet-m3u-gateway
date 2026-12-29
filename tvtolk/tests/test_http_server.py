"""The socket server around the router, over a real connection on 127.0.0.1."""

from __future__ import annotations

import http.client
import threading
import unittest

from tvtolk.domain.models import Reply
from tvtolk.web.server import MAX_BODY, Router, make_server


class ServerTests(unittest.TestCase):
    def setUp(self):
        router = Router()
        router.add("GET", r"/hello", lambda _r, _m: Reply(200, {"content-type": "text/plain"}, b"hi"))
        router.add("POST", r"/echo", lambda r, _m: Reply(200, {}, r.body))
        self.origins = {"https://app.example"}
        self.server = make_server("127.0.0.1", 0, router, log=lambda: True, cors=lambda: self.origins)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def call(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, path, body=body, headers=headers or {})
        resp = conn.getresponse()
        data = resp.read()
        conn.close()
        return resp, data

    def test_get_head_and_our_own_length(self):
        resp, data = self.call("GET", "/hello")
        self.assertEqual((resp.status, data, resp.getheader("Content-Length")), (200, b"hi", "2"))
        resp, data = self.call("HEAD", "/hello")
        self.assertEqual((resp.status, data, resp.getheader("Content-Length")), (200, b"", "2"))

    def test_cors_only_for_listed_origins_and_read_live(self):
        resp, _ = self.call("GET", "/hello", headers={"Origin": "https://app.example"})
        self.assertEqual(resp.getheader("Access-Control-Allow-Origin"), "https://app.example")
        resp, _ = self.call("GET", "/hello", headers={"Origin": "https://evil.example"})
        self.assertIsNone(resp.getheader("Access-Control-Allow-Origin"))
        self.origins = set()  # changed on the settings page: no restart needed
        resp, _ = self.call("OPTIONS", "/hello", headers={"Origin": "https://app.example"})
        self.assertEqual(resp.status, 403)

    def test_bodies_pass_and_oversized_ones_are_refused(self):
        resp, data = self.call("POST", "/echo", body=b"challenge")
        self.assertEqual(data, b"challenge")
        resp, _ = self.call("POST", "/echo", body=b"", headers={"Content-Length": str(MAX_BODY + 1)})
        self.assertEqual(resp.status, 413)


if __name__ == "__main__":
    unittest.main()
