"""The settings page API, behind the Xtream login once one is set."""

from __future__ import annotations

import base64
import json
import urllib.parse

from ...domain.errors import (
    LoginError,
    NotAuthenticated,
)
from ..http import _error, _json


def register(router, ctx) -> None:
    api = ctx.api
    app_settings = ctx.app_settings
    catalogue = ctx.catalogue
    credentials = ctx.credentials
    epg = ctx.epg
    profiles = ctx.profiles
    session = ctx.session
    store = ctx.store
    sync = ctx.sync
    vod = ctx.vod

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
        try:
            films = len(vod.titles()) if vod is not None else 0
            series = len(vod.series_list()) if vod is not None else 0
        except (NotAuthenticated, LoginError):
            films = series = 0  # never synced and not linked: nothing to count yet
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
                "films": films,
                "series": series,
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
            epg.invalidate()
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
