"""Settings a person can change from the page, kept in the store.

Only settings that are safe to change while running live here. Network, https
and storage settings stay in the environment: they are needed before the page
exists, and a wrong value would lock you out of the page that could fix it.

An unset value falls back to the environment (for CORS, the request log and
the debug routes), so an existing setup keeps working until someone saves.
"""

from __future__ import annotations

import os
import threading
import time
from collections.abc import Callable

from ..domain.models import Channel

KEY = "settings:v1"

GUIDE_DAYS = (1, 3)      # today .. today + 2
CATCHUP_DAYS = (0, 7)    # 0 = catch-up off


class AppSettings:
    def __init__(self, store, env=os.environ) -> None:
        self._store = store
        self._env = env
        self._lock = threading.Lock()
        saved = store.get(KEY) if store is not None else None
        self._values: dict = dict(saved[1]) if saved else {}

    # -- reading ---------------------------------------------------------------

    def cors_origins(self) -> set[str]:
        value = self._values.get("cors_origins")
        if value is None:
            value = [o for o in self._env.get("TVTOLK_CORS_ORIGINS", "").split(",")]
        return {o.strip().rstrip("/") for o in value if o and o.strip()}

    def log_requests(self) -> bool:
        value = self._values.get("log_requests")
        return self._env.get("TVTOLK_LOG") == "1" if value is None else bool(value)

    def debug_routes(self) -> bool:
        value = self._values.get("debug_routes")
        return self._env.get("TVTOLK_DEBUG", "1") != "0" if value is None else bool(value)

    def guide_days(self) -> int:
        return int(self._values.get("guide_days", 1))

    def catchup_days(self) -> int:
        return int(self._values.get("catchup_days", 1))

    def vod(self) -> bool:
        return bool(self._values.get("vod", True))

    def hidden(self) -> set[str]:
        return set(self._values.get("hidden", []))

    def order(self) -> list[str]:
        return list(self._values.get("order", []))

    def view(self) -> dict:
        return {
            "cors_origins": sorted(self.cors_origins()),
            "log_requests": self.log_requests(),
            "debug_routes": self.debug_routes(),
            "guide_days": self.guide_days(),
            "catchup_days": self.catchup_days(),
            "vod": self.vod(),
            "hidden": sorted(self.hidden()),
            "order": self.order(),
        }

    # -- writing ---------------------------------------------------------------

    def update(self, changes: dict) -> dict:
        """Apply a partial update. Unknown keys and bad values raise ValueError."""
        clean: dict = {}
        for key, value in changes.items():
            if key == "cors_origins":
                if not isinstance(value, list) or not all(isinstance(o, str) for o in value):
                    raise ValueError("cors_origins must be a list of addresses")
                for origin in value:
                    if origin.strip() and not origin.strip().startswith(("http://", "https://")):
                        raise ValueError(f"not an address: {origin}")
                clean[key] = [o.strip().rstrip("/") for o in value if o.strip()]
            elif key in ("log_requests", "debug_routes", "vod"):
                if not isinstance(value, bool):
                    raise ValueError(f"{key} must be true or false")
                clean[key] = value
            elif key in ("guide_days", "catchup_days"):
                low, high = GUIDE_DAYS if key == "guide_days" else CATCHUP_DAYS
                if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
                    raise ValueError(f"{key} must be a whole number from {low} to {high}")
                clean[key] = value
            elif key in ("hidden", "order"):
                if not isinstance(value, list) or not all(isinstance(c, str) for c in value):
                    raise ValueError(f"{key} must be a list of channel ids")
                clean[key] = list(dict.fromkeys(value))
            else:
                raise ValueError(f"unknown setting: {key}")
        with self._lock:
            self._values.update(clean)
            if self._store is not None:
                self._store.put(KEY, self._values)
        return self.view()


class ArrangedCatalogue:
    """The channel list as the person arranged it: hidden ones left out, the
    rest in their chosen order (channels not in the order keep their number
    order, after the ordered ones). Players only ever see this view."""

    def __init__(self, catalogue, settings: AppSettings) -> None:
        self._catalogue = catalogue
        self._settings = settings

    def all_channels(self) -> dict[str, Channel]:
        rows = sorted(self._catalogue.channels().values(), key=lambda c: c.number)
        order = {cid: i for i, cid in enumerate(self._settings.order())}
        rows.sort(key=lambda c: order.get(c.id, len(order)))
        return {c.id: c for c in rows}

    def channels(self) -> dict[str, Channel]:
        hidden = self._settings.hidden()
        return {cid: c for cid, c in self.all_channels().items() if cid not in hidden}

    def __getattr__(self, name):
        return getattr(self._catalogue, name)


class SyncState:
    """When the background sync last ran, and a way to run it now."""

    MIN_GAP = 5 * 60

    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self.runner: Callable[[], None] | None = None
        self.last: float | None = None
        self.running = False

    def mark(self) -> None:
        self.last = self._clock()

    def view(self) -> dict:
        return {"last": self.last, "running": self.running}

    def run_now(self) -> bool:
        """Start a sync in the background; False when one ran a moment ago."""
        with self._lock:
            if self.running or self.runner is None:
                return False
            if self.last is not None and self._clock() - self.last < self.MIN_GAP:
                return False
            self.running = True

        def work():
            try:
                self.runner()
            finally:
                self.running = False

        threading.Thread(target=work, daemon=True).start()
        return True
