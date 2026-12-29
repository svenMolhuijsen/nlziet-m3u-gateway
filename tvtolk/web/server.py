"""A tiny threaded HTTP server, stdlib only.

Why not Flask/FastAPI: this process serves one household. Its hot path is
segment relaying, which is byte shovelling, not routing. A framework would add
a dependency and an install step on a box whose only job is to stay running -
so `http.server` with a tiny router is the right size.

The router is explicit rather than decorator-based: one place lists every
route, which is what you want when auditing what this thing exposes on your
LAN.

Why errors are mapped here and not in each handler: a route should read as
"what it does", and every route fails in the same handful of ways (unknown
channel, no session, upstream said no, path we refuse to relay). Mapping the
domain errors to statuses once means a new route gets correct failure
behaviour without remembering to copy it.
"""

from __future__ import annotations

import base64
import datetime
import json
import re
import os
import ssl
import sys
import time
import urllib.parse
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable

from .. import __version__
from ..domain.errors import (
    ApiError,
    BadRequest,
    LoginError,
    NotAuthenticated,
    UpstreamError,
)
from ..domain.models import Reply
from ..ports import Catalogue
from ..services.playback import PlaybackService
from ..services.profile import ProfileSessions
from ..services.session import SessionService
from ..services.transport import TransportService, inject_base
from .player import (
    pairing_playlist,
    player_page,
    playlist,
    wants_android_flavor,
)
from . import xtream
from .qr import png as qr_png
from .qr import svg as qr_svg
from .stream import PairingStream, StreamUnavailable

Handler = Callable[["Request", re.Match], Reply]

# A Widevine challenge is a few KB; a manifest is smaller. Refusing anything
# past this keeps a LAN neighbour from making the daemon allocate arbitrarily
# much memory with one POST.
MAX_BODY = 1 << 20


@dataclass(frozen=True)
class Request:
    """What a handler is allowed to see about one HTTP request.

    `raw_path` keeps the query string exactly as the player sent it. It is
    needed for segments: the `hdntl` token lives in the query, and
    re-serialising the parsed query would re-encode characters the CDN is
    strict about.
    """

    method: str
    path: str
    raw_path: str
    query: dict[str, list[str]]
    headers: dict[str, str]
    body: bytes
    # Whether this request arrived over TLS. It is a fact about the socket,
    # not something the client can claim, so it is set by the server.
    secure: bool = False

    @property
    def host(self) -> str:
        """The authority the player used, so we can send it back to itself."""
        return self.headers.get("host") or "localhost"

    @property
    def user_agent(self) -> str:
        """The client's User-Agent, lowercased. Used only to pick the licence
        flavor when the URL does not say; never trusted for anything else."""
        return self.headers.get("user-agent", "").lower()

    @property
    def scheme(self) -> str:
        # The scheme the player used, because every URL we hand back has to stay
        # on it: an https page that receives an http:// segment URL is blocked
        # as mixed content, and a browser only exposes EME on https. So believe
        # our own socket first, then the header a terminating proxy sets.
        if self.secure or self.headers.get("x-forwarded-proto") == "https":
            return "https"
        return "http"


def _json(payload, status: int = 200) -> Reply:
    body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    return Reply(status, {"content-type": "application/json; charset=utf-8"}, body)


def _error(status: int, message: str, **extra) -> Reply:
    payload = {"error": message}
    payload.update(extra)
    return _json(payload, status)


class Router:
    def __init__(self) -> None:
        self._routes: list[tuple[str, re.Pattern, Handler]] = []

    def add(self, method: str, pattern: str, handler: Handler) -> None:
        self._routes.append((method, re.compile(f"^{pattern}$"), handler))

    def dispatch(self, request: Request) -> Reply:
        # Some players probe a stream with HEAD before they GET it. It is the
        # same resource, so route it as a GET; `_respond` sends the headers and
        # the length, but no body. A HEAD on a POST-only route stays a 404.
        method = "GET" if request.method == "HEAD" else request.method
        for route_method, pattern, handler in self._routes:
            match = pattern.match(request.path)
            if not match or route_method != method:
                continue
            try:
                return handler(request, match)
            except KeyError as err:
                return _error(404, "unknown channel", channel=str(err).strip("'"))
            except BadRequest as err:
                return _error(400, str(err))
            except (NotAuthenticated, LoginError) as err:
                return _error(503, "not authenticated", detail=str(err))
            except ApiError as err:
                # The upstream said no; the number tells the player (and me)
                # whether it was auth, entitlement or a broken endpoint.
                return _error(
                    502, "upstream refused", upstream_status=err.status,
                    detail=str(err),
                )
            except UpstreamError as err:
                return _error(502, "upstream unreachable", detail=str(err))
        return _error(404, "not found", path=request.path)


def build_router(
    catalogue: Catalogue,
    playback: PlaybackService,
    session: SessionService,
    profiles: ProfileSessions,
    transport: TransportService,
    debug: bool,
    tls_port: int | None = None,
    pairing=None,
    stream: PairingStream | None = None,
    epg=None,
    vod=None,
    credentials=None,
    store=None,
    app_settings=None,
    sync=None,
    api=None,
) -> Router:
    router = Router()
    debug_on = debug if callable(debug) else (lambda: debug)

    def _catchup_days() -> int:
        return app_settings.catchup_days() if app_settings is not None else 1

    def _vod_on() -> bool:
        return app_settings.vod() if app_settings is not None else True

    def _xtream_ok(username, password) -> bool:
        return credentials is None or credentials.check(username, password)

    def _query_login(request):
        q = request.query
        return (q.get("username") or [""])[0], (q.get("password") or [""])[0]

    def _path_login(match):
        return (urllib.parse.unquote(match.group("user")),
                urllib.parse.unquote(match.group("pw")))

    def _refused():
        return _error(401, "wrong Xtream username or password")

    def health(_request, _match):
        return _json({"ok": True})

    def status(_request, _match):
        try:
            count = len(catalogue.channels())
        except Exception:  # noqa: BLE001
            # A status endpoint that goes blank because one part of it failed
            # is useless exactly when it is needed. The session fields are what
            # decide whether the pairing screen appears, and those never need
            # the catalogue.
            count = None
        return _json({
            "session": session.status(),
            "profile": profiles.status(),
            "channels": count,
            # Advertised so a player page opened over http can tell the user
            # which https URL to use instead: EME exists only in a secure
            # context, and a browser does not know our other listener exists.
            "https_port": tls_port,
        })

    def channels(_request, _match):
        rows = [
            {
                "id": c.id,
                "name": c.name,
                "number": c.number,
                "logo": c.logo,
                "replay": c.replay,
            }
            for c in catalogue.channels().values()
        ]
        return _json(rows)

    def ticket(_request, match):
        if not debug_on():
            return _error(404, "debug routes disabled")
        t = playback.ticket(match.group("id"))
        return _json({
            "channel": t.channel,
            "title": t.title,
            "content": t.content_id,
            "session": t.session_id,
            "manifest": t.manifest_url,
            # The licence URL carries a capability token; showing the host is
            # enough to debug which proxy answered.
            "licence_host": urllib.parse.urlparse(t.licence_url).netloc,
            # Named, not valued: this endpoint is a debugging aid, and a
            # browser tab is not the place for a bearer header.
            "header_names": sorted(t.headers),
        })

    # Catch-up plays an aired programme as on-demand content, but an M3U player
    # keeps sending the licence request to the channel's own `/licence/<id>`
    # (that is what its KODIPROP line says). So while a channel is playing a
    # replay, its licence route answers for the replay. Tuning back to live
    # (the live manifest) ends that.
    replays: dict[str, tuple[str, float]] = {}
    REPLAY_HOLD = 6 * 3600

    def _licence_key(channel_id: str) -> str:
        held = replays.get(channel_id)
        return held[0] if held and held[1] > time.time() else channel_id

    def catchup(request, channel_id: str, when: float):
        if _unlinked():
            return pair_card(request, dash=True)
        if epg is None or vod is None:
            return _error(404, "catch-up needs the guide and the on-demand catalogue")
        if _catchup_days() == 0:
            return _error(404, "catch-up is turned off in the settings")
        entry = epg.at(channel_id, when, days_back=_catchup_days())
        if entry is None or not entry.content_id:
            return _error(404, "no programme in the guide at that time", channel=channel_id)
        if not entry.replay:
            return _error(403, "NLZiet offers no replay for this programme", title=entry.title)
        num = vod.replay_num(entry.content_id)
        key = f"vod:{entry.content_id}"
        replays[channel_id] = (key, time.time() + REPLAY_HOLD)
        base = f"{request.scheme}://{request.host}"
        return transport.manifest(
            key, f"{base}/vod/seg/{num}/", licence_url=xtream.licence_url(base, num),
        )

    def catchup_m3u(request, match):
        # `catchup-source` in the playlist: /catchup/<channel>/<utc>[/<utcend>].mpd
        # +30 s: `{utc}` is the programme's start, and a guide a few seconds off
        # from ours must not land at the end of the programme before it.
        return catchup(request, match.group("id"), float(match.group("utc")) + 30)

    def manifest(request, match):
        if _unlinked():
            return pair_card(request, dash=True)
        channel_id = match.group("id")
        replays.pop(channel_id, None)
        # Trailing slash matters: it makes every relative segment resolve
        # against this directory instead of replacing the last path part.
        base = f"{request.scheme}://{request.host}/seg/{channel_id}/"
        return transport.manifest(channel_id, base)

    def segment(request, match):
        channel_id = match.group("id")
        prefix = f"/seg/{channel_id}/"
        # Slice the raw path rather than re-encoding the parsed one: the hdntl
        # query token must reach the CDN byte-for-byte as the manifest had it.
        rest = request.raw_path[len(prefix):] if request.raw_path.startswith(prefix) else ""
        return transport.segment(channel_id, rest, request.headers.get("range"))

    def licence(request, match):
        return transport.licence(
            _licence_key(match.group("id")),
            request.body,
            request.headers.get("content-type", "application/octet-stream"),
        )

    def home(_request, _match):
        # HTML lives in the web layer; this handler only sets the type.
        return Reply(
            200,
            {"content-type": "text/html; charset=utf-8"},
            player_page().encode("utf-8"),
        )

    def setup(_request, _match):
        # The old "connect your player" page. Everything on it now lives on
        # the front page (links, the app table), so old links land there.
        return Reply(302, {"location": "/#apps", "cache-control": "no-store"}, b"")

    def epg_xml(_request, _match):
        # The programme guide as XMLTV. A player that read `url-tvg` from the
        # playlist fetches this; it is cached for hours in the service, so this
        # handler is a thin pass-through. No session means no guide, but it is
        # not worth a 503 that a player would surface as an error - an empty
        # (header-only) XMLTV lets channels still list, just without listings.
        if epg is None:
            return _error(404, "epg not available")
        try:
            body = epg.xmltv()
        except (NotAuthenticated, LoginError):
            body = '<?xml version="1.0" encoding="UTF-8"?>\n<tv generator-info-name="tvtolk"></tv>'
        return Reply(
            200,
            {
                "content-type": "application/xml; charset=utf-8",
                # A guide is good for hours; let the player cache it too rather
                # than re-pull a few hundred KB on every channel change.
                "cache-control": "max-age=3600",
            },
            body.encode("utf-8"),
        )

    def pair_view(_request, _match):
        if pairing is None:
            return _error(404, "pairing not available")
        return _json(pairing.view())

    def pair_start(_request, _match):
        if pairing is None:
            return _error(404, "pairing not available")
        # Synchronous on purpose: minting a code is one POST, and the panel
        # wants the code in the same response that asks for it. The waiting is
        # the worker's job, not this request's.
        return _json(pairing.start())

    def pair_qr(_request, _match):
        """The code as an image, because a playlist cannot draw text.

        `tvg-logo` is the only place an M3U player shows a picture, so this is
        how a QR reaches a TV that is not running our page.
        """
        if pairing is None:
            return _error(404, "pairing not available")
        view = pairing.view()
        if view["state"] != "pending" or not view["url"]:
            # A code that has expired is not worth encoding: it would scan into
            # a dead end, which is worse than a missing picture.
            return _error(404, "no pairing code on screen", state=view["state"])
        return Reply(
            200,
            {
                "content-type": "image/png",
                # The image is the current code and nothing else.
                "cache-control": "no-store",
            },
            qr_png(view["url"]),
        )

    def pair_qr_svg(_request, _match):
        """The code as a vector image, for the browser page (sharp at any size)."""
        if pairing is None:
            return _error(404, "pairing not available")
        view = pairing.view()
        if view["state"] != "pending" or not view["url"]:
            return _error(404, "no pairing code on screen", state=view["state"])
        return Reply(
            200,
            {"content-type": "image/svg+xml", "cache-control": "no-store"},
            qr_svg(view["url"]).encode("utf-8"),
        )

    def now_playing(_request, _match):
        """What is on now and next, per channel, from the stored guide.

        For the browser page's channel list. Reads the same rows as
        /epg.xml, so it costs NLZiet nothing.
        """
        if epg is None:
            return _json({})
        now = datetime.datetime.now().astimezone()
        out = {}
        for cid in catalogue.channels():
            current = upcoming = None
            for entry in epg.listings(cid):
                try:
                    start = datetime.datetime.fromisoformat(entry.start)
                    end = datetime.datetime.fromisoformat(entry.end)
                except ValueError:
                    continue
                if start <= now < end:
                    current = entry
                elif start >= now and upcoming is None:
                    upcoming = entry
                    break
            out[cid] = {
                "now": current and {"title": current.title, "start": current.start,
                                    "end": current.end},
                "next": upcoming and {"title": upcoming.title, "start": upcoming.start},
            }
        return _json(out)

    def m3u(request, _match):
        base = f"{request.scheme}://{request.host}"
        if pairing is not None and not session.status().get("paired"):
            # An M3U player can show a channel name, a logo and a stream, so
            # when there is no session the playlist becomes the pairing screen:
            # opening it mints a code, the name carries it, the logo is its QR,
            # and the entry plays a video of the same thing (when ffmpeg is
            # there to encode it).
            view = pairing.start()
            return Reply(
                200,
                {"content-type": "audio/x-mpegurl; charset=utf-8"},
                pairing_playlist(
                    base, view, stream=bool(stream and stream.available())
                ).encode("utf-8"),
            )
        # Which licence-key shape: Kodi's four-field `||R{SSM}|R` wrapper, or
        # the plain URL Android MediaDrm players (OTT Navigator, Prysm) want.
        # An explicit `?android=1`/`?android=0` (or `?flavor=android`) always
        # wins; otherwise we read the User-Agent so the right flavor is served
        # with no query string at all.
        query = request.query
        if "android" in query or "flavor" in query:
            android = (
                query.get("android", [""])[0] not in ("", "0")
                or query.get("flavor", [""])[0] == "android"
            )
        else:
            android = wants_android_flavor(request.user_agent)
        text = playlist(base, catalogue.channels(), android=android,
                        catchup_days=_catchup_days())
        return Reply(
            200,
            {"content-type": "audio/x-mpegurl; charset=utf-8"},
            text.encode("utf-8"),
        )

    def _unlinked() -> bool:
        return pairing is not None and not session.status().get("paired")

    def pair_card(request, dash: bool):
        """What every stream route plays while there is no session: the pairing
        card with the code, as DASH when the player asked for an .mpd and as
        HLS otherwise. So a TV whose channel list still has the old channels
        shows how to link again instead of a bare 503."""
        if not dash:
            return pair_stream(request, None)
        if stream is None or not stream.available():
            return _error(503, "not linked to NLZiet; open the TVtolk page to link")
        view = pairing.view()
        if view["state"] != "pending":
            view = pairing.start()
        if view["state"] != "pending" or not view["code"]:
            return _error(503, "no pairing code", detail=view.get("detail") or view["state"])
        try:
            body = stream.dash(view["code"], view["url"], view["page"]).decode("utf-8")
        except StreamUnavailable as err:
            return _error(503, "pairing stream unavailable", detail=str(err))
        base = f"{request.scheme}://{request.host}/pair/stream/{view['code']}/"
        return Reply(200, {"content-type": "application/dash+xml", "cache-control": "no-store"},
                     inject_base(body, base).encode("utf-8"))

    def pair_stream(_request, _match):
        """The pairing entry as a channel: H.264 in HLS, no audio, no DRM.

        This is what a player that cannot draw anything but a video gets. The
        code it shows is whatever is on screen now; if nothing is, one is
        minted, so pressing the channel again after an hour gives a live code
        rather than a frozen one that has expired.
        """
        if pairing is None or stream is None or not stream.available():
            return _error(404, "no pairing stream")
        view = pairing.view()
        if view["state"] != "pending":
            view = pairing.start()
        if view["state"] != "pending" or not view["code"]:
            return _error(
                503, "no pairing code",
                detail=view.get("detail") or view["state"],
            )
        try:
            body = stream.playlist(view["code"], view["url"], view["page"])
        except StreamUnavailable as err:
            return _error(503, "pairing stream unavailable", detail=str(err))
        return Reply(
            200,
            {
                "content-type": "application/vnd.apple.mpegurl",
                # The playlist names the current code's segments; a cached copy
                # would keep pointing at a clip for a code that is gone.
                "cache-control": "no-store",
            },
            body,
        )

    def pair_segment(_request, match):
        if stream is None:
            return _error(404, "no pairing stream")
        data = stream.segment(match.group("code"), match.group("name"))
        if data is None:
            return _error(404, "no such segment")
        return Reply(
            200,
            # MPEG-TS for the HLS clip, fragmented MP4 for the DASH one.
            {"content-type": "video/iso.segment" if match.group("name").endswith(".m4s") else "video/mp2t",
             "cache-control": "no-store"},
            data,
        )

    router.add("GET", r"/", home)
    router.add("GET", r"/setup", setup)
    router.add("GET", r"/epg\.xml", epg_xml)
    router.add("GET", r"/healthz", health)
    router.add("GET", r"/api/status", status)
    router.add("GET", r"/api/channels", channels)
    router.add("GET", r"/api/pair", pair_view)
    router.add("POST", r"/api/pair", pair_start)
    router.add("GET", r"/pair/qr\.png", pair_qr)
    router.add("GET", r"/pair/qr\.svg", pair_qr_svg)
    router.add("GET", r"/api/now", now_playing)
    router.add("GET", r"/pair/stream\.m3u8", pair_stream)
    router.add(
        "GET", r"/pair/stream/(?P<code>[A-Za-z0-9]+)/(?P<name>seg\d+\.ts|init\.m4s|chunk\d+\.m4s)",
        pair_segment,
    )
    router.add("GET", r"/api/ticket/(?P<id>[a-z0-9_]+)", ticket)
    router.add("GET", r"/manifest/(?P<id>[a-z0-9_]+)\.mpd", manifest)
    router.add("GET", r"/catchup/(?P<id>[a-z0-9_]+)/(?P<utc>\d+)(?:/\d+)?(?:\.mpd)?", catchup_m3u)
    router.add("GET", r"/seg/(?P<id>[a-z0-9_]+)/(?P<rest>.+)", segment)
    router.add("GET", r"/playlist\.m3u", m3u)
    router.add("POST", r"/licence/(?P<id>[a-z0-9_]+)", licence)
    # -- on demand (Xtream catalogue + playback) ------------------------------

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

    router.add("GET", r"/timeshift/(?P<user>[^/]+)/(?P<pw>[^/]+)/\d+/(?P<start>\d{4}-\d{2}-\d{2}:\d{2}-\d{2})/(?P<num>\d+)\..*", xtream_timeshift)
    router.add("GET", r"/streaming/timeshift\.php", xtream_timeshift_php)
    router.add("GET", r"/get\.php", xtream_m3u)
    router.add("GET", r"/xmltv\.php", xtream_xmltv)
    router.add("GET", r"/live/(?P<user>[^/]+)/(?P<pw>[^/]+)/(?P<num>\d+)\.[A-Za-z0-9]+.*", xtream_live)
    # The address people should put in their apps. The page shows links built
    # from it; it defaults to the address the browser used, which is wrong
    # when that was localhost or a LAN IP and the apps live on a tailnet.
    PUBLIC_URL_KEY = "web:public_url"

    def public_url_get(request, _match):
        saved = store.get(PUBLIC_URL_KEY) if store is not None else None
        return _json({"public_url": saved[1] if saved else "",
                      "seen": f"{request.scheme}://{request.host}"})

    def public_url_set(request, _match):
        if not _admin_ok(request):
            return _admin_refused()
        if store is None:
            return _error(404, "no settings store")
        try:
            value = str(json.loads(request.body or b"{}").get("public_url") or "").strip().rstrip("/")
        except ValueError:
            return _error(400, "body must be JSON")
        if value:
            parsed = urllib.parse.urlparse(value)
            if parsed.scheme not in ("http", "https") or not parsed.netloc or parsed.path or parsed.query:
                return _error(400, "vul een adres in als https://naam.voorbeeld.ts.net (zonder pad)")
            store.put(PUBLIC_URL_KEY, value)
        else:
            store.delete_prefix_except(PUBLIC_URL_KEY, set())
        return public_url_get(request, _match)

    # -- settings page ---------------------------------------------------------
    # Behind the Xtream login once one is set (HTTP Basic, sent by the page),
    # so not everyone on the network can unpair or reconfigure the server.
    # Without a login set the page is open, and says so.
    def _admin_ok(request) -> bool:
        if credentials is None or not credentials.view().get("protected"):
            return True
        header = request.headers.get("authorization", "")
        if not header.lower().startswith("basic "):
            return False
        try:
            user, _, pw = base64.b64decode(header[6:]).decode("utf-8").partition(":")
        except ValueError:
            return False
        return credentials.check(user, pw)

    def _admin_refused():
        return _error(401, "log in with the Xtream username and password")

    def admin_view(request, _match):
        if not _admin_ok(request):
            return _admin_refused()
        if app_settings is None:
            return _error(404, "no settings store")
        try:
            hidden = app_settings.hidden()
            channels = [
                {"id": c.id, "name": c.name, "logo": c.logo, "number": c.number,
                 "hidden": c.id in hidden}
                for c in catalogue.all_channels().values()
            ]
        except Exception:  # noqa: BLE001 - the catalogue may be unreachable
            channels = []
        state = session.status()
        return _json({
            "settings": app_settings.view(),
            "channels": channels,
            "protected": bool(credentials and credentials.view().get("protected")),
            "account": {
                "paired": bool(state.get("paired")),
                "expires_in": state.get("expires_in"),
                "can_renew": bool(state.get("can_relogin")),
                "profile": profiles.status().get("profile") if profiles is not None else None,
            },
            "status": {
                "sync": sync.view() if sync is not None else None,
                "calls_today": api.calls_today() if api is not None else None,
                "films": len(vod.titles()) if vod is not None else 0,
                "series": len(vod.series_list()) if vod is not None else 0,
            },
        })

    def admin_save(request, _match):
        if not _admin_ok(request):
            return _admin_refused()
        if app_settings is None:
            return _error(404, "no settings store")
        try:
            changes = json.loads(request.body or b"{}")
            if not isinstance(changes, dict):
                raise ValueError("body must be a JSON object")
            view = app_settings.update(changes)
        except ValueError as err:
            return _error(400, str(err))
        if epg is not None and ({"guide_days", "hidden", "order"} & set(changes)):
            # The guide document lists channels and days; rebuild it from the
            # stored rows on the next read (only a new day costs NLZiet calls).
            epg._cache = None
        return _json(view)

    def admin_unpair(request, _match):
        if not _admin_ok(request):
            return _admin_refused()
        session.forget()
        if profiles is not None:
            profiles.invalidate()
        return _json({"paired": False})

    def admin_sync(request, _match):
        if not _admin_ok(request):
            return _admin_refused()
        if sync is None:
            return _error(404, "no background sync")
        started = sync.run_now()
        return _json({"started": started, **sync.view()}, 202 if started else 429)

    router.add("GET", r"/api/admin", admin_view)
    router.add("POST", r"/api/admin/settings", admin_save)
    router.add("POST", r"/api/admin/unpair", admin_unpair)
    router.add("POST", r"/api/admin/sync", admin_sync)
    router.add("GET", r"/api/settings", public_url_get)
    router.add("POST", r"/api/settings", public_url_set)
    router.add("GET", r"/api/xtream", xtream_settings)
    router.add("POST", r"/api/xtream", xtream_settings_save)
    router.add("GET", r"/(?:movie|series)/(?P<user>[^/]+)/(?P<pw>[^/]+)/(?P<num>\d+)\.mpd.*", vod_manifest)
    router.add("GET", r"/vod/manifest/(?P<num>\d+)\.mpd", vod_manifest)
    router.add("GET", r"/vod/seg/(?P<num>\d+)/(?P<rest>.+)", vod_segment)
    router.add("POST", r"/vod/licence/(?P<num>\d+)", vod_licence)
    return router


def server_context(cert: Path, key: Path) -> ssl.SSLContext:
    """A TLS context for the https listener.

    Why this is opt-in and separate from the http listener: Kodi's
    inputstream.adaptive verifies certificates against its own bundle, so a
    self-signed certificate would break a working Kodi setup, while a browser
    refuses to expose EME without https. One process, two listeners, each
    client picks the one it can handle.

    Verification stays on (no CERT_NONE anywhere): the daemon holds the user's
    session, so a client that cannot verify us should not be talking to us.
    """
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    # TLS 1.2 is the floor: Widevine licence POSTs carry a capability token.
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert, key)
    return ctx


def make_server(
    host: str,
    port: int,
    router: Router,
    tls: ssl.SSLContext | None = None,
    log=False,
    cors=None,
) -> ThreadingHTTPServer:
    # `log` and `cors` may be callables, read per request, so the settings
    # page can change them without a restart.
    log_on = log if callable(log) else (lambda: log)
    class _Server(ThreadingHTTPServer):
        def handle_error(self, request, client_address) -> None:
            # Players drop connections all the time: a seek abandons a segment,
            # a tab closes mid-download, a licence POST is retried. That is
            # normal traffic, not a fault to spill a traceback over on a daemon
            # that runs unattended for days.
            if isinstance(sys.exc_info()[1], (ConnectionError, ssl.SSLError)):
                return
            super().handle_error(request, client_address)

    # Browser apps (e.g. a web IPTV player) can only read the playlist, guide and
    # manifests cross-origin when we name their origin. Opt-in and exact-match:
    # TVTOLK_CORS_ORIGINS="https://a.example,https://b.example". Empty = no CORS.
    env_origins = {
        o.strip().rstrip("/")
        for o in os.environ.get("TVTOLK_CORS_ORIGINS", "").split(",")
        if o.strip()
    }
    cors_origins = cors if callable(cors) else (lambda: env_origins)

    class _Handler(BaseHTTPRequestHandler):
        server_version = f"tvtolk/{__version__}"
        protocol_version = "HTTP/1.1"  # keep-alive: players reuse connections
        # Read by every Request this handler builds: see Request.scheme.
        secure = tls is not None

        def do_GET(self):  # noqa: N802 - name fixed by BaseHTTPRequestHandler
            self._respond("GET")

        def do_HEAD(self):  # noqa: N802 - some players probe before they read
            self._respond("HEAD")

        def do_POST(self):  # noqa: N802
            self._respond("POST")

        def do_OPTIONS(self):  # noqa: N802 - CORS preflight from browser players
            self.send_response(204 if self._cors_origin() else 403)
            self._send_cors()
            self.send_header("Access-Control-Allow-Methods", "GET, HEAD, POST, OPTIONS")
            self.send_header(
                "Access-Control-Allow-Headers",
                self.headers.get("Access-Control-Request-Headers") or "Content-Type",
            )
            self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _cors_origin(self):
            origin = (self.headers.get("Origin") or "").rstrip("/")
            return origin if origin and origin in cors_origins() else None

        def _send_cors(self) -> None:
            origin = self._cors_origin()
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Expose-Headers", "Content-Length, Content-Type")
                self.send_header("Vary", "Origin")

        def _request(self, method: str) -> Request:
            split = urllib.parse.urlsplit(self.path)
            length = int(self.headers.get("content-length") or 0)
            if length > MAX_BODY:
                # Read and discard nothing; answering and closing is enough.
                raise ValueError("request body too large")
            return Request(
                method=method,
                path=split.path,
                raw_path=self.path,
                query=urllib.parse.parse_qs(split.query, keep_blank_values=True),
                headers={k.lower(): v for k, v in self.headers.items()},
                body=self.rfile.read(length) if length else b"",
                secure=self.secure,
            )

        def _respond(self, method: str) -> None:
            try:
                reply = router.dispatch(self._request(method))
            except ValueError as err:
                # We refused to read the body, so the rest of it is still in
                # the socket; keep-alive would read it as the next request.
                self.close_connection = True
                reply = _error(413, str(err))
            if log_on():
                # Path without the hdntl token: it is a capability that is
                # worth keeping out of scrollback and out of any log that gets
                # pasted into an issue.
                path = self.path.split("?", 1)[0]
                # Xtream puts the login in the path: /live/<user>/<pw>/1.ts.
                path = re.sub(r"^/(live|movie|series)/[^/]+/[^/]+/", r"/\1/***/***/", path)
                print(
                    f"{method} {path} -> {reply.status} ({len(reply.body)} B)",
                    flush=True,
                )
            self.send_response(reply.status)
            for key, value in reply.headers.items():
                self.send_header(key, value)
            # Always our own length: after a manifest rewrite the upstream one
            # would be a lie, and with keep-alive a wrong length hangs the
            # player instead of failing it.
            self.send_header("Content-Length", str(len(reply.body)))
            self._send_cors()
            self.end_headers()
            if method != "HEAD":
                self.wfile.write(reply.body)

        def log_message(self, fmt, *args):  # quieter than the default
            return

    server = _Server((host, port), _Handler)
    if tls is not None:
        # Wrap the listening socket rather than each connection: accept() then
        # hands out SSL sockets, and a client whose handshake fails breaks
        # only its own handler thread, not the accept loop.
        server.socket = tls.wrap_socket(server.socket, server_side=True)
    return server
