"""The Xtream login: open by default, enforced once set, changed only with the old password."""

from __future__ import annotations

import json
import unittest

from nlzietd.adapters.store import MemoryStore
from nlzietd.services import credentials as cred_mod
from nlzietd.services.credentials import CredentialError, XtreamCredentials
from nlzietd.tests.test_vod import Relay, StubPlayback, service
from nlzietd.services.transport import TransportService
from nlzietd.web.server import Request, build_router

cred_mod.ITERATIONS = 1_000  # fast tests; the format stores its own count


class CredentialTests(unittest.TestCase):
    def setUp(self):
        self.store = MemoryStore()
        self.creds = XtreamCredentials(self.store)

    def test_open_until_set(self):
        self.assertTrue(self.creds.check("anything", "goes"))
        self.assertEqual(self.creds.view(), {"protected": False, "username": ""})

    def test_set_then_enforced(self):
        self.creds.set("sven", "geheim123", None)
        self.assertTrue(self.creds.check("sven", "geheim123"))
        self.assertFalse(self.creds.check("sven", "fout"))
        self.assertFalse(self.creds.check("nlziet", "geheim123"))
        self.assertEqual(self.creds.view(), {"protected": True, "username": "sven"})

    def test_password_is_not_stored(self):
        self.creds.set("sven", "geheim123", None)
        stored = json.dumps(self.store.get(cred_mod.KEY)[1])
        self.assertNotIn("geheim123", stored)

    def test_change_needs_the_current_password(self):
        self.creds.set("sven", "geheim123", None)
        with self.assertRaises(CredentialError):
            self.creds.set("sven", "nieuw456", "fout")
        self.creds.set("sven", "nieuw456", "geheim123")
        self.assertFalse(self.creds.check("sven", "geheim123"))  # cache dropped
        self.assertTrue(self.creds.check("sven", "nieuw456"))

    def test_clear_reopens(self):
        self.creds.set("sven", "geheim123", None)
        with self.assertRaises(CredentialError):
            self.creds.clear("fout")
        self.creds.clear("geheim123")
        self.assertTrue(self.creds.check("x", "y"))

    def test_rejects_unusable_values(self):
        for user, pw in (("", "geheim123"), ("a/b", "geheim123"), ("sven", "kort"), ("sven", "met/slash")):
            with self.assertRaises(CredentialError):
                self.creds.set(user, pw, None)


class CredentialRouteTests(unittest.TestCase):
    def setUp(self):
        self.creds = XtreamCredentials(MemoryStore())
        self.vod = service()
        self.playback = StubPlayback()
        self.router = build_router(
            catalogue=None, playback=None, session=None, profiles=None,
            transport=TransportService(self.playback, Relay()), debug=False,
            vod=self.vod, credentials=self.creds,
        )

    def get(self, path, query=None):
        return self.router.dispatch(Request(
            method="GET", path=path, raw_path=path, query=query or {},
            headers={"host": "iptv.example"}, body=b"", secure=True))

    def post(self, payload):
        return self.router.dispatch(Request(
            method="POST", path="/api/xtream", raw_path="/api/xtream", query={},
            headers={"host": "iptv.example"}, body=json.dumps(payload).encode(), secure=True))

    def test_player_api_answers_auth_0_for_a_wrong_login(self):
        self.creds.set("sven", "geheim123", None)
        bad = json.loads(self.get("/player_api.php", {"username": ["sven"], "password": ["x"]}).body)
        self.assertEqual(bad["user_info"]["auth"], 0)
        good = json.loads(self.get("/player_api.php", {"username": ["sven"], "password": ["geheim123"]}).body)
        self.assertEqual(good["user_info"]["auth"], 1)

    def test_stream_paths_check_the_login_in_the_url(self):
        num = next(t.num for t in self.vod.titles() if t.content_id == "m1")
        live = self.vod.live_num("npo1")
        self.creds.set("sven", "geheim123", None)
        self.assertEqual(self.get(f"/movie/sven/x/{num}.mpd").status, 401)
        self.assertEqual(self.get(f"/live/sven/x/{live}.ts").status, 401)
        self.assertEqual(self.get(f"/movie/sven/geheim123/{num}.mpd").status, 200)
        self.assertEqual(self.get(f"/live/sven/geheim123/{live}.ts").status, 200)

    def test_settings_api_sets_and_hides_the_password(self):
        reply = self.post({"username": "sven", "password": "geheim123"})
        self.assertEqual(json.loads(reply.body), {"protected": True, "username": "sven"})
        self.assertEqual(self.post({"username": "sven", "password": "nieuw456", "current": "fout"}).status, 400)
        self.assertEqual(json.loads(self.get("/api/xtream").body)["username"], "sven")
        self.assertNotIn(b"geheim", self.get("/api/xtream").body)


if __name__ == "__main__":
    unittest.main()


class PublicUrlTests(unittest.TestCase):
    """The address shown to people for their apps (step 2 on the page)."""

    def setUp(self):
        self.router = build_router(
            catalogue=None, playback=None, session=None, profiles=None,
            transport=None, debug=False, store=MemoryStore(),
        )

    def call(self, method, payload=None):
        return self.router.dispatch(Request(
            method=method, path="/api/settings", raw_path="/api/settings", query={},
            headers={"host": "192.168.1.5:8099"},
            body=json.dumps(payload or {}).encode(), secure=False))

    def test_defaults_to_nothing_and_reports_what_the_browser_used(self):
        body = json.loads(self.call("GET").body)
        self.assertEqual(body, {"public_url": "", "seen": "http://192.168.1.5:8099"})

    def test_saves_a_clean_address(self):
        body = json.loads(self.call("POST", {"public_url": "https://nlziet.example.ts.net/"}).body)
        self.assertEqual(body["public_url"], "https://nlziet.example.ts.net")
        self.assertEqual(json.loads(self.call("GET").body)["public_url"], "https://nlziet.example.ts.net")

    def test_refuses_paths_and_other_schemes(self):
        for bad in ("ftp://x.ts.net", "https://x.ts.net/playlist.m3u", "nlziet.ts.net"):
            self.assertEqual(self.call("POST", {"public_url": bad}).status, 400, bad)

    def test_empty_clears_it(self):
        self.call("POST", {"public_url": "https://a.ts.net"})
        self.call("POST", {"public_url": ""})
        self.assertEqual(json.loads(self.call("GET").body)["public_url"], "")
