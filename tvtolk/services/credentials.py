"""The Xtream login: one username and password, set by the owner.

Unset (the default) means open: any username and password are accepted,
which is how the gateway behaved before this existed, so apps already set up
keep working. Once set, every Xtream entry point checks it.

Why a hash and not the password: the store is a file on disk, and an Xtream
password often ends up reused. PBKDF2-SHA256 with a per-password salt is in
the standard library and slow enough to make a leaked database useless.

Why a small cache of good logins: an IPTV app sends the credentials with
every catalogue call and every stream start. Running PBKDF2 (tens of
milliseconds) on each would be noticeable; remembering a pair that already
matched the current hash is not, and the cache is dropped on every change.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import threading

from ..ports import Store

KEY = "xtream:credentials"
ITERATIONS = 200_000


class CredentialError(ValueError):
    """A change was refused (wrong current password, bad new values)."""


def _hash(password: str, salt: bytes, iterations: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations).hex()


class XtreamCredentials:
    def __init__(self, store: Store | None) -> None:
        self._store = store
        self._lock = threading.Lock()
        self._good: set[tuple[str, str]] = set()

    def _load(self) -> dict | None:
        if self._store is None:
            return None
        saved = self._store.get(KEY)
        return saved[1] if saved else None

    # -- reading ------------------------------------------------------------

    def view(self) -> dict:
        """What the settings form may show: never the password or its hash."""
        saved = self._load()
        return {"protected": bool(saved), "username": saved["username"] if saved else ""}

    def check(self, username: str | None, password: str | None) -> bool:
        saved = self._load()
        if not saved:
            return True  # open, as before
        pair = (username or "", password or "")
        with self._lock:
            if pair in self._good:
                return True
        if not hmac.compare_digest(pair[0], saved["username"]):
            return False
        expected = saved["hash"]
        actual = _hash(pair[1], bytes.fromhex(saved["salt"]), int(saved.get("iterations", ITERATIONS)))
        if not hmac.compare_digest(actual, expected):
            return False
        with self._lock:
            self._good.add(pair)
        return True

    # -- changing -----------------------------------------------------------

    def set(self, username: str, password: str, current: str | None) -> dict:
        """Set or replace the login. Replacing needs the current password."""
        username = (username or "").strip()
        if not username or len(username) > 64 or "/" in username:
            raise CredentialError("kies een gebruikersnaam (max. 64 tekens, geen /)")
        if len(password or "") < 6 or "/" in password:
            raise CredentialError("kies een wachtwoord van minstens 6 tekens, zonder /")
        self._require_current(current)
        salt = secrets.token_bytes(16)
        iterations = ITERATIONS  # read now, and stored with the hash it made
        self._save({
            "username": username,
            "salt": salt.hex(),
            "iterations": iterations,
            "hash": _hash(password, salt, iterations),
        })
        return self.view()

    def clear(self, current: str | None) -> dict:
        """Back to open. Needs the current password."""
        self._require_current(current)
        self._save(None)
        return self.view()

    def _require_current(self, current: str | None) -> None:
        saved = self._load()
        if saved and not self.check(saved["username"], current):
            raise CredentialError("het huidige wachtwoord klopt niet")

    def _save(self, value: dict | None) -> None:
        if self._store is None:
            raise CredentialError("geen opslag beschikbaar")
        if value is None:
            self._store.delete_prefix_except(KEY, set())
        else:
            self._store.put(KEY, value)
        with self._lock:
            self._good.clear()
