![TVtolk: NLZiet live TV in your IPTV devices](docs/banner.jpg)

# TVtolk

[![CI](https://github.com/svenMolhuijsen/tvtolk/actions/workflows/ci.yml/badge.svg)](https://github.com/svenMolhuijsen/tvtolk/actions/workflows/ci.yml)

**A gateway to use your personal NLZiet subscription in your IPTV apps.**

*Tolk* is Dutch for interpreter. TVtolk runs on a machine in your home, signs in
to NLZiet once with your own account, and translates what NLZiet offers into the
formats IPTV apps understand: **M3U** and **XMLTV** for live TV and the guide,
and the **Xtream** API for films and series. Streams stay Widevine-protected
end to end; TVtolk never decrypts anything.

![How it works: NLZiet, TVtolk and your TV](docs/screenshots/schematic.png)

![TVtolk in OpenTV: guide, programme details, films and series](docs/screenshots/opentv.jpg)

## Contents

- [Features](#features)
- [Which apps work](#which-apps-work)
- [Quick start](#quick-start)
- [Link your NLZiet account](#link-your-nlziet-account)
- [Add TVtolk to your app](#add-tvtolk-to-your-app)
- [Catch-up](#catch-up)
- [Settings](#settings)
- [Configuration](#configuration)
- [Watching in a browser needs https](#watching-in-a-browser-needs-https)
- [How it works](#how-it-works)
- [Security and privacy](#security-and-privacy)
- [Is this okay for NLZiet?](#is-this-okay-for-nlziet)
- [Limits](#limits)
- [Development](#development)
- [Licence](#licence)

## Features

- **Live TV** for every NLZiet channel, as an M3U playlist with the Widevine
  licence on each channel (`#KODIPROP`).
- **TV guide** as XMLTV, for today into the night, matched to the channels.
- **Films and series** through the Xtream API, with posters, seasons and
  episodes.
- **Catch-up**: programmes that aired today or yesterday play again from the
  guide, through the standard M3U `catchup` attributes and Xtream timeshift.
- **Pairing from the sofa**: without a session, every channel shows a code and
  a QR code to link your account, as a picture or as a video.
- **A web page** that shows the server status, a guide with a preview player,
  and a three-step setup for your apps, in Dutch and English.
- **A settings screen**: account, sync status, guide and catch-up days, films
  and series on or off, which channels to show and in what order.
- **Light on NLZiet**: channels, guide and catalogue are synced to a local
  SQLite database about once an hour. Your apps read that copy.
- **Standard library only**: Python 3.12+, no dependencies. ffmpeg is optional,
  for the pairing video.

## Which apps work

NLZiet streams are DASH with Widevine, so an app needs a Widevine player and a
way to receive the licence address. Which form an app accepts is fairly random,
so TVtolk offers both.

| App | Live TV | Films and series | Notes |
| --- | --- | --- | --- |
| **OpenTV** (Android TV) | yes, M3U or Xtream | yes, Xtream | tested |
| **IPTVnator** (computer) | yes, Xtream | yes, Xtream | tested; set the player to "HTML5 Player" |
| **Kodi** + inputstream.adaptive | yes, M3U | no | best on Android TV / Nvidia Shield |
| **OTT Navigator**, **Prysm** | yes, M3U | no | read the same `#KODIPROP` lines |
| **Nuvio Live TV** | yes, M3U | no | its code reads `#KODIPROP` Widevine; not tested end to end |
| **The TVtolk page** in Chrome, Edge, Firefox | yes | no | needs https, see below |
| TiviMate, IPTV Smarters, VLC | no | no | no Widevine; they list channels but cannot play them |
| iPhone, iPad, Apple TV, Safari | not yet | not yet | Apple uses FairPlay instead of Widevine |

## Quick start

TVtolk serves on port **8099**. Keep it on your home network or tailnet; it
holds your NLZiet session and must not be exposed to the internet.

**Docker**

```
docker compose up --build -d
```

**Python**

```
python -m tvtolk
```

**Tailscale**, as its own node with a real https address:

```
docker compose -f compose.tailnet.yml up --build -d
```

Then open `http://<this-machine>:8099/` in a browser. [QUICKSTART.md](QUICKSTART.md)
walks through each option step by step, including a systemd unit for Linux.

## Link your NLZiet account

A fresh TVtolk has no session. Linking works the way a TV does it, with a code:

1. Open the TVtolk page, or start any channel in your app. Both show a code and
   a QR code.
2. Scan the QR code, or open **id.nlziet.nl/device** on your phone.
3. Log in with your NLZiet account and enter the code.

The page continues by itself. From then on the session renews itself with a
refresh token; no password is stored anywhere. You can also link from a
terminal with `python -m tvtolk login`.

While TVtolk is not linked, every stream address plays a **pairing card** with
the code and the QR code: as DASH when the app asked for an `.mpd`, as HLS
otherwise. A TV that still has the old channel list shows how to link again
instead of an error. With ffmpeg installed the card is a video; without it, the
QR code is shown as the channel picture.

## Add TVtolk to your app

Start with A. If live TV plays right away, add B for films and series. If A does
not work in your app, try B on its own.

**A · Live TV (M3U)**

| Field | Value |
| --- | --- |
| Playlist | `http://<this-machine>:8099/playlist.m3u` |
| Guide (EPG, XMLTV) | `http://<this-machine>:8099/epg.xml` |

The playlist adapts to the app: Kodi gets its own licence format, and Android
players such as OTT Navigator, Prysm and Nuvio get a plain licence address
(force it with `?android=1`).

In **Kodi** (21 or newer): Add-ons → *PVR IPTV Simple Client* → Configure →
M3U playlist → *Remote path (URL)*, enter the playlist address, and add the
guide address under EPG. Kodi downloads its Widevine module the first time you
play a channel.

**B · On demand (Xtream)**

| Field | Value |
| --- | --- |
| Server | `http://<this-machine>:8099` (or your https address, port 443) |
| Username / password | `nlziet` / `nlziet`, or the login you set on the page |

The Xtream login brings the channels too. If you already have live TV through
A, turn this source's live channels off in the app, or you will see every
channel twice.

How the licence reaches the player through Xtream, which has no field for it:
every manifest names its licence address in a `dashif:Laurl` element (browser
players read it), and OpenTV gets it in the address suffix it reads
(`|opentv-license-type=…&opentv-license-key=…`), for films in
`container_extension` and for live TV in the `stream_id`.

## Catch-up

Programmes that aired today or yesterday can be played again, when NLZiet allows
replay for them. The number of days is a setting (0 turns it off).

- **M3U:** each channel has `catchup="default"`, `catchup-days` and
  `catchup-source=".../catchup/<channel>/{utc}/{utcend}.mpd"`. Kodi's IPTV
  Simple Client, OTT Navigator and others fill in the time themselves.
- **Xtream:** channels report `tv_archive`, replayable guide rows have
  `has_archive=1`, and both timeshift forms are answered (`/timeshift/...` and
  `/streaming/timeshift.php`).

A replay plays the programme from its start. TVtolk finds the programme in the
stored guide (no extra calls to NLZiet) and asks NLZiet for it as on-demand
content.

## Settings

Open **Settings** in the top bar of the page, or go to `/#instellingen`.

- **Account:** whether TVtolk is linked, and a button to unlink.
- **Status:** the last sync, NLZiet calls today, the catalogue size, and
  **Sync now**.
- **Guide, catch-up and films:** days of guide ahead (1 to 3), days of
  catch-up (0 to 7), films and series on or off.
- **Channels:** show or hide each channel, and change the order. This applies to
  the playlist, Xtream and the guide.
- **Advanced:** CORS addresses for web apps, the request log, debug routes.

The server address and the Xtream login are set on the start page (steps 2 and
3). Once a login is set, the settings screen asks for it, so not everyone on
your network can change or unlink TVtolk.

## Configuration

Network, https and storage are set with environment variables, because a mistake
there would make the settings page unreachable. Everything else is on the
settings screen.

| Variable | Default | Meaning |
| --- | --- | --- |
| `TVTOLK_HOST` | `0.0.0.0` | bind address |
| `TVTOLK_PORT` | `8099` | http port |
| `TVTOLK_TLS_CERT`, `TVTOLK_TLS_KEY` | none | certificate and key (PEM); turns on the https listener |
| `TVTOLK_TLS_PORT` | `8443` | https port |
| `TVTOLK_STATE` | `tvtolk/state` | session, database and caches |
| `TVTOLK_FFMPEG` | `ffmpeg` on `PATH` | encoder for the pairing video |
| `NLZIET_PROFILE` | first profile | which NLZiet profile to use |
| `TVTOLK_CORS_ORIGINS`, `TVTOLK_LOG`, `TVTOLK_DEBUG` | none, off, on | starting values; the settings screen overrides them |

Settings from before the rename (`NLZIETD_*`) and an existing `nlzietd.db` are
still read.

## Watching in a browser needs https

Browsers only allow Widevine on `https://` pages or on `http://localhost`. On a
plain http address from another machine, playback fails before it starts; the
page warns about this and points to the https address.

The easiest https is **Tailscale Serve**: a real certificate for your
`*.ts.net` name, renewed automatically (`compose.tailnet.yml` sets it up). You
can also give TVtolk your own certificate with `TVTOLK_TLS_CERT` and
`TVTOLK_TLS_KEY`. TV apps such as OpenTV and Kodi bring their own Widevine and
work with plain http.

## How it works

For a live channel:

1. TVtolk looks up what is on air and exchanges your session for a
   profile token.
2. A stream handshake with NLZiet returns a signed manifest address and a
   licence address.
3. TVtolk fetches the manifest and adds one `<BaseURL>` that points at itself,
   so the player fetches segments through TVtolk. The manifest is otherwise
   untouched.
4. The player's own Widevine module sends its licence request to TVtolk, which
   passes it to NLZiet's licence server unchanged and returns the answer.

A handshake is reused for 30 minutes, so a player polling the manifest every
few seconds does not start a new stream each time. Films, series and catch-up
take the same path with an on-demand handshake.

**Nothing is decrypted.** There is no key handling in this code base: the
player holds the Widevine module, and TVtolk only passes bytes along.

The code follows a ports-and-adapters layout with enforced layering; see
[docs/architecture.md](docs/architecture.md).

## Security and privacy

- **Keep it on your own network or tailnet.** Never expose the port to the
  internet. Tailscale Serve stays inside your tailnet; Funnel is not used.
- **Set a login** on the start page. It protects the Xtream API and the settings
  screen. The M3U playlist, the guide and the stream addresses stay reachable
  for everyone on your network, because many M3U apps cannot send a login.
- **No password on disk.** Linking uses NLZiet's device code; TVtolk keeps a
  refresh token in an owner-only file (`0600`) and the Xtream login as a PBKDF2
  hash.
- **The QR code is made locally**, not by an online service: the code approves a
  login and should not leave your home.
- The request log masks Xtream usernames and passwords in addresses.

## Is this okay for NLZiet?

We think it should be, for these reasons:

- **You pay for it.** It uses your own account and plays only what your
  subscription includes.
- **The DRM stays intact.** Every licence comes from NLZiet's own licence
  server, so NLZiet still decides who may watch, on how many screens and in
  which quality.
- **It stays at home.** No public sharing, no extra accounts, no streams for
  other households.
- **It asks NLZiet for less.** About 110 API calls a day for the sync; browsing
  in your apps reads the local copy.
- **It only translates.** It makes the same calls as the NLZiet web app and adds
  no content.

This is our reading, not legal advice, and NLZiet has not endorsed it. If NLZiet
asks to change or stop something, this project will follow that.

**Use at your own risk.** NLZiet can limit or block any account at its own
discretion. If that happens to yours, the author is not responsible. TVtolk is
not affiliated with NLZiet.

## Limits

- One NLZiet profile per TVtolk (`NLZIET_PROFILE`), because streams are
  profile-scoped.
- Your NLZiet plan's limit on simultaneous streams still applies. Players on the
  same channel share one stream.
- Linking can be revoked from your NLZiet device list; link again with the code.
- A desktop browser gets Widevine L3 (software), and NLZiet may limit its
  quality. Android TV devices often have L1.
- Catch-up only reaches days whose guide TVtolk has stored, and always starts at
  the beginning of the programme.
- Apple devices are not supported yet (FairPlay).

## Development

```
python -m unittest discover -s tvtolk/tests -t .
```

- About 250 tests, standard-library `unittest`, no network and no ffmpeg
  needed. Services are tested with plain fakes of their ports, the HTTP adapters
  against a real local HTTP server, and `test_architecture.py` fails if an import
  breaks the layering.
- CI ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs ruff, a
  JavaScript syntax check and the tests on Python 3.12 and 3.13, and fails below
  85 % coverage.
- The page is plain HTML, CSS and JavaScript in `tvtolk/web/static/`.
- `python -m tvtolk.tools.m3u_player --check` checks a running playlist.

| Folder | Holds |
| --- | --- |
| `tvtolk/domain/` | models and errors |
| `tvtolk/ports.py` | the interfaces to the outside world |
| `tvtolk/services/` | the rules: session, playback, guide, catalogue, catch-up, settings |
| `tvtolk/adapters/` | NLZiet API, CDN relay, channel list, token file, SQLite |
| `tvtolk/web/` | HTTP routes, M3U/Xtream/XMLTV output, the page, the pairing card |
| `tvtolk/app.py` | wires it all together |

More in [docs/architecture.md](docs/architecture.md), including where new
features go.

## Licence

[MIT](LICENSE). The software comes as-is, without any warranty.
