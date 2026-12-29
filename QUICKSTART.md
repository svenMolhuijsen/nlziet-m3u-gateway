# Quick start

Five ways to run `nlziet-local-gateway`. They are independent — pick the one that
fits the machine you have. Device pairing is the only way in: scan a QR code
once, and no NLZiet password is ever stored. Nothing decrypts anything, and no
option puts the daemon on the public internet.

**New here? Use Docker without Tailscale (section 1). Two commands, one URL.**

## Choose your path

| you want | path | players use |
| --- | --- | --- |
| Try it in two minutes on one machine | **1. Docker, no Tailscale** | `http://localhost:8099/playlist.m3u` |
| A home server for the LAN | **1. Docker, no Tailscale** | `http://<lan-host>:8099/playlist.m3u` |
| Reach it from a TV/phone anywhere, privately | **2. Docker + Tailscale** | `https://<node>.<tailnet>.ts.net/playlist.m3u` |
| No Docker on that machine | **3. Python, no Tailscale** | `http://localhost:8099/playlist.m3u` |
| Python on a machine already on a tailnet | **4. Python + Tailscale** | `https://<machine>.<tailnet>.ts.net/playlist.m3u` |
| A Linux box that is always on, no Docker | **5. systemd user service** | `http://<lan-ip>:8099/playlist.m3u` + Tailscale Serve |

### The one rule that decides everything

A browser only exposes EME (Widevine) on a **secure context**: `https://`, or
`http://localhost`. Kodi and most IPTV players bring their own CDM and are fine
with plain http. So:

- `http://localhost:8099/` works in a browser on the machine itself.
- `http://<lan-ip>:8099/` works for Kodi on other machines, but a browser there
  will fail with `Shaka Error 6020` until you give it https (sections 2 or 4,
  or your own certificate).
- Tailscale Serve and the daemon's own TLS listener both provide that https.

### Three ways to get https — and where the TLS variables fit

`NLZIETD_TLS_CERT` and `NLZIETD_TLS_KEY` are just **paths to two PEM files**
(a certificate chain and its private key). Setting both enables the daemon's
own https listener on port 8443. Without them it is plain http only. They are
optional, not Tailscale-specific, and nothing else in the project reads them.

| how | who terminates TLS | TLS variables? | renewal |
| --- | --- | --- | --- |
| **Tailscale Serve** (sections 2, 4A and 5) | Tailscale, with a certificate for the `*.ts.net` name | **no** | automatic |
| your own certificate (section 1) | nlzietd on 8443 | **yes** | up to you |
| `tailscale cert` + own listener (section 4B) | nlzietd on 8443 | **yes** | re-run every 90 days |

So `tailscale cert` *produces* those two files, and the variables *consume*
them. With Tailscale Serve the daemon stays on plain http 8099 and Tailscale
handles TLS — no files, no renewal, no variables. Either way the http port stays
available for Kodi.

Keep it private: there is no authentication on the HTTP server. Every path
below stays on a LAN or a tailnet. **Funnel is never used.**

## First run: pairing (all paths)

A fresh daemon has no session, so `/playlist.m3u` is not a channel list yet: it
is **one channel** whose name is the pairing code and whose stream is a
full-screen QR card. Open the playlist in an M3U player, scan the code, log in
at `id.nlziet.nl/device` and confirm. The daemon notices by itself.

Alternatively pair from a terminal:

```
python -m nlzietd login                              # Python installs
docker compose exec nlzietd python -m nlzietd login  # Docker installs
```

The session is saved in `nlzietd/state/tokens.json` (Python) or the `state`
volume (Docker). It renews itself with a refresh token; back that file/volume
up. **Do not share it** — it is a bearer token for your account.

## Which player works without a browser?

**Kodi with `inputstream.adaptive`** is the one to bet on. It has a Widevine
CDM, and it is also the only player that reads the `#KODIPROP` lines in our M3U —
those lines are what tell a player where to fetch the licence. Generic IPTV
apps ignore them and therefore never even get that far.

| player | real channels (Widevine DASH) | pairing channel (plain HLS) |
| --- | --- | --- |
| **Kodi + `inputstream.adaptive`** | **yes** | yes |
| Chrome/Edge (browser) | yes, on https or localhost | yes |
| VLC, mpv, ffplay | no — no CDM | **yes** |
| Tivimate, Perfect Player, OTT Navigator, IPTV Smarters | no — ignore `#KODIPROP` | yes |
| iOS / Apple TV | no — FairPlay only | yes |

Best hardware for Kodi: Android TV / Nvidia Shield / Fire TV (usually Widevine
**L1**, best quality), then Windows or Linux (L3; NLZiet may cap quality).
Setup steps are in [README.md](README.md#kodi-the-non-browser-player-that-works).
VLC is still handy: it plays the pairing channel, so you can check the QR card
without a CDM.

## Android TV apps in the living room

The TV case has two halves, and they need different things:

| app | pairing channel (plain HLS) | real channels (Widevine DASH) |
| --- | --- | --- |
| **Kodi for Android TV** | yes | **yes**, with the default playlist |
| **OTT Navigator** | yes | **yes**, with `?android=1` + hardware codecs |
| **Prysm** | yes | yes, with `?android=1` (or a manual licence URL) |
| **OpenTV** | yes | **yes**, with the default playlist; films/series via the Xtream login |
| TiviMate, IPTV Smarters Pro, Perfect Player, Televizo, XCIPTV, VLC for Android | yes | **no** |

**Kodi for Android TV** is the safest bet: it reads our M3U unchanged. Install
it (store or APK from kodi.tv), add **PVR IPTV Simple Client**, and paste the
playlist URL.

**OTT Navigator** is the best native TV UI. It explicitly reads Kodi-compatible
`#KODIPROP` DRM lines, but wants a plain licence URL rather than Kodi's
four-field wrapper — so give it:

```
http://<host>:8099/playlist.m3u?android=1
```

In its settings, turn on **Use hardware codecs**: software/VLC codecs get no
licence data. **Prysm** (open source, ExoPlayer-based) is similar; if it does
not pick up DRM automatically, set the licence URL for a channel to
`<base>/licence/<channel-id>`.

`?android=1` (alias `?flavor=android`) changes exactly one thing: it drops the
`||R{SSM}|R` suffix from `license_key`, because Android's MediaDrm already
POSTs the raw challenge. Kodi keeps using the default URL. Both hit the same
`/licence/<ch>` proxy.

Two honest limitations:

- **The device matters more than the app.** Widevine must be in the firmware.
  Certified Android TV / Google TV devices (Nvidia Shield, Chromecast with
  Google TV, major-brand TVs) usually have **L1**; cheap no-name boxes often
  have no Widevine at all, and nothing will play. L3 works but NLZiet may cap
  quality. There is no LG webOS or Samsung Tizen build of these DRM players —
  use a box or stick.
- The guide is at `<base>/epg.xml` (XMLTV, today into the night); the M3U
  header points at it, so most apps find it on their own.

### Films and series

Add a second source in the app, type **Xtream**: server `<base>` (the same
address as the M3U, without `/playlist.m3u`), username and password anything
(e.g. `nlziet` / `nlziet`). You get NLZiet's films, series and programmes with
posters, seasons and episodes. **OpenTV** plays them on Android TV; in a
browser, IPTVnator does. Details in
[README.md](README.md#films-and-series-the-xtream-login).

The apps that cannot do Widevine are still useful: they all play the pairing
channel, so you can scan the QR and log in from the sofa with whatever is
already installed on the TV.

---

## 1. Docker, no Tailscale (recommended to start)

Requires Docker. The image contains Python 3.12 and ffmpeg, so the pairing
video channel works immediately.

```
docker compose up --build -d
docker compose logs -f
```

| what | URL |
| --- | --- |
| M3U for Kodi / IPTV players | `http://localhost:8099/playlist.m3u` |
| browser player on this machine | `http://localhost:8099/` |
| Kodi on another machine | `http://<lan-host>:8099/playlist.m3u` |
| health check | `http://localhost:8099/healthz` |

- If `8099`/`8443` are taken on the host, set the host ports without editing
  anything: `NLZIETD_HTTP_PORT=18099 NLZIETD_HTTPS_PORT=18443 docker compose up -d`.
- For **browsers on other machines**, plain http is not enough. Either use a
  certificate you own (mount it into `/state/tls`, set `NLZIETD_TLS_CERT` and
  `NLZIETD_TLS_KEY`, and browse to port 8443), or take section 2 — Tailscale
  gives you a trusted certificate with no files to renew.
- `docker compose down` keeps the token volume; `down -v` deletes it and you
  have to pair again.

## 2. Docker + Tailscale (its own node)

The gateway becomes a node on your tailnet with **no published ports at all** —
nothing listens on the LAN. `tailscaled` runs as a sidecar in userspace mode,
which works even where `/dev/net/tun` is unavailable (Docker Desktop on
Windows).

Prerequisite in the Tailscale admin console: enable **HTTPS certificates** (DNS
tab). That is the one switch — enabling it turns on **MagicDNS** too, since
HTTPS certificates depend on it, so you do not toggle MagicDNS separately. No
auth key to mint.

```
docker compose -f compose.tailnet.yml up --build -d
docker compose -f compose.tailnet.yml logs -f tailscale
```

The log prints a login link — `To authenticate, visit: https://login.tailscale.com/…`.
Open it, approve the node, and the rest happens by itself: the sidecar enables
Tailscale Serve and prints `nlziet: ready at https://nlziet.<your-tailnet>.ts.net/`.
You click the link once; the login is saved in the `ts-state` volume.

Serve terminates TLS with a certificate Tailscale provisions and renews, so
browsers get a secure context and Widevine works — the daemon itself needs no
certificate files.

**Headless / unattended?** Skip the link by passing an auth key
(Settings → Keys; an ephemeral, tagged key is fine):

```
TS_AUTHKEY=tskey-auth-... docker compose -f compose.tailnet.yml up --build -d
```

| what | URL |
| --- | --- |
| browser player | `https://nlziet.<your-tailnet>.ts.net/` |
| M3U on the tailnet | `https://nlziet.<your-tailnet>.ts.net/playlist.m3u` |

- `TS_HOSTNAME=my-tv` changes the node name (default `nlziet`).
- Serve is enabled automatically on every start and its config is saved in the
  node state, so it survives a restart. To turn it off:
  `docker compose -f compose.tailnet.yml exec tailscale tailscale serve reset`.
- Keep any `TS_AUTHKEY` out of the repository — put it in a gitignored `.env` or
  pass it inline. With the browser login you need no key at all.
- **Survives a reboot.** Both containers use `restart: always`, so they come
  back by themselves after a reboot or a Docker restart — no key, no re-login
  (the node state is saved). One thing Docker can't set for you: Docker Desktop
  itself must start at login. Turn it on once in **Docker Desktop → Settings →
  General → "Start Docker Desktop when you sign in to your computer"**. After
  that, power on → it all comes up on its own.

## 3. Python, no Tailscale

Requires Python 3.12+. The daemon has **no third-party Python packages**.
ffmpeg is optional: with it the pairing entry is a video channel; without it
the same entry falls back to the QR image (the code is still in the channel
name). Install it (`winget install Gyan.FFmpeg` on Windows) or point
`NLZIETD_FFMPEG` at the executable.

```
python -m nlzietd login     # once; or start unpaired and use the playlist
python -m nlzietd
```

| what | URL |
| --- | --- |
| M3U | `http://localhost:8099/playlist.m3u` |
| browser on this machine | `http://localhost:8099/` |
| Kodi on the LAN | `http://<lan-host>:8099/playlist.m3u` |

- `NLZIETD_PORT`, `NLZIETD_TLS_PORT` and `NLZIETD_STATE` change the ports and
  state directory.
- For browsers on other machines, supply your own certificate:
  `set NLZIETD_TLS_CERT=...\live.crt` and `set NLZIETD_TLS_KEY=...\live.key`,
  then browse to `https://<host>:8443/`. Kodi keeps using plain http.
- Running unattended: see the Scheduled Task wrapper in [README.md](README.md).

## 4. Python + Tailscale

Two options, both on a machine that already runs the Tailscale client.

**A. Tailscale Serve (no certificate files).** Let the host's Tailscale
terminate TLS and proxy to the daemon's plain http port:

```
python -m nlzietd
tailscale serve --bg 8099
```

Use `https://<machine>.<tailnet>.ts.net/` in a browser and
`https://<machine>.<tailnet>.ts.net/playlist.m3u` for Kodi. Serve preserves the
`Host` header and sets `x-forwarded-proto: https`, which is what the daemon
uses to build its URLs. `http://<machine>:8099/` stays available for Kodi.

**B. The daemon's own TLS listener.** Issue a real Let's Encrypt certificate
for the machine's MagicDNS name, then point the daemon at it:

```
tailscale cert --cert-file state/tls/live.crt --key-file state/tls/live.key <machine>.<tailnet>.ts.net
set NLZIETD_TLS_CERT=state\tls\live.crt
set NLZIETD_TLS_KEY=state\tls\live.key
python -m nlzietd
```

Browsers use `https://<machine>.<tailnet>.ts.net:8443/`; Kodi uses http on
8099. Those certificates last 90 days — re-run `tailscale cert` and restart.

## 5. Linux systemd user service (always on)

For a Linux box that stays on — no Docker, no image to rebuild. nlzietd is
standard-library Python, so it runs directly; ffmpeg is optional (only the
pairing video channel needs it).

```
# Clone this repository into ~/nlzietd first (use its clone URL), then:
mkdir -p ~/.config/systemd/user ~/.local/state/nlzietd
cp ~/nlzietd/deploy/nlzietd.service ~/.config/systemd/user/nlzietd.service
systemctl --user daemon-reload
systemctl --user enable --now nlzietd.service
sudo loginctl enable-linger "$USER"     # start at boot without logging in
```

`deploy/nlzietd.service` runs `/usr/bin/python3 -m nlzietd` from `~/nlzietd`,
keeps tokens in `~/.local/state/nlzietd` (outside the clone, so `git pull` is
safe) and restarts on failure.

Add Tailscale Serve on the host for browsers:

```
tailscale serve --bg 8099
```

That gives `https://<this-node>.<tailnet>.ts.net/playlist.m3u` on the tailnet.
Devices **not** on the tailnet — a living-room TV, for example — use the plain
LAN address `http://<lan-ip>:8099/playlist.m3u`. The daemon listens on
`0.0.0.0`, so both work at the same time; just make sure the host firewall
allows inbound 8099 from the LAN. No Funnel, nothing public.

A fresh install is unpaired: the playlist shows one pairing channel. Scan the
QR from `https://<this-node>.<tailnet>.ts.net/` — or from an IPTV app on the TV
— and the channel list appears by itself. Do **not** copy `tokens.json` from
another running daemon: refresh tokens rotate, so two daemons would kick each
other out.

Update and watch:

```
cd ~/nlzietd && git pull && systemctl --user restart nlzietd
systemctl --user status nlzietd
journalctl --user -u nlzietd -f
```

### A stable name: Tailscale Services

Tailscale Serve publishes under the *node's* MagicDNS name, which changes if
the gateway moves. A **Tailscale Service** keeps one name and its own virtual
IP across hosts. This deployment uses `svc:nlziet-gateway`, so the playlist is
always `https://nlziet-gateway.<tailnet>.ts.net/playlist.m3u` — moving the
gateway to another machine does not change a single client's URL.

It needs admin-console work and a **tagged** host (`service hosts must be
tagged nodes`); a desktop authenticated with a user account is not:

1. Define the Service with endpoint `tcp:443` — admin console → **Services**,
   or `PUT /api/v2/tailnet/-/vip-services/svc%3Anlziet-gateway` with
   `{"name":"svc:nlziet-gateway","ports":["tcp:443"]}`. On an update the
   existing `addrs` must be sent too.
2. Get a **tagged** auth key. Keys created without a tag cannot tag a node:
   `POST /api/v2/tailnet/-/keys` with
   `{"capabilities":{"devices":{"create":{"reusable":true,"preauthorized":true,"tags":["tag:nlziet"]}}},"expirySeconds":3600}`.
   Re-authenticate the host with it:
   `sudo tailscale up --ssh --operator=<user> --force-reauth --auth-key=<key>`.
   Do this over local/LAN ssh, **not** over Tailscale SSH or RDP — re-auth can
   briefly drop the tunnel. Revoke the key once the node shows its tag.
3. Add `tagOwners` for the tag, an `autoApprovers.services` entry for the
   Service, an ACL grant
   `{"src": ["autogroup:member"], "dst": ["svc:nlziet-gateway"], "ip": ["443"]}`,
   and an `ssh` rule for the tag so Tailscale SSH keeps working. Post the
   policy back with the `If-Match` ETag from `GET /acl`.
4. Advertise: `tailscale serve --service=svc:nlziet-gateway --https=443 8099`.
   With the auto-approver the host becomes `approved:auto` / `configured: ready`.
   Keep the node-level `tailscale serve --bg 8099` too if you want the old
   per-node URL as a fallback.

A Service VIP is reachable **only from tailnet nodes**, so devices without
Tailscale — a living-room TV — keep using the LAN address above. That is the
"open a port" side of the setup (the host firewall must allow inbound 8099
from the LAN), not Funnel: nothing is public.

---

## Verify it works

```
curl http://localhost:8099/healthz
python -m nlzietd.tools.m3u_player --list
python -m nlzietd.tools.m3u_player --check
python -m unittest discover -s nlzietd/tests -t .
```

`--list` shows the parsed channels, `--check` fetches every URL in the
playlist, and `--play N` opens an entry in VLC/ffplay (or explains which client
you need for a Widevine channel).

## When something looks wrong

| symptom | cause / fix |
| --- | --- |
| `Shaka Error 6020` in a browser | no secure context — use https or `http://localhost` (sections 2 or 4, or your own certificate) |
| VLC plays the pairing channel but no TV channels | VLC has no Widevine CDM; use Kodi (`inputstream.adaptive`) or Chrome/Edge |
| playlist keeps showing one pairing channel | no session yet — scan the QR and confirm at `id.nlziet.nl/device` |
| pairing entry is an image, not a video | ffmpeg missing — install it or set `NLZIETD_FFMPEG`; the code is still in the channel name |
| `8099` already in use | `NLZIETD_PORT` (Python) or `NLZIETD_HTTP_PORT` (Docker) |
| container cannot write tokens | the `/state` bind mount must be writable by uid 10001 |
| Tailscale node stuck after a bad key | `docker compose -f compose.tailnet.yml logs tailscale` shows why (expired key, or HTTPS certificates not enabled); fix it, then `down -v` and start again |

Still stuck? `/api/status` reports whether the session, the profile and the
channel catalogue are alive.
