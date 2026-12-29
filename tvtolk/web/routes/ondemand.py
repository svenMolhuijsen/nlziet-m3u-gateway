"""The Xtream API and on-demand playback: films, series, Xtream live and timeshift."""

from __future__ import annotations

import datetime
import json
import re
import urllib.parse

from .. import xtream
from ..http import _error, _json


def register(router, ctx) -> None:
    _catchup_days = ctx._catchup_days
    _path_login = ctx._path_login
    _query_login = ctx._query_login
    _refused = ctx._refused
    _unlinked = ctx._unlinked
    _vod_on = ctx._vod_on
    _xtream_ok = ctx._xtream_ok
    catalogue = ctx.catalogue
    catchup = ctx.catchup
    credentials = ctx.credentials
    epg = ctx.epg
    epg_xml = ctx.epg_xml
    m3u = ctx.m3u
    pair_card = ctx.pair_card
    pairing = ctx.pairing
    replays = ctx.replays
    session = ctx.session
    transport = ctx.transport
    vod = ctx.vod

    def _vod_key(match) -> str:
        if vod is None:
            raise KeyError("vod")
        content_id = vod.content_id(int(match.group("num")))
        if content_id is None:
            raise KeyError(match.group("num"))
        return f"vod:{content_id}"

    def player_api(request, _match):
        if vod is None:
            return _error(404, "on-demand catalogue disabled")
        if not _xtream_ok(*_query_login(request)):
            # What Xtream panels answer for a wrong login, on every action:
            # apps read auth=0 as "check your username and password".
            return _json({"user_info": {"auth": 0, "status": "Disabled",
                                        "message": "wrong username or password"}})
        base = f"{request.scheme}://{request.host}"
        action = (request.query.get("action") or [""])[0]
        if (action in ("get_live_categories", "get_live_streams")
                and pairing is not None and not session.status().get("paired")):
            # No session: like the M3U, live TV becomes one pairing channel.
            # Its name carries the code; `/live/.../0.*` plays the pairing card.
            if action == "get_live_categories":
                return _json([{"category_id": "1", "category_name": "NLZIET koppelen", "parent_id": 0}])
            view = pairing.start()
            name = (f'{view["code"]} · log in op id.nlziet.nl/device' if view.get("code")
                    else "NLZIET niet gekoppeld · open de webpagina van TVtolk")
            return _json([{
                "num": 1, "name": name, "stream_type": "live", "stream_id": 0,
                "stream_icon": f"{base}/pair/qr.png", "epg_channel_id": "",
                "added": "0", "category_id": "1", "category_ids": [1],
                "custom_sid": "", "tv_archive": 0, "direct_source": "",
                "tv_archive_duration": 0,
            }])
        try:
            # Already in the order chosen on the settings page.
            channels = list(catalogue.channels().values())
        except Exception:  # noqa: BLE001 - the catalogue may be unreachable; VOD still answers
            channels = None
        return _json(xtream.handle(
            vod, request.query, base, request.host, request.scheme,
            request.user_agent, channels=channels, epg=epg,
            catchup_days=_catchup_days(), vod_enabled=_vod_on(),
        ))

    def xtream_live(request, match):
        # `/live/<user>/<pass>/<num>.<ext>`: the player picked the extension
        # (ts, m3u8), but what it gets is the channel's DASH manifest with the
        # licence URL inside - the only form NLZiet's live TV comes in.
        if vod is None:
            return _error(404, "on-demand catalogue disabled")
        if not _xtream_ok(*_path_login(match)):
            return _refused()
        if int(match.group("num")) == 0 or _unlinked():
            # The pairing channel from get_live_streams above, or any channel
            # while unlinked: DASH when the address asks for .mpd.
            return pair_card(request, dash=".mpd" in request.raw_path.split("?")[0])
        channel_id = vod.live_channel(int(match.group("num")))
        if channel_id is None:
            return _error(404, "unknown channel", num=match.group("num"))
        replays.pop(channel_id, None)
        base = f"{request.scheme}://{request.host}"
        return transport.manifest(
            channel_id, f"{base}/seg/{channel_id}/",
            licence_url=f"{base}/licence/{channel_id}",
        )

    def _timeshift(request, user, pw, num, start):
        # Xtream catch-up: `start` is the panel's local time, `YYYY-MM-DD:HH-MM`.
        if vod is None:
            return _error(404, "on-demand catalogue disabled")
        if not _xtream_ok(user, pw):
            return _refused()
        channel_id = vod.live_channel(num) if num is not None else None
        if channel_id is None:
            return _error(404, "unknown channel", num=num)
        try:
            when = datetime.datetime.strptime(start, "%Y-%m-%d:%H-%M").timestamp()
        except (TypeError, ValueError):
            return _error(400, "start must be YYYY-MM-DD:HH-MM", start=start)
        # +1 minute: a guide that rounds the start down to the minute would
        # otherwise land at the end of the previous programme.
        return catchup(request, channel_id, when + 60)

    def xtream_timeshift(request, match):
        return _timeshift(request, urllib.parse.unquote(match.group("user")),
                          urllib.parse.unquote(match.group("pw")),
                          int(match.group("num")), match.group("start"))

    def xtream_timeshift_php(request, _match):
        def arg(name):
            return (request.query.get(name) or [""])[0]
        digits = re.match(r"\d+", arg("stream"))
        return _timeshift(request, arg("username"), arg("password"),
                          int(digits.group()) if digits else None, arg("start"))

    def vod_manifest(request, match):
        # `/movie/<user>/<pass>/<num>.mpd`, `/series/...` and `/vod/manifest/`
        # all land here. Anything after `.mpd` (a `|licence` suffix a player
        # did not strip, percent-encoded or not) is ignored by the pattern.
        if "user" in match.groupdict() and not _xtream_ok(*_path_login(match)):
            return _refused()
        if _unlinked():
            return pair_card(request, dash=True)
        key = _vod_key(match)
        num = match.group("num")
        base = f"{request.scheme}://{request.host}"
        return transport.manifest(
            key, f"{base}/vod/seg/{num}/", licence_url=xtream.licence_url(base, int(num)),
        )

    def vod_segment(request, match):
        key = _vod_key(match)
        prefix = f"/vod/seg/{match.group('num')}/"
        rest = request.raw_path[len(prefix):] if request.raw_path.startswith(prefix) else ""
        return transport.segment(key, rest, request.headers.get("range"))

    def vod_licence(request, match):
        return transport.licence(
            _vod_key(match),
            request.body,
            request.headers.get("content-type", "application/octet-stream"),
        )

    router.add("GET", r"/player_api\.php", player_api)

    # Classic Xtream panel scripts: the playlist and the guide under the names
    # Xtream clients ask for. Same documents as /playlist.m3u and /epg.xml.
    def xtream_m3u(request, match):
        return m3u(request, match) if _xtream_ok(*_query_login(request)) else _refused()

    def xtream_xmltv(request, match):
        return epg_xml(request, match) if _xtream_ok(*_query_login(request)) else _refused()

    def xtream_settings(_request, _match):
        if credentials is None:
            return _error(404, "no settings store")
        return _json(credentials.view())

    def xtream_settings_save(request, _match):
        if credentials is None:
            return _error(404, "no settings store")
        try:
            body = json.loads(request.body or b"{}")
        except ValueError:
            return _error(400, "body must be JSON")
        try:
            if body.get("clear"):
                return _json(credentials.clear(body.get("current")))
            return _json(credentials.set(body.get("username", ""), body.get("password", ""),
                                         body.get("current")))
        except ValueError as err:  # CredentialError
            return _error(400, str(err))

    router.add(
        "GET",
        r"/timeshift/(?P<user>[^/]+)/(?P<pw>[^/]+)/\d+/(?P<start>\d{4}-\d{2}-\d{2}:\d{2}-\d{2})/(?P<num>\d+)\..*",
        xtream_timeshift,
    )
    router.add("GET", r"/streaming/timeshift\.php", xtream_timeshift_php)
    router.add("GET", r"/get\.php", xtream_m3u)
    router.add("GET", r"/xmltv\.php", xtream_xmltv)
    router.add("GET", r"/live/(?P<user>[^/]+)/(?P<pw>[^/]+)/(?P<num>\d+)\.[A-Za-z0-9]+.*", xtream_live)
    router.add("GET", r"/api/xtream", xtream_settings)
    router.add("POST", r"/api/xtream", xtream_settings_save)
    router.add("GET", r"/(?:movie|series)/(?P<user>[^/]+)/(?P<pw>[^/]+)/(?P<num>\d+)\.mpd.*", vod_manifest)
    router.add("GET", r"/vod/manifest/(?P<num>\d+)\.mpd", vod_manifest)
    router.add("GET", r"/vod/seg/(?P<num>\d+)/(?P<rest>.+)", vod_segment)
    router.add("POST", r"/vod/licence/(?P<num>\d+)", vod_licence)
