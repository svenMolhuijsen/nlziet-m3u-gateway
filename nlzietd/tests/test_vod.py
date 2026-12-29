"""On-demand catalogue tests: shaping, ids, Xtream answers and the DRM hand-off.

No network: a fake API returns rows in the shapes recorded from NLZiet
(`/v9/recommend/filtered`, `/v8/series/{id}`, `/v9/series/{id}/episodes`).
"""

from __future__ import annotations

import tempfile
import unittest
import urllib.parse
from pathlib import Path

from nlzietd.domain.models import Reply, Ticket
from nlzietd.services.transport import TransportService, inject_laurl
from nlzietd.services.vod import IdMap, VodService
from nlzietd.web import xtream

WIDEVINE_CP = (
    '<ContentProtection value="Widevine" '
    'schemeIdUri="urn:uuid:edef8ba9-79d6-4ace-a3c8-27dcd51d21ed">'
    "<cenc:pssh>AAAA</cenc:pssh></ContentProtection>"
)
PLAYREADY_CP = (
    '<ContentProtection value="MSPR 2.0" '
    'schemeIdUri="urn:uuid:9a04f079-9840-4286-ab92-e65be0885f95">'
    "<cenc:pssh>BBBB</cenc:pssh></ContentProtection>"
)
MANIFEST = (
    '<MPD xmlns="urn:mpeg:dash:schema:mpd:2011" type="static">'
    '<Period><AdaptationSet>'
    '<ContentProtection schemeIdUri="urn:mpeg:dash:mp4protection:2011" value="cenc"/>'
    f"{WIDEVINE_CP}{PLAYREADY_CP}"
    '<SegmentTemplate media="sc-x/$RepresentationID$_t$Time$.m4s?hdntl=t"/>'
    "</AdaptationSet></Period></MPD>"
)


def _movie(cid, title="Film"):
    return {"content": {
        "type": "Movie", "id": cid, "title": title, "description": "d",
        "durationInSeconds": 3600, "availableFrom": "2026-12-23T20:30:14+01:00",
        "image": {"portraitUrl": f"https://img/{cid}-p.jpg", "landscapeUrl": f"https://img/{cid}-l.jpg"},
        "contentProvider": "Npo",
    }}


def _series(sid, title="Serie"):
    return {"content": {
        "type": "Series", "id": sid, "title": title, "description": "s",
        "image": {"portraitUrl": None, "landscapeUrl": f"https://img/{sid}.jpg"},
    }}


class FakeApi:
    def __init__(self):
        self.pages = 0

    def catalogue_page(self, access, category, genre, limit=999, offset=0):
        self.pages += 1
        if (category, genre) == ("Movies", "Action"):
            return [_movie("m1", "Zorro"), _movie("m2", "Alien")]
        if (category, genre) == ("Movies", "Thriller"):
            return [_movie("m2", "Alien")]
        if (category, genre) == ("Series", "Crime"):
            return [_series("s1", "Flikken")]
        if (category, genre) == ("Programs", "News"):
            return [{"content": {"type": "Episode", "id": "p1", "title": "Journaal"}}]
        return []

    def series_detail(self, access, series_id):
        return {"seasons": [
            {"id": "season-b", "title": "Seizoen 2", "episodeCount": 1},
            {"id": "season-a", "title": "Seizoen 1", "episodeCount": 2},
        ]}

    def series_episodes(self, access, series_id):
        return [
            {"content": {"id": "e3", "seasonId": "season-b", "subtitle": "S2:A1 Terug"}},
            {"content": {"id": "e2", "seasonId": "season-a", "subtitle": "S1:A2 Twee"}},
            {"content": {"id": "e1", "seasonId": "season-a", "subtitle": "Zonder label"}},
        ]


class FakeSession:
    def token(self, force=False):
        return "access"


def service(path: Path | None = None) -> VodService:
    return VodService(api=FakeApi(), session=FakeSession(), ids=IdMap(path))


class LaurlTests(unittest.TestCase):
    def test_adds_licence_url_to_widevine_only(self):
        out = inject_laurl(MANIFEST, "https://h/vod/licence/7")
        self.assertIn(
            '<dashif:Laurl xmlns:dashif="https://dashif.org/CPS">https://h/vod/licence/7'
            "</dashif:Laurl></ContentProtection>",
            out,
        )
        self.assertEqual(out.count("dashif:Laurl xmlns"), 1)
        self.assertIn(PLAYREADY_CP, out)  # untouched

    def test_self_closing_widevine_block_is_opened(self):
        text = '<ContentProtection schemeIdUri="urn:uuid:EDEF8BA9-79D6-4ACE-A3C8-27DCD51D21ED"/>'
        out = inject_laurl(text, "https://h/l")
        self.assertTrue(out.endswith("</dashif:Laurl></ContentProtection>"))

    def test_existing_laurl_is_kept(self):
        once = inject_laurl(MANIFEST, "https://h/1")
        self.assertEqual(inject_laurl(once, "https://h/2"), once)


class StubPlayback:
    def __init__(self):
        self.vod_calls: list[str] = []
        self.live_calls: list[str] = []

    def ticket(self, channel_id, ttl=0, force=False):
        self.live_calls.append(channel_id)
        return Ticket("https://cdn/live/dash.mpd", "https://lic/live")

    def vod_ticket(self, content_id, ttl=0, force=False):
        self.vod_calls.append(content_id)
        return Ticket("https://cdn/vod/x/dash.mpd?hdnts=t", "https://lic/vod?license=b")


class Relay:
    def __init__(self):
        self.gets: list[str] = []
        self.posts: list[str] = []

    def get(self, url, headers=None):
        self.gets.append(url)
        return Reply(200, {}, MANIFEST.encode())

    def post(self, url, body, headers=None):
        self.posts.append(url)
        return Reply(200, {}, b"licence")


class VodTransportTests(unittest.TestCase):
    def test_vod_key_uses_vod_ticket_and_injects_laurl(self):
        playback, relay = StubPlayback(), Relay()
        transport = TransportService(playback, relay)
        reply = transport.manifest("vod:abc", "https://h/vod/seg/3/", licence_url="https://h/vod/licence/3")
        self.assertEqual(playback.vod_calls, ["abc"])
        self.assertEqual(playback.live_calls, [])
        body = reply.body.decode()
        self.assertIn("<BaseURL>https://h/vod/seg/3/</BaseURL>", body)
        self.assertIn("https://h/vod/licence/3</dashif:Laurl>", body)

    def test_vod_segment_and_licence_follow_the_vod_ticket(self):
        playback, relay = StubPlayback(), Relay()
        transport = TransportService(playback, relay)
        transport.segment("vod:abc", "sc-x/V0_t0.m4s?hdntl=t")
        transport.licence("vod:abc", b"challenge")
        self.assertEqual(relay.gets, ["https://cdn/vod/x/sc-x/V0_t0.m4s?hdntl=t"])
        self.assertEqual(relay.posts, ["https://lic/vod?license=b"])

    def test_live_manifest_gets_no_laurl(self):
        transport = TransportService(StubPlayback(), Relay())
        body = transport.manifest("npo1", "https://h/seg/npo1/").body.decode()
        self.assertNotIn("Laurl", body)


class CatalogueTests(unittest.TestCase):
    def test_titles_are_deduplicated_and_keep_every_shelf(self):
        vod = service()
        alien = [t for t in vod.titles() if t.title == "Alien"]
        self.assertEqual(len(alien), 1)
        self.assertEqual(len(alien[0].categories), 2)
        # A programme episode is playable on its own, so it is listed too.
        self.assertIn("Journaal", {t.title for t in vod.titles()})
        self.assertEqual([s.title for s in vod.series_list()], ["Flikken"])

    def test_categories_only_list_shelves_with_items_in_shelf_order(self):
        vod = service()
        names = [name for _num, name in vod.movie_categories()]
        self.assertEqual(names, ["Films · Actie", "Films · Thriller", "Programma's · Nieuws"])
        self.assertEqual([n for _i, n in vod.series_categories()], ["Series · Misdaad"])

    def test_category_filter(self):
        vod = service()
        thriller = dict((n, i) for i, n in vod.movie_categories())["Films · Thriller"]
        self.assertEqual([t.title for t in vod.titles(thriller)], ["Alien"])

    def test_catalogue_is_cached(self):
        vod = service()
        vod.titles()
        pages = vod._api.pages
        vod.series_list()
        self.assertEqual(vod._api.pages, pages)

    def test_ids_survive_a_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ids.json"
            first = {t.content_id: t.num for t in service(path).titles()}
            second = {t.content_id: t.num for t in service(path).titles()}
            self.assertEqual(first, second)
            self.assertEqual(service(path).content_id(first["m1"]), "m1")

    def test_content_id_refuses_non_title_numbers(self):
        vod = service()
        series_num = vod.series_list()[0].num
        self.assertIsNone(vod.content_id(series_num))
        self.assertIsNone(vod.content_id(99999))


class RateTests(unittest.TestCase):
    def test_failed_build_waits_before_retrying(self):
        now = [1000.0]
        api = FakeApi()
        calls = {"n": 0}

        def broken(*args, **kwargs):
            calls["n"] += 1
            raise RuntimeError("nlziet down")

        api.catalogue_page = broken
        vod = VodService(api=api, session=FakeSession(), ids=IdMap(None), clock=lambda: now[0])
        with self.assertRaises(RuntimeError):
            vod.titles()
        first = calls["n"]
        with self.assertRaises(RuntimeError):
            vod.titles()  # inside the back-off: no new calls
        self.assertEqual(calls["n"], first)
        now[0] += 11 * 60
        with self.assertRaises(RuntimeError):
            vod.titles()
        self.assertGreater(calls["n"], first)

    def test_stale_catalogue_is_served_when_a_refresh_fails(self):
        now = [1000.0]
        api = FakeApi()
        vod = VodService(api=api, session=FakeSession(), ids=IdMap(None), clock=lambda: now[0])
        before = {t.title for t in vod.titles()}
        api.catalogue_page = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("down"))
        now[0] += 25 * 60 * 60
        self.assertTrue(vod.sync())  # asked NLZiet, failed, kept the old one
        self.assertEqual({t.title for t in vod.titles()}, before)

    def test_reading_a_stale_catalogue_never_calls_nlziet(self):
        now = [1000.0]
        api = FakeApi()
        vod = VodService(api=api, session=FakeSession(), ids=IdMap(None), clock=lambda: now[0])
        vod.titles()
        pages = api.pages
        now[0] += 30 * 24 * 60 * 60
        vod.titles()
        vod.series_list()
        self.assertEqual(api.pages, pages)
        self.assertTrue(vod.sync())
        self.assertGreater(api.pages, pages)

    def test_sync_is_a_no_op_while_fresh(self):
        vod = service()
        vod.titles()
        self.assertFalse(vod.sync())


class StoreTests(unittest.TestCase):
    def test_catalogue_and_series_come_back_from_the_store(self):
        from nlzietd.adapters.store import SqliteStore

        with tempfile.TemporaryDirectory() as tmp:
            store = SqliteStore(Path(tmp) / "db.sqlite")
            ids = Path(tmp) / "ids.json"
            first = VodService(api=FakeApi(), session=FakeSession(), ids=IdMap(ids), store=store)
            titles = sorted(t.title for t in first.titles())
            num = first.series_list()[0].num
            episodes = [e.title for e in first.series_info(num).episodes]

            api = FakeApi()
            api.series_episodes = lambda *a, **k: self.fail("series refetched")
            second = VodService(api=api, session=FakeSession(), ids=IdMap(ids), store=store)
            self.assertEqual(sorted(t.title for t in second.titles()), titles)
            self.assertEqual([e.title for e in second.series_info(num).episodes], episodes)
            self.assertEqual(api.pages, 0)  # nothing asked of NLZiet after the restart

    def test_series_info_is_cached(self):
        api = FakeApi()
        vod = VodService(api=api, session=FakeSession(), ids=IdMap(None))
        num = vod.series_list()[0].num
        count = {"n": 0}
        original = api.series_episodes

        def counting(*a, **k):
            count["n"] += 1
            return original(*a, **k)

        api.series_episodes = counting
        vod.series_info(num)
        vod.series_info(num)
        self.assertEqual(count["n"], 1)


class SeriesInfoTests(unittest.TestCase):
    def test_seasons_and_episode_numbers(self):
        vod = service()
        info = vod.series_info(vod.series_list()[0].num)
        self.assertEqual(info.seasons, ((1, "Seizoen 1", 2), (2, "Seizoen 2", 1)))
        got = [(e.season, e.episode, e.title) for e in info.episodes]
        self.assertEqual(got, [(1, 1, "Zonder label"), (1, 2, "Twee"), (2, 1, "Terug")])
        # Episodes are playable by number like any title.
        self.assertEqual(vod.content_id(info.episodes[2].num), "e3")

    def test_unknown_series(self):
        self.assertIsNone(service().series_info(424242))


class XtreamTests(unittest.TestCase):
    BASE = "https://iptv.example"

    def call(self, ua="Mozilla/5.0", **query):
        return xtream.handle(
            service(), {k: [str(v)] for k, v in query.items()},
            self.BASE, "iptv.example", "https", ua,
        )

    def test_login_answer(self):
        info = self.call(username="u", password="p")
        self.assertEqual(info["user_info"]["auth"], 1)
        self.assertEqual(info["server_info"]["server_protocol"], "https")
        self.assertEqual(info["server_info"]["https_port"], "443")

    def test_account_info_aliases(self):
        # IPTVnator's connection test asks `get_account_info` and nothing else.
        for action in ("get_account_info", "get_profile"):
            info = self.call(username="u", password="p", action=action)
            self.assertEqual(info["user_info"]["status"], "Active")

    def test_short_epg_is_now_and_next_base64(self):
        import base64
        import datetime as dt

        from nlzietd.domain.models import EpgEntry

        now = dt.datetime.now().astimezone()
        iso = lambda d: d.isoformat(timespec="seconds")  # noqa: E731
        entries = [
            EpgEntry("npo1", "Voorbij", "", "", iso(now - dt.timedelta(hours=2)), iso(now - dt.timedelta(hours=1))),
            EpgEntry("npo1", "Journaal", "", "Nieuws", iso(now - dt.timedelta(minutes=5)), iso(now + dt.timedelta(minutes=10))),
            EpgEntry("npo1", "Straks", "Aflevering 2", "", iso(now + dt.timedelta(minutes=10)), iso(now + dt.timedelta(hours=1))),
        ]

        class Epg:
            def listings(self, cid):
                return entries if cid == "npo1" else []

        vod = service()
        num = vod.live_num("npo1")
        short = xtream.handle(vod, {"action": ["get_short_epg"], "stream_id": [str(num)]},
                              self.BASE, "iptv.example", "https", "x", epg=Epg())["epg_listings"]
        titles = [base64.b64decode(x["title"]).decode() for x in short]
        self.assertEqual(titles, ["Journaal", "Straks"])
        self.assertEqual([x["now_playing"] for x in short], [1, 0])
        self.assertEqual(base64.b64decode(short[1]["description"]).decode(), "Aflevering 2")
        full = xtream.handle(vod, {"action": ["get_simple_data_table"], "stream_id": [str(num)]},
                             self.BASE, "iptv.example", "https", "x", epg=Epg())["epg_listings"]
        self.assertEqual(len(full), 3)

    def test_live_needs_the_channel_list(self):
        self.assertEqual(self.call(action="get_live_streams"), [])

    def test_live_streams_match_the_guide_ids(self):
        from nlzietd.domain.models import Channel

        vod = service()
        channels = [Channel("npo1", "npo1", "NPO 1", 1, "https://logo/npo1.png", True),
                    Channel("rtl4", "rtl4", "RTL 4", 4, "", True)]
        cats = xtream.handle(vod, {"action": ["get_live_categories"]}, self.BASE,
                             "iptv.example", "https", "x", channels=channels)
        rows = xtream.handle(vod, {"action": ["get_live_streams"]}, self.BASE,
                             "iptv.example", "https", "x", channels=channels)
        self.assertEqual([c["category_name"] for c in cats], ["NLZiet"])
        self.assertEqual([r["epg_channel_id"] for r in rows], ["npo1", "rtl4"])
        self.assertEqual(vod.live_channel(rows[0]["stream_id"]), "npo1")
        self.assertEqual(rows[0]["category_id"], cats[0]["category_id"])

    def test_opentv_live_id_carries_the_licence(self):
        from nlzietd.domain.models import Channel

        vod = service()
        channels = [Channel("npo1", "npo1", "NPO 1", 1, "", True)]
        row = xtream.handle(vod, {"action": ["get_live_streams"]}, self.BASE,
                            "iptv.example", "https", "OpenTV/0.17.5", channels=channels)[0]
        # OpenTV appends ".<format>" itself; that must land in a spare field.
        address = f"/live/u/p/{row['stream_id']}.m3u8"
        path, _, rest = address.partition("|")
        self.assertTrue(path.endswith(".mpd"))
        fields = dict(part.split("=", 1) for part in rest.split("&"))
        self.assertEqual(fields["opentv-license-type"], "com.widevine.alpha")
        self.assertEqual(urllib.parse.unquote(fields["opentv-license-key"]),
                         f"{self.BASE}/licence/npo1")
        self.assertEqual(fields["opentv-ext"], ".m3u8")
        self.assertEqual(vod.live_channel(xtream._int(row["stream_id"])), "npo1")

    def test_vod_streams_plain_extension_for_other_players(self):
        rows = self.call(action="get_vod_streams")
        self.assertEqual({r["container_extension"] for r in rows}, {"mpd"})
        self.assertTrue(all(isinstance(r["stream_id"], int) for r in rows))

    def test_opentv_gets_the_licence_in_the_extension(self):
        rows = self.call(ua="OpenTV/0.1 (Android)", action="get_vod_streams")
        ext = rows[0]["container_extension"]
        kind, _, rest = ext.partition("|")
        self.assertEqual(kind, "mpd")
        fields = dict(part.split("=", 1) for part in rest.split("&"))
        self.assertEqual(fields["opentv-license-type"], "com.widevine.alpha")
        self.assertEqual(
            urllib.parse.unquote(fields["opentv-license-key"]),
            f"{self.BASE}/vod/licence/{rows[0]['stream_id']}",
        )

    def test_series_info_groups_episodes_by_season(self):
        vod = service()
        num = vod.series_list()[0].num
        info = xtream.handle(vod, {"action": ["get_series_info"], "series_id": [str(num)]},
                             self.BASE, "iptv.example", "https", "x")
        self.assertEqual(sorted(info["episodes"]), ["1", "2"])
        self.assertEqual([s["season_number"] for s in info["seasons"]], [1, 2])
        self.assertEqual(info["episodes"]["2"][0]["title"], "Terug")

    def test_unknown_ids_give_empty_shapes(self):
        self.assertEqual(self.call(action="get_vod_info", vod_id="0")["info"], {})
        self.assertEqual(self.call(action="get_series_info", series_id="x")["episodes"], {})


class VodRouteTests(unittest.TestCase):
    """The Xtream playback paths reach the right title, suffix or not."""

    def router(self, vod, transport):
        from nlzietd.web.server import build_router

        return build_router(
            catalogue=None, playback=None, session=None, profiles=None,
            transport=transport, debug=False, vod=vod,
        )

    def request(self, path):
        from nlzietd.web.server import Request

        return Request(method="GET", path=path, raw_path=path, query={},
                       headers={"host": "iptv.example"}, body=b"", secure=True)

    def test_movie_path_with_unstripped_licence_suffix(self):
        vod = service()
        num = next(t.num for t in vod.titles() if t.content_id == "m1")
        playback, relay = StubPlayback(), Relay()
        router = self.router(vod, TransportService(playback, relay))
        reply = router.dispatch(self.request(
            f"/movie/u/p/{num}.mpd%7Copentv-license-type=com.widevine.alpha"))
        self.assertEqual(reply.status, 200)
        self.assertEqual(playback.vod_calls, ["m1"])
        self.assertIn(f"https://iptv.example/vod/licence/{num}</dashif:Laurl>", reply.body.decode())

    def test_live_path_serves_the_channel_manifest_with_its_licence(self):
        vod = service()
        num = vod.live_num("npo1")
        playback, relay = StubPlayback(), Relay()
        router = self.router(vod, TransportService(playback, relay))
        reply = router.dispatch(self.request(f"/live/u/p/{num}.ts"))
        self.assertEqual(reply.status, 200)
        self.assertEqual(playback.live_calls, ["npo1"])
        body = reply.body.decode()
        self.assertIn("<BaseURL>https://iptv.example/seg/npo1/</BaseURL>", body)
        self.assertIn("https://iptv.example/licence/npo1</dashif:Laurl>", body)

    def test_live_path_refuses_a_film_number(self):
        vod = service()
        film = vod.titles()[0].num
        router = self.router(vod, TransportService(StubPlayback(), Relay()))
        self.assertEqual(router.dispatch(self.request(f"/live/u/p/{film}.ts")).status, 404)

    def test_series_number_is_not_playable(self):
        vod = service()
        num = vod.series_list()[0].num
        router = self.router(vod, TransportService(StubPlayback(), Relay()))
        self.assertEqual(router.dispatch(self.request(f"/series/u/p/{num}.mpd")).status, 404)


if __name__ == "__main__":
    unittest.main()
