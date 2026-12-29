![TVtolk: NLZiet live TV in your IPTV devices](docs/banner.jpg)

# TVtolk

[![CI](https://github.com/svenMolhuijsen/tvtolk/actions/workflows/ci.yml/badge.svg)](https://github.com/svenMolhuijsen/tvtolk/actions/workflows/ci.yml)

**A gateway to use your personal NLZiet subscription in your IPTV apps.**

*Tolk* is Dutch for interpreter. TVtolk is a translation layer between what
NLZiet offers and the formats IPTV players understand. NLZiet's own API goes in, and Xtream, M3U and XMLTV come out.

Watch your own NLZiet subscription in **Kodi**, **OTT Navigator**, **Prysm**,
**OpenTV**, **IPTVnator** or Chrome/Edge: live TV, the guide, films and series,
via Xtream or M3U + XMLTV. TiviMate, IPTV Smarters and VLC have no Widevine
support, so they can list channels but not play them (see the app table below).

![How it works: NLZiet, TVtolk and your TV](docs/screenshots/schematic.png)

In OpenTV on Android TV: live TV with the guide, programme details, films and
series.

![TVtolk in OpenTV: guide, programme details, films and series](docs/screenshots/opentv.jpg)

`tvtolk` is a small NLZiet gateway for the machines on your own network. It
logs in with your own account, finds what is on a channel right now, and serves
the pieces a player needs to play it:

```
/                        a Shaka Player page (browser, Widevine via EME - needs https)
                         and, when there is no session, a pairing screen
/api/status              session/profile/catalogue state, and the https port
/api/pair                pairing state; POST mints a code
/pair/qr.png             the live code as a QR image (page, and M3U channel logo)
/pair/stream.m3u8        the pairing card as an HLS video channel
/pair/stream/<code>/…   its MPEG-TS segments
/playlist.m3u            an M3U for Kodi's inputstream.adaptive
/manifest/<ch>.mpd       the live DASH manifest, rewritten to point at us
/seg/<ch>/...            media segments, relayed byte for byte
/licence/<ch>            the Widevine licence exchange, relayed byte for byte
```

**Nothing here decrypts anything.** There is no key handling in this tree. The
player owns the CDM; TVtolk hands it a manifest, a licence URL and a stream of
bytes. A change that needs keys is a change in the wrong direction.

Not affiliated with NLZiet. It plays the subscription you already pay for, on
the machines in your own home; it is not a way to share streams with anyone
else.

### Why this should be fine for NLZiet

- **You pay for it.** It logs in with your own account and plays only what that
  subscription already includes. Without an active subscription it plays nothing.
- **The DRM stays intact.** Every stream stays Widevine-protected and every
  licence comes from NLZiet's own licence server, so NLZiet still decides who
  may watch, on how many screens at once, and in which quality.
- **It stays at home.** It is meant for your own network or tailnet. It has
  no public sharing, no extra accounts and no way to hand streams to other
  households.
- **It asks NLZiet for less, not more.** Channels, the guide and the catalogue are
  synced into a local database about once an hour (around 110 API calls a day).
  Your players read from that copy, so browsing in five apps does not mean five
  times the load.
- **It only translates.** It makes the same calls the NLZiet web app makes and
  rewrites the answers into the formats IPTV players read. It adds no content
  and removes no protection.

This is our reading, not legal advice, and NLZiet has not endorsed it. If NLZiet
asks to change or stop something, this project will follow that.

**Use at your own risk.** NLZiet can limit or block any account at its own
discretion. If that happens to yours, the author is not responsible. The software
comes as-is, without any warranty, under the [MIT licence](LICENSE).

**Start here:** [QUICKSTART.md](QUICKSTART.md) — four independent ways to run
it: Docker or Python, each with or without Tailscale. Pick the one that fits
your machine; the rest of this file is reference.

## Quick start (Docker)

```
docker compose up --build -d
```

Open `http://localhost:8099/playlist.m3u` in Kodi or another M3U player, or
`http://localhost:8099/` in a browser on the same machine. A fresh daemon has
no session, so that playlist is a single channel with a QR code to pair with —
scan it, log in, and the channel list appears. See
[QUICKSTART.md](QUICKSTART.md) for the Tailscale variant and the Python paths.

## Run (Python)

Pair this machine once, so the daemon has a session that renews itself:

```
python -m tvtolk login
```

Then start it. The https listener is optional: add
`TVTOLK_TLS_CERT`/`TVTOLK_TLS_KEY` only when browsers on *other* machines
need it — see [QUICKSTART.md](QUICKSTART.md) for the three ways to get https:

```
python -m tvtolk
```

You can also skip the command: start it unpaired and open the page, or point a
player at the playlist. Both ask the identity server for a code and show it,
which is the same pairing without a terminal. Pairing is the only way in; there
is no password to put in an environment variable or a config file.

For the playlist to be a **video** channel rather than just a QR thumbnail,
install ffmpeg (`winget install Gyan.FFmpeg` on Windows) so it is on `PATH`, or
point `TVTOLK_FFMPEG` at the executable. It is optional: without it the
pairing entry still shows the code and its QR as an image. See
[the pairing channel](#the-pairing-channel).

Then open `https://<this-machine>:8443/` from a machine on the same LAN or
tailnet — see [browser playback](#browser-playback-needs-https) for why the
https URL and not the http one. Kodi uses the plain http port, below.

`TVTOLK_PORT` changes the http port, `TVTOLK_TLS_PORT` the https one,
`TVTOLK_STATE` the state directory.

| variable | default | meaning |
| --- | --- | --- |
| `NLZIET_PROFILE` | first profile | profile id the streams are attributed to |
| `TVTOLK_HOST` | `0.0.0.0` | bind address (LAN/tailnet on purpose, do not expose publicly) |
| `TVTOLK_PORT` | `8099` | listen port (http, for Kodi and for localhost in a browser) |
| `TVTOLK_TLS_CERT` | – | certificate chain, PEM; enables the https listener |
| `TVTOLK_TLS_KEY` | – | private key, PEM |
| `TVTOLK_TLS_PORT` | `8443` | listen port for https |
| `TVTOLK_STATE` | `tvtolk/state` | token file and catalogue cache |
| `TVTOLK_FFMPEG` | `ffmpeg` on `PATH` | encoder for the pairing video channel; absent means QR-image fallback |
| `TVTOLK_DEBUG` | `1` | enables `/api/ticket/<ch>` |
| `TVTOLK_LOG` | `0` | one line per request (paths without the `hdntl` token) |

The token file holds a bearer token for your account. It is written `0600`
where the OS supports it. Do not share the state directory.

## Browser playback needs https

This is the one deployment detail that bites everyone, so it is worth its own
section. A browser only exposes EME — the API behind Widevine — in a *secure
context*: `https://`, or `http://localhost`. On a plain http page served from a
LAN or tailnet address, Chrome and Edge leave
`navigator.requestMediaKeySystemAccess` undefined, and Shaka Player fails
immediately with:

```
afspelen mislukt: Shaka Error 6020
```

6020 is `MISSING_EME_SUPPORT`. Nothing is wrong with the manifest, the licence or
the account: the browser refused to hand out the CDM. The page now detects this
before loading anything and names the https URL instead of the error code, and
`/api/status` advertises the https port so it can.

Two ways to get a certificate worth trusting:

**Tailscale (recommended).** If this machine is on a tailnet with HTTPS
certificates enabled in the admin console, Tailscale will issue a real
Let's Encrypt certificate for its `*.ts.net` name. No trust store to touch, and
every device on the tailnet can verify it:

```
tailscale cert --cert-file state/tls/live.crt --key-file state/tls/live.key <machine>.<tailnet>.ts.net
set TVTOLK_TLS_CERT=state\tls\live.crt
set TVTOLK_TLS_KEY=state\tls\live.key
```

Those certificates last 90 days; re-run `tailscale cert` (same filenames) and
restart the daemon. Only the `*.ts.net` name is on the certificate, so use that
name in the browser — the LAN IP will show a name mismatch.

**Your own certificate.** Any certificate with `serverAuth` fits, as long as the
name you browse to is in its SANs and the certificate is trusted by the client.
A self-signed one works after importing it into the Windows certificate store,
but Kodi's `inputstream.adaptive` verifies against its own CA bundle, which is
why the http listener stays available and separate.

Both listeners serve the same routes: the scheme is taken from the connection,
so an https request gets `https://` segment URLs in the manifest (an http URL
inside an https page is blocked as mixed content) and an http request keeps
`http://`.

## How playback works

1. `GET /v8/epg/programlocations/live?channel=<ch>` gives the content id of
   what is on air, with the user token.
2. `POST id.nlziet.nl/connect/token` with `grant_type=profile` exchanges that
   user token for a **profile-scoped** token. The handshake only answers to the
   second one.
3. `GET /v9/stream/handshake?...&offsetType=Live` allocates a stream and
   returns a signed Akamai manifest URL plus a licence URL and a
   `Nlziet-License` blob.
4. The manifest is fetched and **one** element is added: a `<BaseURL>` pointing
   at `/seg/<ch>/`. Every segment in NLZiet's manifests is relative, so this
   moves the whole media space through this daemon without touching the
   segment templates.
5. The player reads the Widevine PSSH from the untouched manifest, sends its
   challenge to `/licence/<ch>`, and we forward it to NLZiet's licence proxy
   with the ticket's capability token. The licence comes back opaque.

A ticket (handshake) is cached per channel for 30 minutes, because a DASH
player re-fetches a dynamic manifest every couple of seconds and a handshake
per poll would burn through the simultaneous-stream limit. A stale signed URL
is retried once with a fresh handshake.

## Sessions: pair once, then it renews

There is exactly one way in, and it is the one the TV app itself uses: an
OAuth device grant. It returns a **refresh token**, so the daemon renews the
session silently and no password is ever stored.

### Pairing

```
python -m tvtolk login
```

It prints a code and a link like `https://id.nlziet.nl/device?user_code=…`. Open
that on a phone or laptop, log in with the NLZiet account, confirm, and the
command writes the session to the state directory.

Two details that cost time if nobody tells you: the code is typed at
**`id.nlziet.nl/device`**, not at `nlziet.nl/koppel` (which is only the
instructions page the TV displays), and the identity server asks for its own
login — separate from `app.nlziet.nl`, which is why it feels different from
pairing inside the app.

Why the device grant matters: the TV's client (`triple-web-tv`) asks for
`api openid offline_access`, so the session comes back with a **refresh token**.
The access token lives one hour, the daemon renews it silently, and it saves the
rotated refresh token every time, so the session has no hard expiry. No password
sits anywhere on disk. If the pairing is ever revoked (NLZiet's device list, a
password change), the daemon says so and asks for `login` again — it does not
quietly fall back to something else.

### Pairing from the screen

The daemon does not have to be paired by the person who started it, and that
person does not need a shell. With no session:

* **The page** (`/`) asks for a code, prints it large enough to read from a
  sofa, shows the matching QR, and polls. Scan or type, log in, confirm — the
  page picks up the new session and loads the channels by itself. When a code
  expires it mints another, because the human is still standing there.
* **The playlist** does the same for players that are not browsers. With no
  session `/playlist.m3u` is a single channel: the code is in the name, the QR
  is its `tvg-logo`, and pressing play opens a **video of the code** full
  screen. Open the playlist on the TV to get a fresh code.

The QR is drawn by the daemon (`web/qr.py`, a small level-M encoder) rather than
by a CDN script or a third-party QR service: the code is short-lived but it is
still a login approval, and it should not leave the house. The page, the playlist
logo and the video all render the same symbol, so there is one implementation to
get right.

### The pairing channel

A TV in the living room sometimes has nothing but an IPTV player — no browser,
no keyboard, no second screen. A logo is a thumbnail in a list, not something
you can scan, so while unpaired the entry is a real channel you can press play
on:

```
/pair/stream.m3u8            H.264, 1280x720, 5 fps, no audio, no DRM
/pair/stream/<code>/segNNN.ts  MPEG-TS segments, 10 s each
```

H.264 in MPEG-TS over HLS is the lowest common denominator of IPTV players,
including set-top boxes that only ever learned HLS. The card shows the header
`KOPPEL DIT APPARAAT`, a 410 px QR, the six-character code in large letters,
and `ID.NLZIET.NL/DEVICE` for typing it on a phone. It is drawn in pure Python
(`web/card.py`, a 5x7 bitmap font) instead of with ffmpeg `drawtext`, so no
font discovery or filter escaping is needed on any OS.

The card is encoded once per code (about five seconds of CPU, ~1.7 MB for a ten
minute clip) and cached; every player on the network then gets the same bytes.
ffmpeg is the only thing here that is not in the Python standard library:

* **With ffmpeg** — on `PATH`, or set with `TVTOLK_FFMPEG` — the M3U entry
  points at `/pair/stream.m3u8`, with `#KODIPROP:...manifest_type=hls` for Kodi.
  No `license_key`: this channel has no DRM.
* **Without it** — the same entry points at `/pair/qr.png` and the code stays in
  the channel name. Worse to look at, still enough to pair.
* If an encoder is present but fails, the first request answers `503` and every
  later playlist falls back to the image rather than retrying a broken binary.

The clip is a VOD playlist that outlasts the five-minute code. When a player
re-opens the channel after the clip ends, `/pair/stream.m3u8` notices the code
has expired and mints a new one, so a dead code is never left on the screen.
`HEAD` probes work too, for players that check a channel before reading it.

Anybody who can reach the port can ask for a code. That grants nothing by
itself — approving it still needs the account password at `id.nlziet.nl` — but
it does mean the pairing screen is as reachable as everything else here. Treat
the port as trusted; it already serves your streams.

### Session lifetime

The paired session renews itself, so there is no eight-hour cliff. A few
details are still worth knowing:

- Renewal is **lazy**, not scheduled: a quiet night costs nothing, and a
  refresh happens only when someone actually presses play. One lock spans the
  whole obtain-and-persist sequence, so ten parallel requests after expiry
  produce one refresh, not ten — NLZiet rotates refresh tokens, and the loser
  would get a dead one.
- Refresh tokens **rotate**: the daemon writes the new one atomically after
  each renewal. Kill it in the millisecond between the exchange and the write
  and you may have to pair again.
- A stream that is **already playing** survives a revoked session for a while:
  its segment URLs are signed by the CDN, and the daemon only needs a fresh
  handshake when the cached ticket passes 30 minutes.
- If the pairing is revoked or the refresh token dies, the daemon says so and
  the page offers a new pairing code. There is no password fallback.
- `/api/status` is the honest read-out: `expires_in` goes negative once the
  token is dead, `has_refresh` says whether silent renewal is possible at all,
  and `can_relogin` repeats that for a monitor.

Running it unattended: pair once with `python -m tvtolk login`, then a wrapper
next to a Scheduled Task only needs the TLS variables (plus `NLZIET_PROFILE`
if you want a specific profile) — no credentials anywhere:

```bat
@echo off
set TVTOLK_TLS_CERT=C:\tvtolk\state\tls\live.crt
set TVTOLK_TLS_KEY=C:\tvtolk\state\tls\live.key
cd /d C:\tvtolk
python -m tvtolk
```

## Kodi: the non-browser player that works

**Kodi with `inputstream.adaptive`** is the realistic answer if you do not want
a browser. Two reasons, and both matter:

* it has a **Widevine CDM** (L3 on Windows/Linux, often L1 on Android TV /
  Nvidia Shield), which the protected channels require;
* `/playlist.m3u` is written in **Kodi's dialect**: the `#KODIPROP` lines name
  `inputstream.adaptive`, `manifest_type=mpd`,
  `license_type=com.widevine.alpha` and the licence URL. Generic IPTV players
  ignore those lines, so they never learn where to fetch the licence and cannot
  play the channels at all.

Setup:

1. Install Kodi (21 or newer); `inputstream.adaptive` ships with it.
2. Add-ons → **PVR IPTV Simple Client** → Configure → *M3U Playlist* → set
   "Location" to *Remote path (URL)* and enter
   `http://<this-machine>:8099/playlist.m3u` (or the https Tailscale URL).
3. TV → Channels. On first playback of a protected channel Kodi fetches the
   Widevine CDM once; that needs an internet connection.

Point Kodi at `http://<this-machine>:8099/playlist.m3u`. The playlist carries
the `#KODIPROP` lines `inputstream.adaptive` needs (DASH + `com.widevine.alpha`
+ licence URL; `R{SSM}|R` means "POST the raw challenge, take the raw reply").
VLC, mpv, ffplay, Plex and Jellyfin have no Widevine CDM and will not play these
streams. VLC *does* play the pairing channel, because that one is plain
H.264/HLS with no DRM — useful for checking the QR card, not for TV channels.

Where it is most likely to work well: **Android TV / Nvidia Shield / Fire TV**
with Kodi (usually Widevine L1, best quality), then Windows/Linux Kodi (L3;
NLZiet may cap quality). Raspberry Pi/LibreELEC works but is L3 and tight on
CPU. iOS, tvOS and Apple TV are out: FairPlay only, no Widevine.

With no session, that URL is not a channel list but the pairing entry described
[above](#the-pairing-channel): one channel whose name is the code, whose icon
is the QR, and whose stream is a full-screen card showing both. It is plain
HLS/H.264, so the `#KODIPROP` lines say `manifest_type=hls` and ask for no
licence; the DASH/Widevine properties above belong to the real channels.

Keep Kodi on http: it brings its own CDM, so the secure-context rule does not
apply to it, and its certificate bundle would reject a self-signed certificate.
The playlist is built from the request, so an http request gets http URLs
throughout — no mixed content, no certificate to install.

On **Android TV** the same Kodi setup applies. Two native apps also read the
`#KODIPROP` DRM lines — **OTT Navigator** and **Prysm** — but they want a plain
licence URL, so point them at `.../playlist.m3u?android=1`; that only removes
Kodi's `||R{SSM}|R` wrapper. TiviMate, IPTV Smarters Pro, Perfect Player and
VLC for Android have no Widevine path here and will only show the pairing
channel. See [QUICKSTART.md](QUICKSTART.md#android-tv-apps-in-the-living-room)
for the full list and the Widevine L1/L3 device caveats.

## Films and series: the Xtream login

NLZiet's on-demand catalogue (films, series with seasons and episodes,
programmes) is served as an **Xtream Codes API** at `/player_api.php`. That is
the format IPTV apps use for their "Films" and "Series" screens; an M3U only
gives them channels.

**Set up an app.** Which form an app takes is fairly random: some apps do not
accept an M3U, others do not accept Xtream. Always start with A.

* **A. Live TV:** add an **M3U** source with `/playlist.m3u` and the guide
  `/epg.xml`. Its `#KODIPROP` lines carry the Widevine licence.
* **B. Films and series:** add an **Xtream** source. If live TV already works
  through A, do not add the same channels again: turn this source's live
  channels off in the app. If A does not work at all, try B on its own.

| field | value |
| --- | --- |
| Server | `http://<this-machine>:8099` or your https Tailscale URL |
| Username / password | `nlziet` / `nlziet` while no login is set (anything works); otherwise the login set on the front page |

The Xtream API lists live channels too (`get_live_streams`, `xmltv.php`), but
Xtream has no field for a licence, so most apps cannot play them. OpenTV is the
exception: it gets the licence inside the `stream_id` (see below).

The `.php` is only the path players ask for; it is answered by Python here.

**DRM.** Xtream has no field for a licence server, and NLZiet's titles are
Widevine. Two things fill the gap:

* every VOD manifest gets a `dashif:Laurl` element naming
  `/vod/licence/<id>`, which Shaka-based browser players (IPTVnator) pick up
  on their own;
* for **OpenTV** (User-Agent `OpenTV/...`) the `container_extension` is
  `mpd|opentv-license-type=com.widevine.alpha&opentv-license-key=<url>`,
  the address suffix OpenTV reads its licence from. Other apps get `mpd`.
  OpenTV builds live addresses as `/live/<user>/<pass>/<stream_id>.<fmt>`, so
  for live its `stream_id` is `<num>.mpd|opentv-license-...&opentv-ext=`;
  the `.m3u8` it appends lands in the spare `opentv-ext` field.

Apps without a Widevine CDM (TiviMate, VLC, ...) show the catalogue but cannot
play it.

**API budget.** The catalogue (~30 calls) is synced once a day and kept in
`<state>/tvtolk.db` together with the guide; a series' episodes are fetched
when someone opens it, at most once a day. Players read the stored copy, so
browsing costs NLZiet nothing; only starting playback does (one handshake).

## Catch-up: watch what already aired

Programmes that have aired today or yesterday can be played again from the
guide, if NLZiet allows replay for them (`isReplayAllowed` in its guide data).

* **M3U:** every channel carries the standard catch-up attributes:
  `catchup="default" catchup-days="1"
  catchup-source="<base>/catchup/<channel>/{utc}/{utcend}.mpd"`. Kodi's IPTV
  Simple Client, OTT Navigator and others fill in `{utc}` themselves.
* **Xtream:** live channels report `tv_archive=1`, guide rows that can be
  replayed have `has_archive=1`, and both timeshift forms are answered:
  `/timeshift/<user>/<pass>/<minutes>/<YYYY-MM-DD:HH-MM>/<stream_id>.ts` and
  `/streaming/timeshift.php?...&stream=<id>&start=<YYYY-MM-DD:HH-MM>`.

A replay is the programme's own on-demand stream, from its start: TVtolk looks
up which programme was on at that time in the stored guide (no extra guide
calls) and makes the same `OnDemand` handshake as for a film. While a channel
plays a replay, its `/licence/<channel>` answers for the replay, because M3U
players keep using the licence URL from the channel's `#KODIPROP` line;
tuning back to live ends that.

## Testing locally

To see the playlist behave the way a TV sees it, open the whole M3U in VLC:

```
vlc http://localhost:8099/playlist.m3u
```

VLC plays the **pairing channel** (plain H.264/HLS, no DRM). It cannot play the
real channels: they are Widevine-protected and VLC has no CDM. For those, use
Kodi as above, or open `http://localhost:8099/` in Chrome/Edge — `localhost`
is a secure context, so EME works there without the https listener.

`tvtolk/tools/m3u_player.py` is a dependency-free checker for the playlist
itself; it parses `#EXTINF`/`#KODIPROP` lines rather than assuming one channel:

```
python -m tvtolk.tools.m3u_player --list
python -m tvtolk.tools.m3u_player --check
python -m tvtolk.tools.m3u_player --play 1
```

`--play` launches VLC (or `ffplay`) for entries that do not need a CDM, and
says which client to use for ones that do. It never tries to decrypt anything;
it is a test tool, not part of the daemon.

## Tests

The suite is plain standard-library `unittest`: no pytest, no network, and no
ffmpeg (the encoder is replaced by a fake runner). From the repository root:

```
python -m unittest discover -s tvtolk/tests -t .
```

About 250 tests cover the layer boundaries (enforced by `test_architecture.py`),
token renewal, manifest rewriting, the router and the socket server, the HTTP
adapters against a real local server, the composition root, pairing, catch-up,
settings, the QR/PNG encoders and the M3U checker. CI runs ruff, the tests on
Python 3.12 and 3.13, and fails below 85 % coverage. The QR digest pinned in
`test_qr.py` was decoded with an independent implementation (jsQR) before it was
pinned; that decoder is a local verification harness, not a dependency.

## Docker

The image is `python:3.12-slim` plus ffmpeg. There are no Python dependencies
to install; ffmpeg is there only so the pairing video channel also works inside
a container:

```
docker compose up --build -d
docker compose logs -f
```

* `http://localhost:8099/playlist.m3u` — Kodi and M3U players. If those host
  ports are already taken, set `TVTOLK_HTTP_PORT` / `TVTOLK_HTTPS_PORT`
  before `docker compose up` (see the comments in `docker-compose.yml`).
* Browsers still need https for EME. Put a trusted certificate in the state
  volume (`/state/tls/`), uncomment `TVTOLK_TLS_CERT`/`TVTOLK_TLS_KEY` in
  `docker-compose.yml`, and browse to the name on the certificate on port 8443.
* Tokens live in the named volume `state`. `docker compose down` keeps it;
  `docker compose down -v` deletes it and you have to pair again.
* A fresh container has no session, so the playlist shows the pairing channel.
  Pair with `docker compose exec tvtolk python -m tvtolk login`, or just open
  the playlist or the page and scan the QR.
* The container runs as uid 10001. If you replace the volume with a host bind
  mount, that directory has to be writable by uid 10001.

## Tailscale: the gateway as its own node

`docker-compose.yml` publishes ports on the LAN. If you would rather have the
gateway be a **node on your tailnet** — reachable from a TV or phone anywhere,
with a real HTTPS certificate and no port open on the LAN — use
`compose.tailnet.yml`. It runs `tailscaled` as a sidecar and puts the gateway in
the *same network namespace*, with no `ports:` at all:

```
docker compose -f compose.tailnet.yml up --build -d
docker compose -f compose.tailnet.yml logs -f tailscale
```

Before that, enable **HTTPS certificates** in the tailnet's DNS settings — the
one admin-console step. Enabling it also turns on **MagicDNS** (HTTPS
certificates require it), so it is a single switch, not two. No auth key to
create: with no
`TS_AUTHKEY`, the sidecar prints a one-time browser login link
(`To authenticate, visit: https://login.tailscale.com/…`). Open it, approve the
node, and the rest is automatic — the sidecar waits for the node, enables
Tailscale Serve, and prints the URL, for example
`nlziet: ready at https://nlziet.<your-tailnet>.ts.net/`. The login is saved in
the `ts-state` volume, so you click it once.

For a headless box, pass an auth key instead and skip the link:
`TS_AUTHKEY=tskey-auth-... docker compose -f compose.tailnet.yml up --build -d`.

Serve terminates TLS with a certificate Tailscale provisions and renews for
the node's MagicDNS name, so browsers get a secure context (EME/Widevine)
without any `TVTOLK_TLS_CERT`/`KEY` in the daemon. It preserves the original
`Host` header and sets `x-forwarded-proto: https`, which is exactly what
TVtolk uses to build the manifest and playlist URLs. The M3U on the tailnet is
then `https://<node-name>.<your-tailnet>.ts.net/playlist.m3u`.

Notes worth knowing:

* `TS_USERSPACE=true` is the default and needs no `/dev/net/tun` — which Docker
  Desktop on Windows does not expose. Incoming tailnet connections are
  forwarded to the same port on localhost; ordinary outbound internet traffic
  (needed for `api.nlziet.nl`) still uses Docker's normal network.
* `TS_HOSTNAME` changes the node name (default `nlziet`).
* Serve is enabled automatically on every start and its configuration is stored
  in the node state, so it comes back after a restart.
  `docker compose -f compose.tailnet.yml exec tailscale tailscale serve reset`
  turns it off.
* If a first start used a bad/expired key, clear the node state with
  `docker compose -f compose.tailnet.yml down -v` and start again.
* **Survives a reboot.** Both services use `restart: always`, so they come back
  on their own after a reboot or a Docker restart — the Tailscale login is saved
  in the node state, so there is no re-login. The one piece Docker cannot set:
  Docker Desktop must itself start at login (Docker Desktop → Settings → General
  → "Start Docker Desktop when you sign in"). On Linux with the system Docker
  engine this is automatic (`systemctl enable docker`).
* Keep any `TS_AUTHKEY` out of the repository: `.env` is gitignored and the key
  is only ever read from the environment. The browser login needs no key at all.
* Serve stays **inside** the tailnet. Funnel is a different command and is not
  used here: this daemon holds your session and must not be public.

## Layers

```
domain/       frozen values and errors; imports nothing
ports.py      Protocols: what services may depend on
adapters/     network/disk only: api, identity, relay, tokens, catalog, store
services/     the rules: session, profile, playback, transport, pairing, guide,
              on-demand catalogue, settings, Xtream login
web/          http.py (router), routes/ (one module per area), output formats,
              static/ (the page: index.html, style.css, app.js), QR and card
tools/        local M3U checker (development only; the daemon never imports it)
app.py        composition root; the only file that knows every layer
```

Services never import adapters, and `tests/test_architecture.py` fails the build
if an import points the wrong way. See [docs/architecture.md](docs/architecture.md)
for the diagram, the request flow and where new features go.

## Limits, honestly

- The paired session can be revoked from your NLZiet device list at any time;
  that is their feature, not a bug here. Recovery is one `python -m TVtolk
  login`.
- Refresh tokens rotate: the daemon writes the new one atomically after each
  renewal. Kill it in the millisecond between the exchange and the write and you
  may have to pair again.
- One profile per daemon (`NLZIET_PROFILE`), because the handshake is
  profile-scoped.
- One stream session per channel at a time, reused for 30 minutes. Two players
  on the same channel share it; different channels each allocate their own,
  and NLZiet's plan limit (1 on Basis) still applies.
- No authentication on the HTTP server: keep it on the LAN or tailnet. That
  includes the pairing screen — anyone who can open it can get a code, though
  approving the code still needs the account password.
- The pairing video needs ffmpeg, which is optional and not bundled. It is a
  ten-minute VOD clip of a still image; after it ends, re-opening the channel
  mints a new code. It is not a live channel, so a player left on it overnight
  eventually returns to its channel list.
- A desktop browser gets Widevine **L3**, which is software decryption: NLZiet's
  licence server decides what that is allowed to be, and it may cap quality or
  refuse a title. iOS Safari cannot play any of this (FairPlay only), and
  VLC/mpv/Plex have no CDM at all.
