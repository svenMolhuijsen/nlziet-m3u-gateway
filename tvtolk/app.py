"""Composition root: the only module that knows every layer at once.

Assembling here, rather than importing adapters inside services, is what makes
the dependency rule enforceable by reading one file. It is also the one place
that decides how this machine authenticates: a device-paired session that
renews itself. Everything below the `SessionProvider` port is unaware of that
choice.

`App` exists so callers (the server, the smoke test) get the assembled graph
as one object instead of a growing tuple, and so no module has to import
`app` just to know what a built service looks like.
"""

from __future__ import annotations

import os
import sys
import threading
import time

from .adapters.api import HttpNlzietApi
from .adapters.catalog import DutCatalogue
from .adapters.identity import OidcDeviceLogin, OidcProfileToken
from .adapters.relay import HttpRelay
from .adapters.store import SqliteStore
from .adapters.tokens import FileTokenStore
from .config import Settings
from .services.credentials import XtreamCredentials
from .services.epg import EpgService
from .services.pairing import EXPIRED, FAILED, PAIRED, PairingService
from .services.playback import PlaybackService
from .services.profile import ProfileSessions
from .services.session import SessionService
from .services.settings import AppSettings, ArrangedCatalogue, SyncState
from .services.transport import TransportService
from .services.vod import IdMap, VodService
from .web.server import Router, build_router, make_server, server_context
from .web.stream import PairingStream


class App:
    """The assembled daemon. A plain object, not a container."""

    def __init__(
        self,
        settings: Settings,
        session: SessionService,
        profiles: ProfileSessions,
        playback: PlaybackService,
        transport: TransportService,
        pairing: PairingService,
        stream: PairingStream,
        router: Router,
        epg: EpgService | None = None,
        vod: VodService | None = None,
        app_settings: AppSettings | None = None,
        sync_state: SyncState | None = None,
    ) -> None:
        self.settings = settings
        self.session = session
        self.profiles = profiles
        self.playback = playback
        self.transport = transport
        self.pairing = pairing
        self.stream = stream
        self.router = router
        self.epg = epg
        self.vod = vod
        self.app_settings = app_settings or AppSettings(None)
        self.sync_state = sync_state


def pair(settings: Settings) -> int:
    """`python -m tvtolk login`: pair this machine, once, the way a TV does.

    Interactive on purpose: the code has to reach a human, and a daemon that
    prints pairing codes into a log nobody reads is not more convenient than
    typing five characters once.

    The printing is all this function does; the pairing itself is the same
    service the browser panel drives, so there is one implementation of "show a
    code, wait for a human, store the session".
    """
    store = FileTokenStore(settings.token_file)
    pairing = PairingService(
        pairing=OidcDeviceLogin(settings.id_base),
        store=store,
        device_page=settings.device_page,
    )
    view = pairing.start()
    if view["state"] != "pending":
        print(f"pairing failed: {view['detail']}", file=sys.stderr)
        return 1

    minutes = max(1, view["expires_in"] // 60)
    print(f"Pairing code: {view['code']}")
    print(f"Open {view['url']}")
    print(
        "Log in there with your NLZiet account (the identity server, so a "
        "separate login from the app), confirm, and this command finishes.",
        flush=True,
    )
    print(f"The code is good for about {minutes} minute(s); waiting…", flush=True)

    try:
        while True:
            view = pairing.view()
            if view["state"] in (PAIRED, EXPIRED, FAILED):
                break
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nstopped before the code was entered", file=sys.stderr)
        return 1

    if view["state"] != PAIRED:
        print(f"pairing failed: {view['detail']}", file=sys.stderr)
        return 1

    print(f"paired: session stored in {settings.token_file}", flush=True)
    tokens = store.load()
    if tokens is None or not tokens.refresh:
        # Worth shouting about: without a refresh token this machine is back to
        # the eight-hour cliff, and the pairing did not buy what it promised.
        print(
            "warning: no refresh token came back, so this session still expires "
            "in a few hours",
            flush=True,
        )
    return 0


def build(settings: Settings) -> App:
    store = FileTokenStore(settings.token_file)
    session = SessionService(
        store=store,
        provider=OidcDeviceLogin(settings.id_base),
        skew=settings.refresh_skew,
    )
    api = HttpNlzietApi(settings.api_base, settings.app_base)
    profiles = ProfileSessions(
        api=api,
        tokens=OidcProfileToken(settings.id_base),
        profile_id=settings.profile_id,
        skew=settings.refresh_skew,
    )
    # Synced NLZiet data (guide rows, the on-demand catalogue, opened series)
    # lives in one SQLite file, so players and restarts read it instead of
    # asking NLZiet. Only the background sync (`sync_forever`) refreshes it.
    settings.state_dir.mkdir(parents=True, exist_ok=True)
    db = settings.state_dir / "tvtolk.db"
    legacy = settings.state_dir / "nlzietd.db"
    if legacy.exists() and not db.exists():
        # Renamed from nlzietd: keep the synced catalogue, login and settings.
        for suffix in ("", "-wal", "-shm"):
            old = legacy.with_name(legacy.name + suffix)
            if old.exists():
                old.rename(db.with_name(db.name + suffix))
    data = SqliteStore(db)
    app_settings = AppSettings(data)
    # Players see the channels as arranged on the settings page (hidden ones
    # left out, chosen order); the settings page itself sees all of them.
    catalogue = ArrangedCatalogue(
        DutCatalogue(settings.catalog_url, settings.catalog_cache), app_settings)
    playback = PlaybackService(
        api=api,
        catalogue=catalogue,
        session=session,
        profiles=profiles,
    )
    transport = TransportService(playback=playback, relay=HttpRelay())
    # The web layer pairs on demand, for the same reason a TV does: whoever is
    # looking at the screen may be the one holding the password. `on_paired`
    # is what makes the waiting request find the new session.
    pairing = PairingService(
        pairing=OidcDeviceLogin(settings.id_base),
        store=store,
        device_page=settings.device_page,
        on_paired=session.invalidate,
    )
    # Optional on purpose: without ffmpeg the pairing entry is still a channel
    # (the QR image), just not a video. Resolving the encoder here, once, keeps
    # the web layer from knowing about PATH or a config variable.
    stream = PairingStream(ffmpeg=settings.ffmpeg)
    epg = EpgService(api=api, catalogue=catalogue, session=session, store=data,
                     days=app_settings.guide_days)
    # Player-facing film/series numbers must survive restarts (favourites,
    # resume points), so the id map lives in the state directory.
    vod = VodService(api=api, session=session, store=data,
                     ids=IdMap(settings.state_dir / "vod_ids.json"))
    sync_state = SyncState()
    router = build_router(
        catalogue,
        playback,
        session,
        profiles,
        transport,
        app_settings.debug_routes,
        tls_port=settings.tls_port if settings.tls_cert else None,
        pairing=pairing,
        stream=stream,
        epg=epg,
        vod=vod,
        credentials=XtreamCredentials(data),
        store=data,
        app_settings=app_settings,
        sync=sync_state,
        api=api,
    )
    app = App(settings, session, profiles, playback, transport, pairing, stream, router,
              epg, vod, app_settings=app_settings, sync_state=sync_state)
    sync_state.runner = lambda: sync_once(app)
    return app


SYNC_EVERY = 60 * 60


def sync_once(app: App) -> None:
    """One pass of the background sync: refresh whatever is past its lifetime.

    Each part decides for itself whether it is due (catalogue daily, today's
    guide twice a day, later days daily), so an hourly pass that finds
    nothing due costs NLZiet nothing.
    """
    if not app.session.status().get("paired"):
        return
    if app.vod is not None:
        try:
            if app.vod.sync():
                count = len(app.vod.titles()) + len(app.vod.series_list())
                print(f"sync: vod catalogue {count} titles and series", flush=True)
        except Exception as err:  # noqa: BLE001 - next pass retries
            print(f"sync: vod catalogue failed: {err}", flush=True)
    if app.epg is not None:
        try:
            app.epg.sync()
        except Exception as err:  # noqa: BLE001
            print(f"sync: guide failed: {err}", flush=True)
    if app.sync_state is not None:
        app.sync_state.mark()


def sync_forever(app: App, every: int = SYNC_EVERY) -> None:
    while True:
        sync_once(app)
        time.sleep(every)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    # Everything this daemon writes is private state (tokens, the login hash,
    # the catalogue): owner-only, whatever the shell's umask was.
    os.umask(0o077)
    settings = Settings.from_env()
    if args and args[0] in {"login", "pair"}:
        return pair(settings)
    app = build(settings)
    server = make_server(settings.host, settings.port, app.router,
                         log=app.app_settings.log_requests,
                            cors=app.app_settings.cors_origins)

    # The https listener is optional, but without it nothing in a browser can
    # play: EME is a secure-context API, so Chrome/Edge hide it from a plain
    # http page on a LAN or tailnet address and Shaka fails with
    # MISSING_EME_SUPPORT (6020) before it even fetches a manifest.
    https = None
    if settings.tls_cert and settings.tls_key:
        tls = server_context(settings.tls_cert, settings.tls_key)
        https = make_server(settings.host, settings.tls_port, app.router, tls,
                            log=app.app_settings.log_requests,
                            cors=app.app_settings.cors_origins)

    state = app.session.status()
    print(
        f"tvtolk on http://{settings.host}:{settings.port}  "
        f"paired={'yes' if state.get('paired') else 'no'}  "
        f"state={settings.state_dir}",
        flush=True,
    )
    if https is not None:
        print(
            f"tvtolk on https://{settings.host}:{settings.tls_port}  "
            "(browsers must use this: EME needs a secure context)",
            flush=True,
        )
        # One process, two listeners: the https one gets its own thread so the
        # http one keeps the main-thread shutdown path and both die on ^C.
        threading.Thread(target=https.serve_forever, daemon=True).start()
    elif settings.debug_routes:
        print(
            "no TVTOLK_TLS_CERT/KEY: plain http only. Fine for Kodi and for "
            "http://localhost, but a browser on a LAN/tailnet address will "
            "refuse to play.",
            flush=True,
        )
    threading.Thread(target=sync_forever, args=(app,), daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("stopping")
    finally:
        server.server_close()
        if https is not None:
            https.shutdown()
            https.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
