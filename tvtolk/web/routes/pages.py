"""Pages and read-only views: the web page, health, status, the guide."""

from __future__ import annotations

import datetime
import urllib.parse

from ...domain.errors import (
    LoginError,
    NotAuthenticated,
)
from ...domain.models import Reply
from ..http import _error, _json
from ..player import (
    STATIC_TYPES,
    player_page,
    static_file,
)


def register(router, ctx) -> None:
    catalogue = ctx.catalogue
    debug_on = ctx.debug_on
    epg = ctx.epg
    playback = ctx.playback
    profiles = ctx.profiles
    session = ctx.session
    tls_port = ctx.tls_port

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

    def static(_request, match):
        name = match.group("name")
        body = static_file(name)
        if body is None:
            return _error(404, "not found", path=f"/static/{name}")
        # Revalidate every time: a small page, and a stale script after an
        # update is the confusing kind of bug.
        return Reply(200, {"content-type": STATIC_TYPES[name], "cache-control": "no-cache"}, body)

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

    router.add("GET", r"/", home)
    router.add("GET", r"/static/(?P<name>[a-z]+\.(?:css|js))", static)
    router.add("GET", r"/setup", setup)
    router.add("GET", r"/epg\.xml", epg_xml)
    router.add("GET", r"/healthz", health)
    router.add("GET", r"/api/status", status)
    router.add("GET", r"/api/channels", channels)
    router.add("GET", r"/api/now", now_playing)
    router.add("GET", r"/api/ticket/(?P<id>[a-z0-9_]+)", ticket)

    # Shared with the other route modules.
    ctx.channels = channels
    ctx.epg_xml = epg_xml
    ctx.status = status
