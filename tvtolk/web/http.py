"""The HTTP primitives every route uses: the request, replies, the router.

The router maps domain errors to statuses once, so a new route gets the
right failure behaviour without repeating it.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from ..domain.errors import ApiError, BadRequest, LoginError, NotAuthenticated, UpstreamError
from ..domain.models import Reply

Handler = Callable[["Request", re.Match], Reply]

# A Widevine challenge is a few KB; a manifest is smaller. Refusing anything
# past this keeps a LAN neighbour from making the daemon allocate arbitrarily
# much memory with one POST.
MAX_BODY = 1 << 20


@dataclass(frozen=True)
class Request:
    """What a handler is allowed to see about one HTTP request.

    `raw_path` keeps the query string exactly as the player sent it. It is
    needed for segments: the `hdntl` token lives in the query, and
    re-serialising the parsed query would re-encode characters the CDN is
    strict about.
    """

    method: str
    path: str
    raw_path: str
    query: dict[str, list[str]]
    headers: dict[str, str]
    body: bytes
    # Whether this request arrived over TLS. It is a fact about the socket,
    # not something the client can claim, so it is set by the server.
    secure: bool = False

    @property
    def host(self) -> str:
        """The authority the player used, so we can send it back to itself."""
        return self.headers.get("host") or "localhost"

    @property
    def user_agent(self) -> str:
        """The client's User-Agent, lowercased. Used only to pick the licence
        flavor when the URL does not say; never trusted for anything else."""
        return self.headers.get("user-agent", "").lower()

    @property
    def scheme(self) -> str:
        # The scheme the player used, because every URL we hand back has to stay
        # on it: an https page that receives an http:// segment URL is blocked
        # as mixed content, and a browser only exposes EME on https. So believe
        # our own socket first, then the header a terminating proxy sets.
        if self.secure or self.headers.get("x-forwarded-proto") == "https":
            return "https"
        return "http"


def _json(payload, status: int = 200) -> Reply:
    body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
    return Reply(status, {"content-type": "application/json; charset=utf-8"}, body)


def _error(status: int, message: str, **extra) -> Reply:
    payload = {"error": message}
    payload.update(extra)
    return _json(payload, status)


class Router:
    def __init__(self) -> None:
        self._routes: list[tuple[str, re.Pattern, Handler]] = []

    def add(self, method: str, pattern: str, handler: Handler) -> None:
        self._routes.append((method, re.compile(f"^{pattern}$"), handler))

    def dispatch(self, request: Request) -> Reply:
        # Some players probe a stream with HEAD before they GET it. It is the
        # same resource, so route it as a GET; `_respond` sends the headers and
        # the length, but no body. A HEAD on a POST-only route stays a 404.
        method = "GET" if request.method == "HEAD" else request.method
        for route_method, pattern, handler in self._routes:
            match = pattern.match(request.path)
            if not match or route_method != method:
                continue
            try:
                return handler(request, match)
            except KeyError as err:
                return _error(404, "unknown channel", channel=str(err).strip("'"))
            except BadRequest as err:
                return _error(400, str(err))
            except (NotAuthenticated, LoginError) as err:
                return _error(503, "not authenticated", detail=str(err))
            except ApiError as err:
                # The upstream said no; the number tells the player (and me)
                # whether it was auth, entitlement or a broken endpoint.
                return _error(
                    502, "upstream refused", upstream_status=err.status,
                    detail=str(err),
                )
            except UpstreamError as err:
                return _error(502, "upstream unreachable", detail=str(err))
        return _error(404, "not found", path=request.path)


