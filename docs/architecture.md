# Architecture

TVtolk is a translation layer: NLZiet's own API goes in, and M3U, Xtream and
XMLTV come out. The code follows a ports-and-adapters (hexagonal) layout, so the
rules that matter (when to refresh a token, which programme a catch-up time
means, how a manifest is rewritten) are plain Python that is tested without a
network, and everything that talks to the outside world sits behind a small
interface.

```mermaid
flowchart LR
  subgraph outside[Outside world]
    N[NLZiet API and id server]
    C[CDN and licence proxy]
    P[IPTV apps and the browser]
  end
  subgraph tvtolk
    W[web: HTTP routes, M3U/Xtream/XMLTV formats, the page]
    S[services: session, playback, guide, catalogue, settings]
    D[domain: models and errors]
    O[ports: Protocols]
    A[adapters: HTTP clients, token file, SQLite]
    R[app.py: composition root]
  end
  P --> W --> S --> O
  A -. implements .-> O
  A --> N
  A --> C
  R --> W
  R --> A
  S --> D
  A --> D
```

## Layers

| Package | What it holds | May import |
| --- | --- | --- |
| `domain/` | Data (`Channel`, `Ticket`, `EpgEntry`, `Tokens`, `Reply`) and errors. No I/O. | nothing |
| `ports.py` | `Protocol`s for everything outside: `NlzietApi`, `Relay`, `Catalogue`, `TokenStore`, `Store`. | domain |
| `services/` | The rules: session renewal, profile tokens, stream tickets and their lifetimes, the guide store, the on-demand catalogue sync, catch-up lookup, settings, the Xtream login. | domain, ports |
| `adapters/` | Real implementations of the ports: `HttpNlzietApi`, `HttpRelay`, `DutCatalogue`, `FileTokenStore`, `SqliteStore`, the OIDC device login. | domain, ports |
| `web/` | HTTP: `http.py` (request, router, error mapping), `routes/` (one module per area), the output formats (`xtream.py`, playlists in `player.py`), the page in `static/`, the pairing card and video. | domain, ports, services |
| `app.py` | Builds real adapters, hands them to services and the router, runs the background sync. The only place that knows every concrete class. | everything |

`tests/test_architecture.py` enforces this table: an import that points the
wrong way fails the build.

## Request flow

A player asks for `/manifest/npo1.mpd`:

1. `web/http.Router` matches the route in `web/routes/live.py`.
2. `TransportService.manifest` gets a stream ticket from `PlaybackService`,
   which reuses a cached one or makes a handshake through the `NlzietApi` port.
3. The manifest is fetched through the `Relay` port, its `BaseURL` is pointed at
   TVtolk and the licence URL is added, and the router sends it back.
4. Domain errors become HTTP statuses in one place (`Router.dispatch`):
   no session is 503, an upstream refusal is 502 with its status, an unknown
   channel is 404.

Segments and the Widevine licence take the same path. Nothing is decrypted:
the player's own CDM talks to NLZiet's licence proxy through the relay.

## Growing it

* **A new output format** (a Stremio add-on, a Stalker portal): a module in
  `web/` for the format and one in `web/routes/` with `register(router, ctx)`.
  It reads the same services, so the catalogue, the guide and playback come for
  free.
* **A new source of data**: a port in `ports.py`, an adapter that implements
  it, and a service that uses the port. Tests use a plain fake of the port.
* **A new setting**: a field in `services/settings.py` (with validation), shown
  on the page in `static/app.js`.

## Data and NLZiet's load

Players never decide when NLZiet is asked. Guide rows, the on-demand catalogue
and opened series live in one SQLite file (`adapters/store.py`); a background
pass every hour refreshes only what is past its lifetime (guide twice a day,
catalogue daily). Playback is the only thing a player triggers: one handshake
per stream, reused for its lifetime.

## Testing

* `python -m unittest discover -s tvtolk/tests -t .` runs everything, no network.
* Services are tested with plain fake ports (no mock library).
* Adapters are tested against a real local HTTP server (`test_adapters_http.py`).
* `test_app.py` builds the real composition root on a temp directory.
* CI (`.github/workflows/ci.yml`) runs ruff, a JavaScript syntax check, the
  tests on Python 3.12 and 3.13, and fails under 85 % coverage.
