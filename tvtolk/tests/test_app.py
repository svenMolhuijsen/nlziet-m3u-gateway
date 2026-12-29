"""The composition root: `build()` wires real adapters into a working router.

Nothing here reaches the internet. The state directory is a temp dir, there is
no session on disk, and the channel list points at an address nothing listens
on, so every route that would need NLZiet answers the way a fresh install does.
"""

from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from tvtolk import adopt_legacy_env
from tvtolk.app import build, sync_once
from tvtolk.config import Settings
from tvtolk.tests.test_adapters_http import dead_address
from tvtolk.web.server import Request


def get(router, path, method="GET", body=None):
    return router.dispatch(Request(
        method=method, path=path, raw_path=path, query={},
        headers={"host": "tv.local"}, body=json.dumps(body).encode() if body is not None else b"",
        secure=False))


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name)
        env = {"TVTOLK_STATE": str(self.state), "TVTOLK_CATALOG": dead_address() + "/c.json",
               "TVTOLK_FFMPEG": "/nonexistent/ffmpeg"}
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_fresh_install_answers_without_a_session(self):
        app = build(Settings.from_env())
        self.assertEqual(get(app.router, "/healthz").status, 200)
        self.assertIn(b"TVtolk", get(app.router, "/").body)
        status = json.loads(get(app.router, "/api/status").body)
        self.assertFalse(status["session"]["authenticated"])
        admin = json.loads(get(app.router, "/api/admin").body)
        self.assertFalse(admin["account"]["paired"])
        self.assertEqual(admin["channels"], [])  # the channel list is unreachable

    def test_settings_survive_a_restart(self):
        app = build(Settings.from_env())
        self.assertEqual(get(app.router, "/api/admin/settings", "POST", {"catchup_days": 4}).status, 200)
        again = build(Settings.from_env())
        self.assertEqual(again.app_settings.catchup_days(), 4)

    def test_the_old_database_name_is_adopted(self):
        legacy = self.state / "nlzietd.db"
        db = sqlite3.connect(legacy)
        db.execute("CREATE TABLE kv (key TEXT PRIMARY KEY, synced_at REAL NOT NULL, value TEXT NOT NULL)")
        db.execute("INSERT INTO kv VALUES ('settings:v1', 0, '{\"vod\": false}')")
        db.commit()
        db.close()
        app = build(Settings.from_env())
        self.assertFalse(legacy.exists())
        self.assertTrue((self.state / "tvtolk.db").exists())
        self.assertFalse(app.app_settings.vod())

    def test_sync_without_a_session_does_nothing(self):
        app = build(Settings.from_env())
        sync_once(app)
        self.assertIsNone(app.sync_state.last)


class LegacyEnvTests(unittest.TestCase):
    def test_old_names_fill_in_but_never_override(self):
        env = {"NLZIETD_PORT": "1234", "NLZIETD_HOST": "127.0.0.1", "TVTOLK_HOST": "0.0.0.0"}
        adopt_legacy_env(env)
        self.assertEqual(env["TVTOLK_PORT"], "1234")
        self.assertEqual(env["TVTOLK_HOST"], "0.0.0.0")


if __name__ == "__main__":
    unittest.main()
