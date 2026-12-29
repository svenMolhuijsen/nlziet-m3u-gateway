import unittest
from email.message import Message

from nlzietd.adapters.relay import HttpRelay


class RelayHeaderTests(unittest.TestCase):
    def test_drops_upstream_cors_and_hop_headers(self):
        headers = Message()
        headers["Content-Type"] = "video/mp4"
        headers["Access-Control-Allow-Origin"] = "*"
        headers["Access-Control-Expose-Headers"] = "Server,range"
        headers["Set-Cookie"] = "a=b"
        reply = HttpRelay._reply(200, headers, b"x")
        self.assertEqual(reply.headers, {"content-type": "video/mp4"})


if __name__ == "__main__":
    unittest.main()
