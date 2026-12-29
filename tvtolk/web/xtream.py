"""An Xtream Codes `player_api.php`, for the on-demand catalogue only.

Why Xtream: it is how IPTV players browse films and series. An M3U can list
titles, but players treat M3U entries as channels; the "Films" and "Series"
screens with posters, seasons and episodes are fed by this API in OpenTV,
IPTVnator, TiviMate and the rest. For live TV the M3U stays the reliable
route: its `#KODIPROP` lines carry the Widevine licence, and Xtream has no
field for that.

The DRM problem, and the two ways round it:

* Xtream has no DRM field, but a film still needs a licence server.
* The manifest carries one (`dashif:Laurl`, added by the transport), which is
  enough for Shaka-based browser players.
* Live channels are listed too, with `/get.php` (the M3U, DRM lines
  included) and `/xmltv.php` (the guide) like any Xtream panel; see
  `handle` for what live playback through the Xtream path can and cannot do.
* OpenTV reads a licence from the stream address itself: everything after a
  `|` as `opentv-license-type` / `opentv-license-key`. It builds the address
  as `/movie/<user>/<pass>/<id>.<container_extension>`, so for OpenTV the
  extension is `mpd|opentv-license-type=...&opentv-license-key=...`. Other
  players get a plain `mpd`; a stray `|...` that reaches us is ignored.

The username and password are not checked. Like every other route here this
is a tailnet/LAN service with no accounts of its own; the credentials only
exist because the Xtream URL format has slots for them.
"""

from __future__ import annotations

import base64
import datetime
import re
import time
import urllib.parse

from ..services.vod import SeriesInfo, VodService, VodTitle

CATCHUP_DAYS = 1
OPENTV_LICENCE_TYPE = "opentv-license-type"
OPENTV_LICENCE_KEY = "opentv-license-key"
WIDEVINE = "com.widevine.alpha"


def wants_licence_in_extension(user_agent: str) -> bool:
    """OpenTV is the one client known to read a licence from the address."""
    return "opentv" in user_agent.lower()


def licence_url(base: str, num: int) -> str:
    return f"{base}/vod/licence/{num}"


def live_stream_id(base: str, num: int, channel_id: str, user_agent: str):
    """The live `stream_id`, which for OpenTV also carries the licence.

    OpenTV builds a live address as `/live/<user>/<pass>/<stream_id>.<fmt>`,
    with the format (m3u8/ts) from its own settings, and reads it as a string.
    So for OpenTV the id becomes `<num>.mpd|opentv-license-...&opentv-ext=`:
    the address then ends in `.mpd|...`, and the `.m3u8` OpenTV appends lands
    in the harmless `opentv-ext` field (which OpenTV sends as a header).
    """
    if not wants_licence_in_extension(user_agent):
        return num
    key = urllib.parse.quote(f"{base}/licence/{channel_id}", safe="")
    return f"{num}.mpd|{OPENTV_LICENCE_TYPE}={WIDEVINE}&{OPENTV_LICENCE_KEY}={key}&opentv-ext="


def extension(base: str, num: int, user_agent: str) -> str:
    if not wants_licence_in_extension(user_agent):
        return "mpd"
    key = urllib.parse.quote(licence_url(base, num), safe="")
    return f"mpd|{OPENTV_LICENCE_TYPE}={WIDEVINE}&{OPENTV_LICENCE_KEY}={key}"


def _epoch(iso: str) -> str:
    try:
        return str(int(datetime.datetime.fromisoformat(iso).timestamp()))
    except (TypeError, ValueError):
        return "0"


def _clock(seconds: int) -> str:
    return f"{seconds // 3600:02d}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"


def _year(iso: str) -> str:
    return iso[:10] if len(iso) >= 10 else ""


def _ts(iso: str) -> float:
    try:
        return datetime.datetime.fromisoformat(iso).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _b64(text: str) -> str:
    # Xtream panels send guide text base64-encoded; clients decode it.
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


def _listing(index: int, channel_id: str, entry, now: float, archive: bool = True) -> dict:
    start, stop = _ts(entry.start), _ts(entry.end)
    local = lambda t: datetime.datetime.fromtimestamp(t).strftime("%Y-%m-%d %H:%M:%S")  # noqa: E731
    description = entry.description
    if entry.subtitle and entry.subtitle != entry.title:
        description = f"{entry.subtitle}\n{description}" if description else entry.subtitle
    return {
        "id": str(index),
        "epg_id": channel_id,
        "title": _b64(entry.title),
        "lang": "nl",
        "start": local(start),
        "end": local(stop),
        "description": _b64(description),
        "channel_id": channel_id,
        "start_timestamp": str(int(start)),
        "stop_timestamp": str(int(stop)),
        "now_playing": 1 if start <= now < stop else 0,
        # Catch-up: an aired programme NLZiet allows replay for.
        "has_archive": 1 if archive and stop <= now and getattr(entry, "replay", False)
                       and getattr(entry, "content_id", "") else 0,
    }


def _categories(rows: list[tuple[int, str]]) -> list[dict]:
    return [
        {"category_id": str(num), "category_name": name, "parent_id": 0}
        for num, name in rows
    ]


def _vod_row(index: int, title: VodTitle, base: str, ua: str) -> dict:
    first = title.categories[0] if title.categories else 0
    return {
        "num": index,
        "name": title.title,
        "title": title.title,
        "stream_type": "movie",
        "stream_id": title.num,
        "stream_icon": title.poster,
        "rating": "",
        "rating_5based": 0,
        "added": _epoch(title.added),
        "plot": title.description,
        "category_id": str(first),
        "category_ids": list(title.categories),
        "container_extension": extension(base, title.num, ua),
        "custom_sid": "",
        "direct_source": "",
    }


def account(username: str, password: str, host: str, scheme: str) -> dict:
    hostname, _, port = host.partition(":")
    port = port or ("443" if scheme == "https" else "80")
    now = datetime.datetime.now().astimezone()
    return {
        "user_info": {
            "username": username,
            "password": password,
            "message": "tvtolk",
            "auth": 1,
            "status": "Active",
            "exp_date": None,
            "is_trial": "0",
            "active_cons": "0",
            "created_at": "0",
            "max_connections": "1",
            "allowed_output_formats": ["mpd"],
        },
        "server_info": {
            "url": hostname,
            "port": port if scheme == "http" else "80",
            "https_port": port if scheme == "https" else "443",
            "server_protocol": scheme,
            "rtmp_port": "",
            "timezone": "Europe/Amsterdam",
            "timestamp_now": int(now.timestamp()),
            "time_now": now.strftime("%Y-%m-%d %H:%M:%S"),
        },
    }


def _int(value: str | None) -> int | None:
    # Leading digits only: OpenTV's live ids look like `4683.mpd|...`.
    digits = re.match(r"\d+", value or "")
    return int(digits.group()) if digits else None


def handle(
    vod: VodService,
    query: dict[str, list[str]],
    base: str,
    host: str,
    scheme: str,
    user_agent: str,
    channels: list | None = None,
    epg=None,
    catchup_days: int = CATCHUP_DAYS,
    vod_enabled: bool = True,
):
    """Answer one `player_api.php` call. Returns JSON-ready data.

    `channels` (catalogue order) turns on the live part. Live playback goes
    through `/live/...`, which answers with the channel's DASH manifest - the
    licence URL inside it as `dashif:Laurl` - whatever extension the player
    asked for. Browser players built on Shaka follow it; players that trust
    the extension (`.ts`) will not, and keep using the M3U for live.
    """

    def arg(name: str) -> str | None:
        values = query.get(name)
        return values[0] if values else None

    action = arg("action")
    # No action is the classic login call; `get_account_info` and
    # `get_profile` are the names newer clients (IPTVnator) try first.
    if not action or action in ("get_account_info", "get_profile"):
        return account(arg("username") or "", arg("password") or "", host, scheme)

    if action == "get_live_categories":
        return [] if channels is None else [
            {"category_id": str(vod.live_category()), "category_name": "NLZiet", "parent_id": 0}
        ]
    if action == "get_live_streams":
        if channels is None:
            return []
        category = str(vod.live_category())
        return [
            {
                "num": ch.number or i,
                "name": ch.name,
                "stream_type": "live",
                "stream_id": live_stream_id(base, vod.live_num(ch.id), ch.id, user_agent),
                "stream_icon": ch.logo,
                # Matches the channel ids in /xmltv.php, so the guide lines up.
                "epg_channel_id": ch.id,
                "added": "0",
                "category_id": category,
                "category_ids": [int(category)],
                "custom_sid": "",
                "tv_archive": 1 if catchup_days > 0 else 0,
                "direct_source": "",
                # Days back: today and yesterday, the guide days kept in store.
                "tv_archive_duration": catchup_days,
            }
            for i, ch in enumerate(channels, start=1)
        ]
    if not vod_enabled and action in (
            "get_vod_categories", "get_series_categories", "get_vod_streams", "get_series"):
        return []  # films and series turned off on the settings page
    if action == "get_vod_categories":
        return _categories(vod.movie_categories())
    if action == "get_series_categories":
        return _categories(vod.series_categories())

    if action == "get_vod_streams":
        titles = sorted(vod.titles(_int(arg("category_id"))), key=lambda t: t.title.lower())
        return [_vod_row(i, t, base, user_agent) for i, t in enumerate(titles, start=1)]

    if action == "get_vod_info":
        num = _int(arg("vod_id"))
        title = vod.title(num) if num is not None else None
        if title is None:
            return {"info": {}, "movie_data": {}}
        return {
            "info": {
                "name": title.title,
                "o_name": title.title,
                "description": title.description,
                "plot": title.description,
                "movie_image": title.poster,
                "cover_big": title.poster,
                "backdrop_path": [title.backdrop] if title.backdrop else [],
                "duration_secs": title.duration,
                "duration": _clock(title.duration),
                "releasedate": _year(title.added),
                "genre": "",
                "cast": "",
                "director": "",
                "rating": "",
            },
            "movie_data": {
                "stream_id": title.num,
                "name": title.title,
                "added": _epoch(title.added),
                "category_id": str(title.categories[0] if title.categories else 0),
                "container_extension": extension(base, title.num, user_agent),
                "custom_sid": "",
                "direct_source": "",
            },
        }

    if action == "get_series":
        rows = sorted(vod.series_list(_int(arg("category_id"))), key=lambda s: s.title.lower())
        return [
            {
                "num": i,
                "name": s.title,
                "title": s.title,
                "series_id": s.num,
                "cover": s.poster,
                "plot": s.description,
                "cast": "",
                "director": "",
                "genre": "",
                "releaseDate": "",
                "last_modified": "0",
                "rating": "",
                "rating_5based": 0,
                "backdrop_path": [s.backdrop] if s.backdrop else [],
                "youtube_trailer": "",
                "episode_run_time": "",
                "category_id": str(s.categories[0] if s.categories else 0),
                "category_ids": list(s.categories),
            }
            for i, s in enumerate(rows, start=1)
        ]

    if action == "get_series_info":
        num = _int(arg("series_id"))
        info = vod.series_info(num) if num is not None else None
        if info is None:
            return {"seasons": [], "info": {}, "episodes": {}}
        return series_info(info, base, user_agent)

    if action in ("get_short_epg", "get_simple_data_table"):
        num = _int(arg("stream_id"))
        channel_id = vod.live_channel(num) if num is not None else None
        if epg is None or channel_id is None:
            return {"epg_listings": []}
        entries = epg.listings(channel_id)
        now = time.time()
        if action == "get_short_epg":
            # What is on now and next: drop what has ended, keep `limit`.
            entries = [e for e in entries if _ts(e.end) > now]
            entries = entries[: _int(arg("limit")) or 4]
        return {"epg_listings": [
            _listing(i, channel_id, e, now, catchup_days > 0) for i, e in enumerate(entries, start=1)
        ]}
    return []


def series_info(info: SeriesInfo, base: str, user_agent: str) -> dict:
    s = info.series
    episodes: dict[str, list[dict]] = {}
    for e in info.episodes:
        episodes.setdefault(str(e.season), []).append({
            "id": str(e.num),
            "episode_num": e.episode,
            "title": e.title,
            "container_extension": extension(base, e.num, user_agent),
            "info": {
                "plot": e.description,
                "movie_image": e.still,
                "duration_secs": e.duration,
                "duration": _clock(e.duration),
                "releasedate": _year(e.added),
            },
            "custom_sid": "",
            "added": _epoch(e.added),
            "season": e.season,
            "direct_source": "",
        })
    return {
        "seasons": [
            {
                "season_number": number,
                "name": name,
                "episode_count": count,
                "cover": s.poster,
                "cover_big": s.poster,
                "overview": "",
                "air_date": "",
            }
            for number, name, count in info.seasons
        ],
        "info": {
            "name": s.title,
            "cover": s.poster,
            "plot": s.description,
            "cast": "",
            "director": "",
            "genre": "",
            "releaseDate": "",
            "rating": "",
            "rating_5based": 0,
            "backdrop_path": [s.backdrop] if s.backdrop else [],
            "category_id": str(s.categories[0] if s.categories else 0),
        },
        "episodes": episodes,
    }
