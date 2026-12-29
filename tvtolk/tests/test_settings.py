"""The settings page: stored settings, arranged channels, and its login."""

from __future__ import annotations

import base64
import json
import unittest

from tvtolk.adapters.store import MemoryStore
from tvtolk.domain.models import Channel
from tvtolk.services.credentials import XtreamCredentials
from tvtolk.services.settings import AppSettings, ArrangedCatalogue, SyncState
from tvtolk.web.player import playlist
from tvtolk.web.server import Request, build_router


class Catalogue:
    def channels(self):
        return {
            "npo1": Channel("npo1", "npo1", "NPO 1", 1, "", True),
            "npo2": Channel("npo2", "npo2", "NPO 2", 2, "", True),
            "rtl4": Channel("rtl4", "rtl4", "RTL 4", 4, "", True),
        }


class Session:
    def __init__(self):
        self.forgotten = False

    def status(self):
        return {"paired": not self.forgotten, "expires_in": 600, "can_relogin": True}

    def forget(self):
        self.forgotten = True


class Profiles:
    def status(self):
        return {"profile": "P1"}

    def invalidate(self):
        pass


class SettingsTests(unittest.TestCase):
    def test_env_is_the_fallback_until_saved(self):
        s = AppSettings(MemoryStore(), env={"TVTOLK_CORS_ORIGINS": "https://a.example/", "TVTOLK_LOG": "1"})
        self.assertEqual(s.cors_origins(), {"https://a.example"})
        self.assertTrue(s.log_requests())
        s.update({"cors_origins": [], "log_requests": False})
        self.assertEqual(s.cors_origins(), set())
        self.assertFalse(s.log_requests())

    def test_saved_settings_survive_a_restart(self):
        store = MemoryStore()
        AppSettings(store, env={}).update({"catchup_days": 3, "hidden": ["npo2"]})
        again = AppSettings(store, env={})
        self.assertEqual(again.catchup_days(), 3)
        self.assertEqual(again.hidden(), {"npo2"})

    def test_bad_values_are_refused(self):
        s = AppSettings(MemoryStore(), env={})
        for bad in ({"guide_days": 9}, {"catchup_days": -1}, {"vod": "yes"},
                    {"cors_origins": ["ftp://x"]}, {"nope": 1}, {"guide_days": True}):
            with self.assertRaises(ValueError, msg=bad):
                s.update(bad)

    def test_channels_are_hidden_and_ordered(self):
        s = AppSettings(MemoryStore(), env={})
        s.update({"hidden": ["npo2"], "order": ["rtl4"]})
        arranged = ArrangedCatalogue(Catalogue(), s)
        self.assertEqual(list(arranged.channels()), ["rtl4", "npo1"])
        self.assertEqual(list(arranged.all_channels()), ["rtl4", "npo1", "npo2"])

    def test_catchup_off_drops_the_attributes(self):
        ch = {"npo1": Channel("npo1", "npo1", "NPO 1", 1, "", True)}
        self.assertNotIn("catchup", playlist("http://tv", ch, catchup_days=0))
        self.assertIn('catchup-days="3"', playlist("http://tv", ch, catchup_days=3))

    def test_sync_now_is_rate_limited(self):
        clock = [1000.0]
        state = SyncState(clock=lambda: clock[0])
        ran = []
        state.runner = lambda: (ran.append(1), state.mark())
        self.assertTrue(state.run_now())
        import time
        for _ in range(50):
            if not state.running:
                break
            time.sleep(0.01)
        self.assertEqual(ran, [1])
        self.assertFalse(state.run_now())  # ran a moment ago
        clock[0] += 400
        self.assertTrue(state.run_now())


class AdminApiTests(unittest.TestCase):
    def setUp(self):
        store = MemoryStore()
        self.settings = AppSettings(store, env={})
        self.creds = XtreamCredentials(store)
        self.session = Session()
        self.router = build_router(
            catalogue=ArrangedCatalogue(Catalogue(), self.settings), playback=None,
            session=self.session, profiles=Profiles(), transport=None, debug=False,
            credentials=self.creds, store=store, app_settings=self.settings,
            sync=SyncState(),
        )

    def call(self, path, method="GET", body=None, login=None):
        headers = {"host": "tv.local"}
        if login:
            headers["authorization"] = "Basic " + base64.b64encode(login.encode()).decode()
        return self.router.dispatch(Request(
            method=method, path=path, raw_path=path, query={}, headers=headers,
            body=json.dumps(body).encode() if body is not None else b"", secure=False))

    def test_open_without_a_login(self):
        view = json.loads(self.call("/api/admin").body)
        self.assertFalse(view["protected"])
        self.assertEqual([c["id"] for c in view["channels"]], ["npo1", "npo2", "rtl4"])
        self.assertEqual(view["account"]["profile"], "P1")

    def test_login_guards_every_admin_route(self):
        self.creds.set("sven", "geheim123", None)
        for path, method, body in (("/api/admin", "GET", None),
                                   ("/api/admin/settings", "POST", {"vod": False}),
                                   ("/api/admin/unpair", "POST", {}),
                                   ("/api/settings", "POST", {"public_url": ""})):
            self.assertEqual(self.call(path, method, body).status, 401, path)
            self.assertEqual(self.call(path, method, body, login="sven:fout").status, 401, path)
        self.assertFalse(self.session.forgotten)
        self.assertEqual(self.call("/api/admin", login="sven:geheim123").status, 200)

    def test_save_and_unpair(self):
        reply = self.call("/api/admin/settings", "POST", {"hidden": ["npo1"], "catchup_days": 0})
        self.assertEqual(json.loads(reply.body)["hidden"], ["npo1"])
        self.assertEqual(self.call("/api/admin/settings", "POST", {"guide_days": 7}).status, 400)
        self.assertEqual(json.loads(self.call("/api/admin/unpair", "POST", {}).body), {"paired": False})
        self.assertTrue(self.session.forgotten)


if __name__ == "__main__":
    unittest.main()
