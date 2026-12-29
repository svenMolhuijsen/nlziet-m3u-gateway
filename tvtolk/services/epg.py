"""The programme guide, as XMLTV.

Why this is a service and not an adapter: the shape of the output (XMLTV) and
the decision to assemble it channel-by-channel across several days are domain
choices, while the one HTTP call it leans on (`NlzietApi.epg`) is already an
adapter. The split follows the rest of the daemon - the adapter knows one
endpoint, the service knows what a guide *is*.

Why it caches the whole document rather than per-channel rows: every player
asks for `/epg.xml` as one file, refreshes it a few times a day, and never
asks for one channel. The guide for a given day changes slowly (a schedule
edit, not a per-second manifest), so one cached document with a lifetime of
hours spares the account ~38 calls per day per refresh. The cache is keyed by
nothing but time: there is only ever one guide.

Why a channel that fails is skipped, not fatal: a 38-channel guide that goes
blank because one channel's listings 500'd is worse than a 37-channel guide.
The builder logs the gap (to stdout, like the rest) and carries on; a player
shows "no information" for that one channel, which is the honest result.

Nothing here is secret: the guide is titles and times, the same thing printed
in a TV magazine. The user token reaches it only to satisfy the API.
"""

from __future__ import annotations

import datetime
import html
import threading
import time
from dataclasses import asdict

from ..domain.models import EpgEntry
from ..ports import Catalogue, NlzietApi, Store
from .session import SessionService

# The guide changes on the scale of a schedule edit, not a stream poll. Two
# hours means a player that refreshes a few times a day almost always hits the
# cache, while a same-day programme change still appears within one TV-evening.
DOC_TTL = 2 * 3600

# How far ahead to build. One day: NLZiet's day call already runs on into the
# next morning (most channels to ~07:00), which covers tonight, and every
# extra day is another 38 calls per refresh for listings few people scroll
# to. After midnight the new day is simply the one fetched. With TODAY_TTL
# that is ~76 guide calls a day.
DEFAULT_DAYS = 1

# Rows are kept per (channel, day) in the store, so a restart costs nothing
# and players never decide when NLZiet is asked. A player's read uses the
# stored rows however old they are; only a day never fetched (the new third
# day after midnight) is fetched on read. `sync()`, run by the daemon's
# background job, refreshes rows past their lifetime: today's schedule can
# still move (a news special, an overrun), tomorrow's almost never does.
# With one day built (DEFAULT_DAYS) that is ~76 calls a day, whatever the
# players do; LATER_TTL only matters when more days are configured.
TODAY_TTL = 12 * 3600
LATER_TTL = 24 * 3600


def _xmltv_time(iso: str) -> str:
    """ISO-8601-with-offset -> XMLTV's `YYYYMMDDHHMMSS +0100`.

    The API already hands back an offset (`2026-11-16T00:51:58+01:00`), so this
    is a reformat, not a timezone computation. A value we cannot parse becomes
    an empty string, and the caller drops a programme with no start rather than
    emitting a malformed `start=` a player would choke on.
    """
    try:
        dt = datetime.datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.UTC)
    return dt.strftime("%Y%m%d%H%M%S %z")


class EpgService:
    def __init__(
        self,
        api: NlzietApi,
        catalogue: Catalogue,
        session: SessionService,
        days: int = DEFAULT_DAYS,
        clock=time.time,
        store: Store | None = None,
    ) -> None:
        self._store = store
        self._api = api
        self._catalogue = catalogue
        self._session = session
        self._days = days
        self._clock = clock
        self._lock = threading.Lock()
        self._cache: tuple[float, str] | None = None
        self._rows: dict[tuple[str, str], tuple[float, list[EpgEntry]]] = {}

    def xmltv(self, force: bool = False) -> str:
        """The full guide as an XMLTV document, cached for `DOC_TTL`.

        One lock around the build so that two players asking at once do not
        both fan out 38*N calls; the loser waits and gets the winner's result.
        """
        with self._lock:
            now = self._clock()
            if not force and self._cache and self._cache[0] + DOC_TTL > now:
                return self._cache[1]
            doc = self._build(refresh=force)
            self._cache = (now, doc)
            return doc

    def invalidate(self) -> None:
        """Rebuild the document from stored rows on the next read (after a
        settings change: other channels or days). Costs NLZiet nothing."""
        with self._lock:
            self._cache = None

    def sync(self) -> None:
        """Refresh guide rows past their lifetime and rebuild the document."""
        self.xmltv(force=True)

    def listings(self, channel_id: str) -> list[EpgEntry]:
        """One channel's stored programmes, in start order.

        For Xtream clients that ask per channel (`get_short_epg`). Reads the
        same rows the XMLTV document is built from; `xmltv()` makes sure they
        exist (from the store, or fetched once if never synced), so a player
        asking per channel costs NLZiet nothing extra.
        """
        self.xmltv()
        with self._lock:
            rows = [
                entry
                for (cid, _date), (_at, entries) in self._rows.items()
                if cid == channel_id
                for entry in entries
            ]
        seen: set[str] = set()
        out: list[EpgEntry] = []
        for entry in sorted(rows, key=lambda e: e.start):
            if entry.start not in seen:
                seen.add(entry.start)
                out.append(entry)
        return out

    def at(self, channel_id: str, when: float, days_back: int = 1) -> EpgEntry | None:
        """The programme on `channel_id` at epoch `when`, from stored rows only.

        For catch-up. Looks in today's and yesterday's rows (yesterday's stay in
        the store from when they were today), and never asks NLZiet: a player
        scrolling back must not cost a guide call.
        """
        day = datetime.datetime.fromtimestamp(when).date()
        with self._lock:
            for d in (day - datetime.timedelta(days=n) for n in range(days_back + 1)):
                row = self._row(channel_id, d.isoformat())
                for entry in (row[1] if row else []):
                    try:
                        start = datetime.datetime.fromisoformat(entry.start).timestamp()
                        end = datetime.datetime.fromisoformat(entry.end).timestamp()
                    except ValueError:
                        continue
                    if start <= when < end:
                        return entry
        return None

    def _row(self, cid: str, date: str) -> tuple[float, list[EpgEntry]] | None:
        cached = self._rows.get((cid, date))
        if cached is None and self._store is not None:
            saved = self._store.get(f"epg:{cid}:{date}")
            if saved is not None:
                cached = (saved[0], [EpgEntry(**e) for e in saved[1]])
                self._rows[(cid, date)] = cached
        return cached

    # -- internals ----------------------------------------------------------

    def _dates(self) -> list[str]:
        today = datetime.date.today()
        return [(today + datetime.timedelta(days=d)).isoformat()
                for d in range(self._days() if callable(self._days) else self._days)]

    def _build(self, refresh: bool = False) -> str:
        channels = self._catalogue.channels()
        access = self._session.token()
        dates = self._dates()

        parts: list[str] = []
        parts.append('<?xml version="1.0" encoding="UTF-8"?>')
        parts.append('<tv generator-info-name="tvtolk">')

        # Channel declarations first, as XMLTV wants: id must equal the M3U
        # tvg-id (the catalogue key) so a player matches programmes to rows.
        for cid, ch in channels.items():
            parts.append(f'  <channel id="{html.escape(cid)}">')
            parts.append(f'    <display-name>{html.escape(ch.name)}</display-name>')
            if ch.logo:
                parts.append(f'    <icon src="{html.escape(ch.logo)}" />')
            parts.append('  </channel>')

        # Then every programme. De-duplicate on (channel, start): consecutive
        # days overlap at midnight and the API returns the boundary programme
        # in both days' responses.
        seen: set[tuple[str, str]] = set()
        now = self._clock()
        # Days that scrolled out of the window are dropped, so the row cache
        # never grows past channels * days.
        self._rows = {k: v for k, v in self._rows.items() if k[1] in dates}
        if self._store is not None:
            self._store.delete_prefix_except(
                "epg:", {f"epg:{cid}:{d}" for cid in channels for d in dates})
        for cid in channels:
            for date in dates:
                ttl = TODAY_TTL if date == dates[0] else LATER_TTL
                cached = self._row(cid, date)
                if cached and (not refresh or cached[0] + ttl > now):
                    entries = cached[1]
                else:
                    try:
                        entries = self._api.epg(access, cid, date)
                    except Exception as err:  # noqa: BLE001 - one channel/day gap, not fatal
                        print(f"epg: {cid} {date} skipped: {err}", flush=True)
                        if not cached:
                            continue
                        entries = cached[1]  # a stale day beats an empty one
                    else:
                        self._rows[(cid, date)] = (now, entries)
                        if self._store is not None:
                            self._store.put(f"epg:{cid}:{date}",
                                            [asdict(e) for e in entries], synced_at=now)
                for e in entries:
                    key = (cid, e.start)
                    if key in seen:
                        continue
                    seen.add(key)
                    parts.append(self._programme(cid, e))

        parts.append('</tv>')
        return "\n".join(parts)

    @staticmethod
    def _programme(cid: str, e: EpgEntry) -> str:
        start = _xmltv_time(e.start)
        stop = _xmltv_time(e.end)
        if not start:
            return ""  # unusable without a start; a player skips a stop-less one too
        title = html.escape(e.title or "")
        line = [f'  <programme start="{start}"'
                + (f' stop="{stop}"' if stop else "")
                + f' channel="{html.escape(cid)}">']
        line.append(f'    <title>{title}</title>')
        if e.subtitle:
            line.append(f'    <sub-title>{html.escape(e.subtitle)}</sub-title>')
        if e.description:
            line.append(f'    <desc>{html.escape(e.description)}</desc>')
        if e.is_movie:
            line.append('    <category>Movie</category>')
        line.append('  </programme>')
        return "\n".join(line)
