"""The on-demand catalogue: films, series and programmes, shaped for players.

NLZiet has no "list everything" call. Its catalogue is a set of genre
shelves (`/v9/recommend/filtered?category=...&genre=...`), and an item sits
on every shelf whose genre it has. So the catalogue is assembled shelf by
shelf, de-duplicated by content id, and each item remembers every shelf it
was found on - those become the player's categories.

Three kinds of item come back, and they sort themselves by `content.type`:

* `Movie` - one playable title. A programme shelf can hold these too.
* `Series` - a container. Its episodes are fetched only when someone opens it
  (`series_info`), because walking ~3,600 series up front would be thousands
  of calls to show a grid.
* anything else with an id (`Episode`, `Program`) - playable on its own, so it
  is listed with the films.

Player-facing ids are small integers, not NLZiet's 22-character ids: Xtream
clients store `stream_id` and `series_id` as numbers (IPTVnator's types say
so), and a number that changed between two catalogue refreshes would break
every favourite and resume point. So the mapping is persisted and only ever
grows.

Nothing here plays anything. Playback is `vod:<content id>` through the same
transport as live TV.
"""

from __future__ import annotations

import json
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..ports import VodApi
from .session import SessionService

# How hard this service leans on NLZiet. A full catalogue is ~30 shelf calls,
# so it is built at most once per CATALOGUE_TTL - fewer requests than one
# person scrolling the NLZiet app's film page. A failed build is not retried
# by every player request that follows (that would turn one NLZiet hiccup into
# a request storm): it waits RETRY_AFTER, and the previous catalogue, if any,
# keeps being served meanwhile. Opening a series costs two calls; the answer
# is kept SERIES_TTL so a player that asks again (they do, per screen) does
# not cost NLZiet anything.
CATALOGUE_TTL = 6 * 60 * 60
RETRY_AFTER = 10 * 60
SERIES_TTL = 60 * 60

# (category, genre, label). The genre keys are NLZiet's; the labels are what
# a player shows. NLZiet answers 400 for a shelf without a genre, so this list
# *is* the catalogue's table of contents.
SHELVES: tuple[tuple[str, str, str], ...] = (
    ("Movies", "Action", "Films · Actie"),
    ("Movies", "Animation", "Films · Animatie"),
    ("Movies", "Comedy", "Films · Komedie"),
    ("Movies", "Documentary", "Films · Documentaire"),
    ("Movies", "Drama", "Films · Drama"),
    ("Movies", "Romance", "Films · Romantiek"),
    ("Movies", "SciFi", "Films · Sciencefiction"),
    ("Movies", "Thriller", "Films · Thriller"),
    ("Movies", "Youth", "Films · Jeugd"),
    ("Series", "Comedy", "Series · Komedie"),
    ("Series", "Crime", "Series · Misdaad"),
    ("Series", "Drama", "Series · Drama"),
    ("Programs", "Amusement", "Programma's · Amusement"),
    ("Programs", "Quiz", "Programma's · Quiz"),
    ("Programs", "Reality", "Programma's · Reality"),
    ("Programs", "Lifestyle", "Programma's · Lifestyle"),
    ("Programs", "News", "Programma's · Nieuws"),
    ("Programs", "Talkshow", "Programma's · Talkshow"),
    ("Programs", "HumanInterest", "Programma's · Human interest"),
    ("Programs", "ArtCulture", "Programma's · Kunst & cultuur"),
    ("Programs", "Sports", "Programma's · Sport"),
    ("Programs", "ConsumerInformation", "Programma's · Consumentenzaken"),
    ("Programs", "Travel", "Programma's · Reizen"),
    ("Programs", "Culinary", "Programma's · Koken"),
    ("Programs", "Nature", "Programma's · Natuur"),
    ("Programs", "Music", "Programma's · Muziek"),
    ("Programs", "Comedy", "Programma's · Comedy"),
    ("Programs", "Health", "Programma's · Gezondheid"),
    ("Programs", "Business", "Programma's · Zakelijk"),
    ("Programs", "Documentary", "Programma's · Documentaires"),
)

_SEASON_NO = re.compile(r"(\d+)")
# "S20:A11 Russische roulette" - NLZiet's own episode label.
_EPISODE_LABEL = re.compile(r"^S(?P<s>\d+):A(?P<e>\d+)\s*(?P<title>.*)$")


@dataclass(frozen=True)
class VodTitle:
    """One playable on-demand title (a film, programme or single episode)."""

    num: int
    content_id: str
    title: str
    description: str
    poster: str
    backdrop: str
    duration: int
    added: str
    categories: tuple[int, ...]
    provider: str = ""


@dataclass(frozen=True)
class VodSeries:
    num: int
    series_id: str
    title: str
    description: str
    poster: str
    backdrop: str
    categories: tuple[int, ...]
    provider: str = ""


@dataclass(frozen=True)
class VodEpisode:
    num: int
    content_id: str
    season: int
    episode: int
    title: str
    description: str
    still: str
    duration: int
    added: str


@dataclass(frozen=True)
class SeriesInfo:
    series: VodSeries
    seasons: tuple[tuple[int, str, int], ...]  # (number, name, episode count)
    episodes: tuple[VodEpisode, ...]


@dataclass
class _Catalogue:
    built_at: float = 0.0
    titles: dict[int, VodTitle] = field(default_factory=dict)
    series: dict[int, VodSeries] = field(default_factory=dict)
    movie_categories: list[tuple[int, str]] = field(default_factory=list)
    series_categories: list[tuple[int, str]] = field(default_factory=list)


class IdMap:
    """NLZiet id <-> stable small integer, persisted so it survives restarts."""

    def __init__(self, path: Path | None) -> None:
        self._path = path
        self._lock = threading.Lock()
        self._by_key: dict[str, int] = {}
        if path and path.exists():
            try:
                self._by_key = {str(k): int(v) for k, v in json.loads(path.read_text()).items()}
            except (OSError, ValueError):
                self._by_key = {}
        self._by_num = {v: k for k, v in self._by_key.items()}
        self._dirty = False

    def num(self, key: str) -> int:
        with self._lock:
            found = self._by_key.get(key)
            if found is not None:
                return found
            value = max(self._by_num, default=0) + 1
            self._by_key[key] = value
            self._by_num[value] = key
            self._dirty = True
            return value

    def key(self, num: int) -> str | None:
        with self._lock:
            return self._by_num.get(num)

    def flush(self) -> None:
        with self._lock:
            if not self._dirty or not self._path:
                return
            tmp = self._path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._by_key))
            tmp.replace(self._path)
            self._dirty = False


def _image(content: dict) -> tuple[str, str]:
    image = content.get("image") if isinstance(content.get("image"), dict) else {}
    portrait = str(image.get("portraitUrl") or "")
    landscape = str(image.get("landscapeUrl") or "")
    return portrait or landscape, landscape or portrait


def _duration(content: dict) -> int:
    try:
        return int(content.get("durationInSeconds") or 0)
    except (TypeError, ValueError):
        return 0


class VodService:
    def __init__(
        self,
        api: VodApi,
        session: SessionService,
        ids: IdMap,
        clock=time.time,
        ttl: int = CATALOGUE_TTL,
    ) -> None:
        self._api = api
        self._session = session
        self._ids = ids
        self._clock = clock
        self._ttl = ttl
        self._lock = threading.Lock()
        self._cat = _Catalogue()
        self._failed_at = 0.0
        self._series_cache: dict[int, tuple[float, SeriesInfo]] = {}

    # -- catalogue ----------------------------------------------------------

    def _catalogue(self) -> _Catalogue:
        with self._lock:
            now = self._clock()
            if self._cat.built_at and self._cat.built_at + self._ttl > now:
                return self._cat
            if self._failed_at and self._failed_at + RETRY_AFTER > now:
                if self._cat.built_at:
                    return self._cat  # stale beats a storm
                raise RuntimeError("vod catalogue unavailable, retrying later")
            try:
                built = self._build()
            except Exception:
                self._failed_at = now
                if self._cat.built_at:
                    return self._cat
                raise
            self._failed_at = 0.0
            self._cat = built
            self._ids.flush()
            return self._cat

    def _build(self) -> _Catalogue:
        access = self._session.token()
        cat = _Catalogue(built_at=self._clock())
        title_cats: dict[str, set[int]] = {}
        series_cats: dict[str, set[int]] = {}
        title_rows: dict[str, dict] = {}
        series_rows: dict[str, dict] = {}
        movie_labels: dict[int, str] = {}
        series_labels: dict[int, str] = {}

        for category, genre, label in SHELVES:
            cat_id = self._ids.num(f"cat:{category}:{genre}")
            rows = self._api.catalogue_page(access, category, genre)
            for row in rows:
                content = row.get("content") if isinstance(row.get("content"), dict) else {}
                cid = str(content.get("id") or "")
                if not cid:
                    continue
                if content.get("type") == "Series":
                    series_rows.setdefault(cid, content)
                    series_cats.setdefault(cid, set()).add(cat_id)
                    series_labels[cat_id] = label
                else:
                    title_rows.setdefault(cid, content)
                    title_cats.setdefault(cid, set()).add(cat_id)
                    movie_labels[cat_id] = label

        for cid, content in title_rows.items():
            num = self._ids.num(f"title:{cid}")
            poster, backdrop = _image(content)
            cat.titles[num] = VodTitle(
                num=num,
                content_id=cid,
                title=str(content.get("title") or ""),
                description=str(content.get("description") or ""),
                poster=poster,
                backdrop=backdrop,
                duration=_duration(content),
                added=str(content.get("availableFrom") or content.get("broadcastAt") or ""),
                categories=tuple(sorted(title_cats[cid])),
                provider=str(content.get("contentProvider") or ""),
            )
        for sid, content in series_rows.items():
            num = self._ids.num(f"series:{sid}")
            poster, backdrop = _image(content)
            cat.series[num] = VodSeries(
                num=num,
                series_id=sid,
                title=str(content.get("title") or ""),
                description=str(content.get("description") or ""),
                poster=poster,
                backdrop=backdrop,
                categories=tuple(sorted(series_cats[sid])),
                provider=str(content.get("contentProvider") or ""),
            )

        # Shelf order, not id order: the table above is the order a person
        # would browse in (films first, then series, then programmes).
        for category, genre, _label in SHELVES:
            cat_id = self._ids.num(f"cat:{category}:{genre}")
            if cat_id in movie_labels:
                cat.movie_categories.append((cat_id, movie_labels[cat_id]))
            if cat_id in series_labels:
                cat.series_categories.append((cat_id, series_labels[cat_id]))
        return cat

    def movie_categories(self) -> list[tuple[int, str]]:
        return list(self._catalogue().movie_categories)

    def series_categories(self) -> list[tuple[int, str]]:
        return list(self._catalogue().series_categories)

    def titles(self, category: int | None = None) -> list[VodTitle]:
        items = self._catalogue().titles.values()
        if category is None:
            return list(items)
        return [t for t in items if category in t.categories]

    def title(self, num: int) -> VodTitle | None:
        return self._catalogue().titles.get(num)

    def series_list(self, category: int | None = None) -> list[VodSeries]:
        items = self._catalogue().series.values()
        if category is None:
            return list(items)
        return [s for s in items if category in s.categories]

    # -- one series ---------------------------------------------------------

    def series_info(self, num: int) -> SeriesInfo | None:
        series = self._catalogue().series.get(num)
        if series is None:
            return None
        cached = self._series_cache.get(num)
        if cached and cached[0] + SERIES_TTL > self._clock():
            return cached[1]
        info = self._fetch_series(series)
        self._series_cache[num] = (self._clock(), info)
        return info

    def _fetch_series(self, series: VodSeries) -> SeriesInfo:
        access = self._session.token()
        detail = self._api.series_detail(access, series.series_id)
        rows = self._api.series_episodes(access, series.series_id)

        # Season numbers from their titles ("Seizoen 20"); a season without a
        # number gets its position instead, counted from the oldest.
        raw_seasons = [s for s in detail.get("seasons") or [] if isinstance(s, dict)]
        season_no: dict[str, int] = {}
        for index, season in enumerate(reversed(raw_seasons), start=1):
            match = _SEASON_NO.search(str(season.get("title") or ""))
            season_no[str(season.get("id") or "")] = int(match.group(1)) if match else index

        episodes: list[VodEpisode] = []
        per_season: dict[int, int] = {}
        for row in rows:
            content = row.get("content") if isinstance(row.get("content"), dict) else {}
            cid = str(content.get("id") or "")
            if not cid:
                continue
            label = _EPISODE_LABEL.match(str(content.get("subtitle") or ""))
            season = season_no.get(str(content.get("seasonId") or ""))
            if season is None:
                season = int(label.group("s")) if label else 1
            if label:
                number = int(label.group("e"))
                name = label.group("title") or str(content.get("title") or "")
            else:
                per_season[season] = per_season.get(season, 0) + 1
                number = per_season[season]
                name = str(content.get("subtitle") or content.get("title") or "")
            _poster, still = _image(content)
            episodes.append(VodEpisode(
                num=self._ids.num(f"title:{cid}"),
                content_id=cid,
                season=season,
                episode=number,
                title=name,
                description=str(content.get("description") or ""),
                still=still,
                duration=_duration(content),
                added=str(content.get("availableFrom") or content.get("broadcastAt") or ""),
            ))
        self._ids.flush()

        episodes.sort(key=lambda e: (e.season, e.episode))
        counts: dict[int, int] = {}
        for episode in episodes:
            counts[episode.season] = counts.get(episode.season, 0) + 1
        names = {
            season_no[str(s.get("id") or "")]: str(s.get("title") or "")
            for s in raw_seasons if str(s.get("id") or "") in season_no
        }
        seasons = tuple(
            (number, names.get(number) or f"Seizoen {number}", count)
            for number, count in sorted(counts.items())
        )
        return SeriesInfo(series=series, seasons=seasons, episodes=tuple(episodes))

    # -- playback -----------------------------------------------------------

    def content_id(self, num: int) -> str | None:
        """The NLZiet content id behind a player-facing number, if it is one."""
        key = self._ids.key(num)
        if key and key.startswith("title:"):
            return key[len("title:"):]
        return None
