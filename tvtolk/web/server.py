"""A tiny threaded HTTP server, stdlib only.

Why not Flask/FastAPI: this process serves one household. Its hot path is
segment relaying, which is byte shovelling, not routing. A framework would add
a dependency and an install step on a box whose only job is to stay running -
so `http.server` with a tiny router is the right size.

The router is explicit rather than decorator-based: one place lists every
route, which is what you want when auditing what this thing exposes on your
LAN.

Why errors are mapped here and not in each handler: a route should read as
"what it does", and every route fails in the same handful of ways (unknown
channel, no session, upstream said no, path we refuse to relay). Mapping the
domain errors to statuses once means a new route gets correct failure
behaviour without remembering to copy it.
"""

from __future__ import annotations

import os
import re
import ssl
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

from .. import __version__
from ..ports import Catalogue
from ..services.playback import PlaybackService
from ..services.profile import ProfileSessions
from ..services.session import SessionService
from ..services.transport import TransportService
from . import routes
from .http import MAX_BODY, Handler, Request, Router, _error, _json  # noqa: F401 - re-exported
from .stream import PairingStream


def build_router(
    catalogue: Catalogue,
    playback: PlaybackService,
    session: SessionService,
    profiles: ProfileSessions,
    transport: TransportService,
    debug: bool,
    tls_port: int | None = None,
    pairing=None,
    stream: PairingStream | None = None,
    epg=None,
    vod=None,
    credentials=None,
    store=None,
    app_settings=None,
    sync=None,
    api=None,
) -> Router:
    router = Router()
    debug_on = debug if callable(debug) else (lambda: debug)

    def _catchup_days() -> int:
        return app_settings.catchup_days() if app_settings is not None else 1

    def _vod_on() -> bool:
        return app_settings.vod() if app_settings is not None else True

    def _xtream_ok(username, password) -> bool:
        return credentials is None or credentials.check(username, password)

    def _query_login(request):
        q = request.query
        return (q.get("username") or [""])[0], (q.get("password") or [""])[0]

    def _path_login(match):
        return (urllib.parse.unquote(match.group("user")),
                urllib.parse.unquote(match.group("pw")))

    def _refused():
        return _error(401, "wrong Xtream username or password")

    # Everything a route module may need, by name. Modules add the helpers
    # they share (the pairing card, catch-up, the playlist) as they register.
    ctx = SimpleNamespace(
        catalogue=catalogue,
        playback=playback,
        session=session,
        profiles=profiles,
        transport=transport,
        debug=debug,
        tls_port=tls_port,
        pairing=pairing,
        stream=stream,
        epg=epg,
        vod=vod,
        credentials=credentials,
        store=store,
        app_settings=app_settings,
        sync=sync,
        api=api,
        debug_on=debug_on,
        _catchup_days=_catchup_days,
        _vod_on=_vod_on,
        _xtream_ok=_xtream_ok,
        _query_login=_query_login,
        _path_login=_path_login,
        _refused=_refused,
    )
    routes.pages.register(router, ctx)
    routes.pairing.register(router, ctx)
    routes.live.register(router, ctx)
    routes.ondemand.register(router, ctx)
    routes.settings.register(router, ctx)
    return router


def server_context(cert: Path, key: Path) -> ssl.SSLContext:
    """A TLS context for the https listener.

    Why this is opt-in and separate from the http listener: Kodi's
    inputstream.adaptive verifies certificates against its own bundle, so a
    self-signed certificate would break a working Kodi setup, while a browser
    refuses to expose EME without https. One process, two listeners, each
    client picks the one it can handle.

    Verification stays on (no CERT_NONE anywhere): the daemon holds the user's
    session, so a client that cannot verify us should not be talking to us.
    """
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    # TLS 1.2 is the floor: Widevine licence POSTs carry a capability token.
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert, key)
    return ctx


def make_server(
    host: str,
    port: int,
    router: Router,
    tls: ssl.SSLContext | None = None,
    log=False,
    cors=None,
) -> ThreadingHTTPServer:
    # `log` and `cors` may be callables, read per request, so the settings
    # page can change them without a restart.
    log_on = log if callable(log) else (lambda: log)
    class _Server(ThreadingHTTPServer):
        def handle_error(self, request, client_address) -> None:
            # Players drop connections all the time: a seek abandons a segment,
            # a tab closes mid-download, a licence POST is retried. That is
            # normal traffic, not a fault to spill a traceback over on a daemon
            # that runs unattended for days.
            if isinstance(sys.exc_info()[1], (ConnectionError, ssl.SSLError)):
                return
            super().handle_error(request, client_address)

    # Browser apps (e.g. a web IPTV player) can only read the playlist, guide and
    # manifests cross-origin when we name their origin. Opt-in and exact-match:
    # TVTOLK_CORS_ORIGINS="https://a.example,https://b.example". Empty = no CORS.
    env_origins = {
        o.strip().rstrip("/")
        for o in os.environ.get("TVTOLK_CORS_ORIGINS", "").split(",")
        if o.strip()
    }
    cors_origins = cors if callable(cors) else (lambda: env_origins)

    class _Handler(BaseHTTPRequestHandler):
        server_version = f"tvtolk/{__version__}"
        protocol_version = "HTTP/1.1"  # keep-alive: players reuse connections
        # Read by every Request this handler builds: see Request.scheme.
        secure = tls is not None

        def do_GET(self):  # noqa: N802 - name fixed by BaseHTTPRequestHandler
            self._respond("GET")

        def do_HEAD(self):  # noqa: N802 - some players probe before they read
            self._respond("HEAD")

        def do_POST(self):  # noqa: N802
            self._respond("POST")

        def do_OPTIONS(self):  # noqa: N802 - CORS preflight from browser players
            self.send_response(204 if self._cors_origin() else 403)
            self._send_cors()
            self.send_header("Access-Control-Allow-Methods", "GET, HEAD, POST, OPTIONS")
            self.send_header(
                "Access-Control-Allow-Headers",
                self.headers.get("Access-Control-Request-Headers") or "Content-Type",
            )
            self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _cors_origin(self):
            origin = (self.headers.get("Origin") or "").rstrip("/")
            return origin if origin and origin in cors_origins() else None

        def _send_cors(self) -> None:
            origin = self._cors_origin()
            if origin:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Access-Control-Expose-Headers", "Content-Length, Content-Type")
                self.send_header("Vary", "Origin")

        def _request(self, method: str) -> Request:
            split = urllib.parse.urlsplit(self.path)
            length = int(self.headers.get("content-length") or 0)
            if length > MAX_BODY:
                # Read and discard nothing; answering and closing is enough.
                raise ValueError("request body too large")
            return Request(
                method=method,
                path=split.path,
                raw_path=self.path,
                query=urllib.parse.parse_qs(split.query, keep_blank_values=True),
                headers={k.lower(): v for k, v in self.headers.items()},
                body=self.rfile.read(length) if length else b"",
                secure=self.secure,
            )

        def _respond(self, method: str) -> None:
            try:
                reply = router.dispatch(self._request(method))
            except ValueError as err:
                # We refused to read the body, so the rest of it is still in
                # the socket; keep-alive would read it as the next request.
                self.close_connection = True
                reply = _error(413, str(err))
            if log_on():
                # Path without the hdntl token: it is a capability that is
                # worth keeping out of scrollback and out of any log that gets
                # pasted into an issue.
                path = self.path.split("?", 1)[0]
                # Xtream puts the login in the path: /live/<user>/<pw>/1.ts.
                path = re.sub(r"^/(live|movie|series)/[^/]+/[^/]+/", r"/\1/***/***/", path)
                print(
                    f"{method} {path} -> {reply.status} ({len(reply.body)} B)",
                    flush=True,
                )
            self.send_response(reply.status)
            for key, value in reply.headers.items():
                self.send_header(key, value)
            # Always our own length: after a manifest rewrite the upstream one
            # would be a lie, and with keep-alive a wrong length hangs the
            # player instead of failing it.
            self.send_header("Content-Length", str(len(reply.body)))
            self._send_cors()
            self.end_headers()
            if method != "HEAD":
                self.wfile.write(reply.body)

        def log_message(self, fmt, *args):  # quieter than the default
            return

    server = _Server((host, port), _Handler)
    if tls is not None:
        # Wrap the listening socket rather than each connection: accept() then
        # hands out SSL sockets, and a client whose handshake fails breaks
        # only its own handler thread, not the accept loop.
        server.socket = tls.wrap_socket(server.socket, server_side=True)
    return server
