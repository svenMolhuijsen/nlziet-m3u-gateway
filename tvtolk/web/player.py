"""The two things a human opens: a browser player and an M3U.

Nothing here is a service: it is HTML and text, generated from the catalogue.
It has to know three URLs per channel (manifest, licence, segment base) and no
more, which is why it lives in `web` and not in a service layer.

Why Shaka: it is the reference EME/DASH player in a browser, so a Widevine
failure reports a readable error instead of a black rectangle. It is loaded
from a CDN because bundling a 400 KB player into a stdlib-only daemon would be
the only dependency in the project; the page says so when the CDN is
unreachable.

Why the M3U carries `#KODIPROP` lines: Kodi's `inputstream.adaptive` needs to
be told the stream is DASH-with-Widevine *before* it opens the URL, and it
cannot infer the licence endpoint from the manifest, because that endpoint is
ours.
"""

from __future__ import annotations

from pathlib import Path

from ..domain.models import Channel

# One placeholder, replaced with the initial channel id. Kept as a plain
# string rather than a template engine: the page has no other variables, and
# a format string would collide with every `{` in the JavaScript.
STATIC = Path(__file__).resolve().parent / "static"
# The page, its stylesheet and its script live in `static/` as plain files, so
# they can be edited, linted and diffed as HTML, CSS and JavaScript.
STATIC_TYPES = {
    "index.html": "text/html; charset=utf-8",
    "style.css": "text/css; charset=utf-8",
    "app.js": "text/javascript; charset=utf-8",
}


def static_file(name: str) -> bytes | None:
    """One of the page's own files, or None for anything else."""
    if name not in STATIC_TYPES:
        return None  # a fixed list: no path from the request reaches the disk
    return (STATIC / name).read_bytes()


def page_sources() -> str:
    """The page with its stylesheet and script, as one text, for checks that
    look across them (every `data-i18n` key has an English entry, and so on)."""
    return "\n".join((STATIC / name).read_text(encoding="utf-8") for name in STATIC_TYPES)


def player_page() -> str:
    return (STATIC / "index.html").read_text(encoding="utf-8")




# User-Agent substrings of players whose MediaDrm/ExoPlayer stack already POSTs
# the raw Widevine challenge, so they want the PLAIN licence URL (no Kodi
# `||R{SSM}|R` wrapper). Kept here beside `playlist` so it is covered by the
# same tests. Kodi is deliberately absent: it is the default, and it also runs
# on Android, where its own UA must NOT be read as "Android flavor".
ANDROID_DRM_AGENTS = (
    "ott navigator",
    "ottnavigator",
    "prysm",
    "nuvio",
    "exoplayer",
)


def wants_android_flavor(user_agent: str) -> bool:
    """True when the client's UA is a known Android DRM player that wants the
    plain licence URL. Kodi (any platform) returns False and gets the default.
    """
    ua = user_agent.lower()
    if "kodi" in ua:
        return False
    return any(token in ua for token in ANDROID_DRM_AGENTS)


def pairing_playlist(base: str, view: dict, stream: bool = False) -> str:
    """The playlist an M3U player gets while there is no session.

    An M3U player can show a name, a logo and, when you press play, a stream.
    So the code goes in the name (first, because names get truncated), the QR in
    `tvg-logo`, and the entry points at the pairing *video* when ffmpeg is
    available - a full-screen card with the same QR, big enough to scan from a
    sofa. Without an encoder the entry falls back to the QR image itself:
    smaller, but still a code on the screen.

    Why the playlist mints the code instead of waiting for the page: whoever
    opens the playlist on a TV is the person who needs the code.
    """
    lines = ["#EXTM3U"]
    if view.get("code"):
        image = f"{base}/pair/qr.png"
        entry = f"{base}/pair/stream.m3u8" if stream else image
        lines.append(
            f'#EXTINF:-1 tvg-id="tvtolk-pair" tvg-name="NLZIET koppelen" '
            f'tvg-logo="{image}" group-title="NLZIET koppelen",'
            f'{view["code"]} · log in op id.nlziet.nl/device'
        )
        if stream:
            # These are plain H.264/TS, not DASH+Widevine: the KODIPROP lines
            # belong to the real channels, and a player must not try to ask for
            # a licence for a card it drew itself.
            lines.append("#KODIPROP:inputstream=inputstream.adaptive")
            lines.append("#KODIPROP:inputstream.adaptive.manifest_type=hls")
        lines.append(entry)
    else:
        # The daemon could not mint a code (identity server unreachable, or no
        # pairing support). Say so in the name instead of showing channel
        # entries that would all fail; the page has the details.
        lines.append(
            '#EXTINF:-1 tvg-id="tvtolk-pair" '
            'group-title="NLZIET koppelen",NLZIET niet gekoppeld · open de '
            'webpagina van TVtolk'
        )
        lines.append(f"{base}/")
    return "\n".join(lines) + "\n"


def playlist(
    base: str, channels: dict[str, Channel], android: bool = False,
    catchup_days: int = 1,
) -> str:
    """An M3U for Kodi's `inputstream.adaptive` — and for Android apps that
    read the same `#KODIPROP` lines.

    `license_key` has two shapes. Kodi wants the four-field form
    `url|headers|request data|response`; empty headers and `R{SSM}|R` mean POST
    the raw challenge as the body and take the raw response back — exactly what
    our licence route speaks. Native Android TV players (OTT Navigator, Prysm)
    read those same `#KODIPROP` lines but want a *plain* licence URL: their
    ExoPlayer/MediaDrm already sends the raw challenge by itself. `android=True`
    emits that simpler form, so `?android=1` on the playlist URL serves them.

    The `#EXTM3U` header carries `url-tvg` pointing at our own `/epg.xml`, so a
    player that honours it (Kodi's IPTV Simple Client, OTT Navigator) loads the
    guide with no extra configuration. The programme `tvg-id`s match the
    channel keys, which is what lets the guide bind to these rows.
    """
    lines = [f'#EXTM3U url-tvg="{base}/epg.xml"']
    for channel in channels.values():
        # Catch-up: the player fills `{utc}` with the programme's start (epoch
        # seconds) and plays it from the beginning; the licence stays on this
        # channel's /licence route, which follows the replay while it plays.
        catchup = (
            f'catchup="default" catchup-days="{catchup_days}" '
            f'catchup-source="{base}/catchup/{channel.id}/{{utc}}/{{utcend}}.mpd" '
        ) if catchup_days > 0 else ""

        lines.append(
            f'#EXTINF:-1 tvg-id="{channel.id}" tvg-name="{channel.name}" '
            f'tvg-logo="{channel.logo}" {catchup}group-title="NLZiet",{channel.name}'
        )
        lines.append("#KODIPROP:inputstream=inputstream.adaptive")
        lines.append("#KODIPROP:inputstream.adaptive.manifest_type=mpd")
        lines.append("#KODIPROP:inputstream.adaptive.license_type=com.widevine.alpha")
        licence = f"{base}/licence/{channel.id}"
        if not android:
            licence += "||R{SSM}|R"
        lines.append(f"#KODIPROP:inputstream.adaptive.license_key={licence}")
        lines.append(f"{base}/manifest/{channel.id}.mpd")
    return "\n".join(lines) + "\n"
