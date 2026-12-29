"""Live TV over M3U: the playlist, manifests, segments, licences and catch-up."""

from __future__ import annotations

import time

from ...domain.models import Reply
from .. import xtream
from ..http import _error
from ..player import (
    pairing_playlist,
    playlist,
    wants_android_flavor,
)


def register(router, ctx) -> None:
    _catchup_days = ctx._catchup_days
    _unlinked = ctx._unlinked
    catalogue = ctx.catalogue
    epg = ctx.epg
    pair_card = ctx.pair_card
    pairing = ctx.pairing
    session = ctx.session
    stream = ctx.stream
    transport = ctx.transport
    vod = ctx.vod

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

    router.add("GET", r"/manifest/(?P<id>[a-z0-9_]+)\.mpd", manifest)
    router.add("GET", r"/catchup/(?P<id>[a-z0-9_]+)/(?P<utc>\d+)(?:/\d+)?(?:\.mpd)?", catchup_m3u)
    router.add("GET", r"/seg/(?P<id>[a-z0-9_]+)/(?P<rest>.+)", segment)
    router.add("GET", r"/playlist\.m3u", m3u)
    router.add("POST", r"/licence/(?P<id>[a-z0-9_]+)", licence)

    # Shared with the other route modules.
    ctx.catchup = catchup
    ctx.licence = licence
    ctx.m3u = m3u
    ctx.manifest = manifest
    ctx.replays = replays
    ctx.segment = segment
