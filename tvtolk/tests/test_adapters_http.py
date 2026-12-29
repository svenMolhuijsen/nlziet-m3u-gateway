"""The HTTP adapters against a real local HTTP server.

No mocks: each test starts a tiny `http.server` on 127.0.0.1 that answers the
way NLZiet, the CDN or the channel-list host would, and the adapter talks to it
over a real socket. That covers what a mock would skip: headers on the wire,
status handling, JSON decoding and timeouts.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
import time
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tvtolk.adapters.api import HttpNlzietApi
from tvtolk.adapters.catalog import CACHE_TTL, DutCatalogue
from tvtolk.adapters.relay import HttpRelay
from tvtolk.domain.errors import ApiError, UpstreamError


class Upstream:
    """A local server whose answers the test scripts: path -> (status, headers, body)."""

    def __init__(self):
        self.routes: dict[str, tuple[int, dict, bytes]] = {}
        self.seen: list[tuple[str, str, dict, bytes]] = []
        upstream = self

        class Handler(BaseHTTPRequestHandler):
            def _answer(self):
                length = int(self.headers.get("content-length") or 0)
                body = self.rfile.read(length) if length else b""
                upstream.seen.append((self.command, self.path, self.headers, body))  # case-insensitive
                # An exact path-with-query route wins over a plain path route.
                path = urllib.parse.urlsplit(self.path).path
                status, headers, payload = upstream.routes.get(
                    self.path, upstream.routes.get(path, (404, {}, b"missing")))
                self.send_response(status)
                for key, value in headers.items():
                    self.send_header(key, value)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            do_GET = do_POST = _answer

            def log_message(self, *args):
                return

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def json(self, path, payload, status=200):
        self.routes[path] = (status, {"Content-Type": "application/json"}, json.dumps(payload).encode())

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def dead_address() -> str:
    """An address nothing listens on: bind a port, then let it go."""
    probe = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    port = probe.server_address[1]
    probe.server_close()
    return f"http://127.0.0.1:{port}"


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.up = Upstream()
        self.api = HttpNlzietApi(self.up.base, "https://app.example", timeout=5)

    def tearDown(self):
        self.up.close()

    def test_requests_look_like_the_web_app_and_carry_the_token(self):
        self.up.json("/v7/profile", [{"id": "P1"}, {"name": "no id"}])
        self.assertEqual(self.api.profiles("tok"), [{"id": "P1"}])
        _method, _path, headers, _ = self.up.seen[-1]
        self.assertEqual(headers["Authorization"], "Bearer tok")
        self.assertEqual(headers["Origin"], "https://app.example")
        self.assertEqual(headers["Nlziet-AppName"], "SmartTv")
        self.assertEqual(self.api.calls_today(), 1)

    def test_status_codes_stay_distinguishable(self):
        self.up.json("/v7/profile", {"error": "expired"}, status=401)
        with self.assertRaises(ApiError) as caught:
            self.api.profiles("tok")
        self.assertEqual(caught.exception.status, 401)
        offline = HttpNlzietApi(dead_address(), "https://app.example", timeout=2)
        with self.assertRaises(ApiError) as caught:
            offline.profiles("tok")
        self.assertEqual(caught.exception.status, 0)  # no answer is not an auth failure

    def test_guide_rows_keep_what_catch_up_needs(self):
        self.up.json("/v8/epg/programlocations", {"data": [{"channel": {"id": "npo1"}, "programLocations": [
            {"title": "Journaal", "startAt": "2026-12-29T20:00:00+01:00", "endAt": "2026-12-29T20:30:00+01:00",
             "contentItemId": "c1", "isReplayAllowed": True},
            {"title": "no window"},
        ]}]})
        rows = self.api.epg("tok", "npo1", "2026-12-29")
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0].content_id, rows[0].replay, rows[0].channel), ("c1", True, "npo1"))
        query = urllib.parse.parse_qs(urllib.parse.urlsplit(self.up.seen[-1][1]).query)
        self.assertEqual(query, {"channel": ["npo1"], "date": ["2026-12-29"]})

    def test_live_program_picks_what_is_on_air(self):
        now = time.time()
        iso = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S+00:00", time.gmtime(t))  # noqa: E731
        self.up.json("/v8/epg/programlocations/live", {"data": [{"channel": {"id": "npo1"}, "programLocations": [
            {"title": "Before", "startAt": iso(now - 7200), "endAt": iso(now - 3600), "contentItemId": "old"},
            {"title": "Now", "startAt": iso(now - 600), "endAt": iso(now + 600), "contentItemId": "now"},
        ]}]})
        self.assertEqual(self.api.live_program("tok", "npo1").content_id, "now")

    def test_handshakes_ask_for_live_and_for_on_demand(self):
        self.up.json("/v9/stream/handshake", {"manifestUrl": "https://cdn/x.mpd"})
        self.api.handshake("ptok", "c1", "npo1")
        live = urllib.parse.parse_qs(urllib.parse.urlsplit(self.up.seen[-1][1]).query)
        self.assertEqual((live["context"], live["offsetType"]), (["Live"], ["Live"]))
        self.api.vod_handshake("ptok", "c2")
        vod = urllib.parse.parse_qs(urllib.parse.urlsplit(self.up.seen[-1][1]).query)
        self.assertEqual((vod["context"], vod["offsetType"], vod["id"]), (["OnDemand"], ["Resume"], ["c2"]))
        self.up.json("/v9/stream/handshake", ["not", "a", "dict"])
        with self.assertRaises(ApiError):
            self.api.vod_handshake("ptok", "c2")

    def test_series_episodes_follow_the_pages(self):
        page = lambda rows: (200, {}, json.dumps({"data": rows}).encode())  # noqa: E731
        self.up.routes["/v9/series/s1/episodes?limit=400&offset=0"] = page([{"id": i} for i in range(400)])
        self.up.routes["/v9/series/s1/episodes?limit=400&offset=400"] = page([{"id": 400}])
        self.assertEqual(len(self.api.series_episodes("tok", "s1")), 401)
        self.assertEqual(len(self.up.seen), 2)


class CatalogueTests(unittest.TestCase):
    def setUp(self):
        self.up = Upstream()
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name) / "channels.json"

    def tearDown(self):
        self.up.close()
        self.tmp.cleanup()

    def test_rows_are_parsed_sorted_and_bad_rows_skipped(self):
        self.up.json("/channels.json", [
            {"id": "rtl4", "name": "RTL 4", "channelno": "4", "icon": "r.png"},
            {"id": "npo1", "name": "NPO 1", "channelno": 1, "assetid": "npo1a", "replay": "1"},
            {"name": "no id"},
        ])
        channels = DutCatalogue(self.up.base + "/channels.json", self.cache).channels()
        self.assertEqual(list(channels), ["npo1", "rtl4"])
        self.assertEqual((channels["npo1"].asset_id, channels["npo1"].replay), ("npo1a", True))
        self.assertTrue(self.cache.exists())

    def test_a_fresh_cache_saves_the_download(self):
        self.cache.write_text(json.dumps([{"id": "npo1", "name": "NPO 1"}]))
        DutCatalogue(self.up.base + "/channels.json", self.cache).channels()
        self.assertEqual(self.up.seen, [])

    def test_offline_falls_back_to_a_stale_cache_or_says_why(self):
        self.cache.write_text(json.dumps([{"id": "npo1", "name": "NPO 1"}]))
        old = time.time() - CACHE_TTL - 60
        os.utime(self.cache, (old, old))
        self.assertEqual(list(DutCatalogue(dead_address() + "/c.json", self.cache, timeout=2).channels()), ["npo1"])
        self.cache.unlink()
        with self.assertRaises(UpstreamError):
            DutCatalogue(dead_address() + "/c.json", self.cache, timeout=2).channels()


class RelayTests(unittest.TestCase):
    def setUp(self):
        self.up = Upstream()

    def tearDown(self):
        self.up.close()

    def test_bytes_pass_through_and_connection_headers_do_not(self):
        self.up.routes["/seg.m4s"] = (200, {"Content-Type": "video/mp4", "Access-Control-Allow-Origin": "*",
                                            "Set-Cookie": "a=b", "X-Cache": "HIT"}, b"\x00\x01media")
        reply = HttpRelay(timeout=5).get(self.up.base + "/seg.m4s", {"Range": "bytes=0-1"})
        self.assertEqual(reply.body, b"\x00\x01media")
        self.assertEqual(reply.headers.get("x-cache"), "HIT")
        for dropped in ("access-control-allow-origin", "set-cookie", "content-length", "date", "server"):
            self.assertNotIn(dropped, reply.headers)
        sent = self.up.seen[-1][2]
        self.assertEqual((sent["Range"], sent["Accept-Encoding"]), ("bytes=0-1", "identity"))

    def test_an_upstream_no_is_relayed_not_raised(self):
        self.up.routes["/licence"] = (403, {"Content-Type": "application/json"}, b'{"error":"denied"}')
        reply = HttpRelay(timeout=5).post(self.up.base + "/licence", b"challenge")
        self.assertEqual((reply.status, reply.body), (403, b'{"error":"denied"}'))
        self.assertEqual(self.up.seen[-1][3], b"challenge")

    def test_no_answer_is_an_upstream_error(self):
        with self.assertRaises(UpstreamError):
            HttpRelay(timeout=2).get(dead_address() + "/x")


if __name__ == "__main__":
    unittest.main()
