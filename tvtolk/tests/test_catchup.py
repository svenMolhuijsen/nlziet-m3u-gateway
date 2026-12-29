"""Catch-up: an aired programme from the guide plays as on-demand content."""

from __future__ import annotations

import datetime
import unittest

from tvtolk.domain.models import Channel, EpgEntry, Reply
from tvtolk.web.player import playlist
from tvtolk.web.server import Request, build_router
from tvtolk.tests.test_vod import service


def _iso(ts: float) -> str:
    return datetime.datetime.fromtimestamp(ts).astimezone().isoformat()


NOW = datetime.datetime.now().timestamp()
AIRED = EpgEntry("npo1", "Journaal", "", "", _iso(NOW - 3600), _iso(NOW - 1800),
                 content_id="prog1", replay=True)
LOCKED = EpgEntry("npo1", "Film", "", "", _iso(NOW - 1800), _iso(NOW - 60),
                  content_id="prog2", replay=False)


class Guide:
    def at(self, channel_id, when, days_back=1):
        for e in (AIRED, LOCKED):
            start = datetime.datetime.fromisoformat(e.start).timestamp()
            end = datetime.datetime.fromisoformat(e.end).timestamp()
            if e.channel == channel_id and start <= when < end:
                return e
        return None


class Transport:
    def __init__(self):
        self.manifests, self.licences = [], []

    def manifest(self, key, base, licence_url=None):
        self.manifests.append((key, base, licence_url))
        return Reply(200, {"content-type": "application/dash+xml"}, b"<MPD/>")

    def licence(self, key, body, content_type="application/octet-stream"):
        self.licences.append(key)
        return Reply(200, {}, b"licence")


class Session:
    def status(self):
        return {"paired": True}


def request(path, query=None):
    return Request(method="GET", path=path, raw_path=path, query=query or {},
                   headers={"host": "tv.local"}, body=b"", secure=False)


class CatchupTests(unittest.TestCase):
    def setUp(self):
        self.vod = service()
        self.transport = Transport()
        self.router = build_router(
            catalogue=None, playback=None, session=Session(), profiles=None,
            transport=self.transport, debug=False, vod=self.vod, epg=Guide(),
        )

    def test_m3u_catchup_plays_the_programme_on_demand(self):
        start = int(datetime.datetime.fromisoformat(AIRED.start).timestamp())
        reply = self.router.dispatch(request(f"/catchup/npo1/{start}/{start + 1800}.mpd"))
        self.assertEqual(reply.status, 200)
        key, base, licence = self.transport.manifests[-1]
        num = self.vod.replay_num("prog1")
        self.assertEqual(key, "vod:prog1")
        self.assertEqual(base, f"http://tv.local/vod/seg/{num}/")
        self.assertEqual(licence, f"http://tv.local/vod/licence/{num}")

    def test_channel_licence_follows_the_replay_until_live_again(self):
        start = int(datetime.datetime.fromisoformat(AIRED.start).timestamp())
        self.router.dispatch(request(f"/catchup/npo1/{start}.mpd"))
        lic = Request(method="POST", path="/licence/npo1", raw_path="/licence/npo1",
                      query={}, headers={"host": "tv.local"}, body=b"x", secure=False)
        self.router.dispatch(lic)
        self.router.dispatch(request("/manifest/npo1.mpd"))
        self.router.dispatch(lic)
        self.assertEqual(self.transport.licences, ["vod:prog1", "npo1"])

    def test_no_replay_and_no_programme_are_refused(self):
        locked = int(datetime.datetime.fromisoformat(LOCKED.start).timestamp()) + 5
        self.assertEqual(self.router.dispatch(request(f"/catchup/npo1/{locked}.mpd")).status, 403)
        self.assertEqual(self.router.dispatch(request(f"/catchup/npo1/{int(NOW) + 9999}.mpd")).status, 404)

    def test_xtream_timeshift_uses_local_start_time(self):
        num = self.vod.live_num("npo1")
        start = datetime.datetime.fromisoformat(AIRED.start).astimezone().replace(tzinfo=None)
        stamp = start.strftime("%Y-%m-%d:%H-%M")
        reply = self.router.dispatch(request(f"/timeshift/u/p/30/{stamp}/{num}.ts"))
        self.assertEqual(reply.status, 200)
        self.assertEqual(self.transport.manifests[-1][0], "vod:prog1")
        php = self.router.dispatch(request("/streaming/timeshift.php", {
            "username": ["u"], "password": ["p"], "stream": [str(num)],
            "start": [stamp], "duration": ["30"]}))
        self.assertEqual(php.status, 200)

    def test_playlist_carries_the_catchup_attributes(self):
        ch = Channel("npo1", "npo1", "NPO 1", 1, "", True)
        text = playlist("http://tv.local", {"npo1": ch})
        self.assertIn('catchup="default"', text)
        self.assertIn('catchup-days="1"', text)
        self.assertIn('catchup-source="http://tv.local/catchup/npo1/{utc}/{utcend}.mpd"', text)


if __name__ == "__main__":
    unittest.main()
