"""Pairing: the code, its QR, and the pairing card players can play."""

from __future__ import annotations

from ...domain.models import Reply
from ...services.transport import inject_base
from ..http import _error, _json
from ..qr import png as qr_png
from ..qr import svg as qr_svg
from ..stream import StreamUnavailable


def register(router, ctx) -> None:
    pairing = ctx.pairing
    session = ctx.session
    stream = ctx.stream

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

    router.add("GET", r"/api/pair", pair_view)
    router.add("POST", r"/api/pair", pair_start)
    router.add("GET", r"/pair/qr\.png", pair_qr)
    router.add("GET", r"/pair/qr\.svg", pair_qr_svg)
    router.add("GET", r"/pair/stream\.m3u8", pair_stream)
    router.add(
        "GET", r"/pair/stream/(?P<code>[A-Za-z0-9]+)/(?P<name>seg\d+\.ts|init\.m4s|chunk\d+\.m4s)",
        pair_segment,
    )

    # Shared with the other route modules.
    ctx._unlinked = _unlinked
    ctx.pair_card = pair_card
