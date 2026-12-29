"""The two things a human opens: a browser player and an M3U.

Nothing here is a service: it is HTML and text, generated from the catalogue.
It has to know three URLs per channel (manifest, licence, segment base) and no
more, which is why it lives in `web` and not in a service layer.

Why Shaka: it is the reference EME/DASH player in a browser, so a Widevine
failure reports a readable error instead of a black rectangle. It is loaded
from a CDN because bundling a 400 KB player into a stdlib-only daemon would be
the only dependency in the project; the page says so when the CDN is
unreachable.

Why the M3U carries `#KODIPROP` lines: Kodi's `inputstream.adaptive` needs to
be told the stream is DASH-with-Widevine *before* it opens the URL, and it
cannot infer the licence endpoint from the manifest, because that endpoint is
ours.
"""

from __future__ import annotations

from ..domain.models import Channel

# One placeholder, replaced with the initial channel id. Kept as a plain
# string rather than a template engine: the page has no other variables, and
# a format string would collide with every `{` in the JavaScript.
PLAYER_PAGE = """<!doctype html>
<html lang="nl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#0b0d10">
<title>NLZiet · nlzietd</title>
<style>
  :root {
    color-scheme: dark;
    --bg: #0b0d10; --panel: #12161c; --panel-2: #171c24; --line: #232a34;
    --text: #e8eaed; --muted: #9aa4b2; --faint: #6f7885;
    --accent: #ff6a3d; --accent-2: #ffb547; --ok: #5ad08a; --err: #ff8f8f;
    --radius: 14px;
  }
  * { box-sizing: border-box; }
  html, body { height: 100%; }
  body { margin: 0; font: 15px/1.45 Inter, system-ui, -apple-system, "Segoe UI", sans-serif;
         background: radial-gradient(1200px 600px at 10% -10%, #1a1f29 0%, var(--bg) 55%) fixed;
         color: var(--text); }
  a { color: #8ab4f8; }

  /* -- top bar ---------------------------------------------------------- */
  header { display: flex; align-items: center; gap: 1rem; padding: .9rem 1.25rem;
           border-bottom: 1px solid var(--line); background: rgba(11,13,16,.7);
           backdrop-filter: blur(10px); position: sticky; top: 0; z-index: 5; }
  .brand { display: flex; align-items: center; gap: .6rem; font-weight: 700; letter-spacing: .01em; }
  .mark { width: 30px; height: 30px; border-radius: 9px; display: grid; place-items: center;
          background: linear-gradient(135deg, var(--accent), var(--accent-2)); color: #160b05;
          font-weight: 800; font-size: .9rem; box-shadow: 0 6px 20px -8px var(--accent); }
  .brand small { font-weight: 500; color: var(--faint); margin-left: .15rem; }
  .spacer { flex: 1; }
  .pill { display: inline-flex; align-items: center; gap: .45rem; font-size: .8rem; color: var(--muted);
          border: 1px solid var(--line); border-radius: 999px; padding: .3rem .7rem; background: var(--panel); }
  .dot { width: 8px; height: 8px; border-radius: 50%; background: var(--faint); }
  .dot.live { background: var(--ok); box-shadow: 0 0 0 3px rgba(90,208,138,.18); }
  .dot.warn { background: var(--accent-2); }
  .lang { background: var(--panel); color: var(--muted); border: 1px solid var(--line); border-radius: 999px;
          font: 600 .75rem inherit; padding: .25rem .55rem; margin-right: .4rem; cursor: pointer; }
  .lang:hover { color: var(--text); }
  header nav a { color: var(--muted); text-decoration: none; font-size: .88rem; padding: .35rem .6rem; border-radius: 8px; }
  header nav a:hover { color: var(--text); background: var(--panel-2); }

  /* -- layout ------------------------------------------------------------ */
  main { display: grid; grid-template-columns: minmax(0, 1fr) 400px; gap: 1.5rem;
         padding: 1.25rem; max-width: 1600px; margin: 0 auto; }
  @media (max-width: 980px) { main { grid-template-columns: 1fr; } }

  .stage { min-width: 0; }
  .screen { position: relative; aspect-ratio: 16 / 9; background: #000; border-radius: var(--radius);
            overflow: hidden; box-shadow: 0 30px 60px -30px rgba(0,0,0,.8), 0 0 0 1px var(--line); }
  video { width: 100%; height: 100%; display: block; background: #000; }
  .nowbar { display: flex; gap: 1rem; align-items: center; margin-top: .9rem; }
  .nowbar img { width: 56px; height: 56px; object-fit: contain; border-radius: 12px; background: var(--panel-2);
                padding: 8px; border: 1px solid var(--line); }
  .nowbar .meta { min-width: 0; flex: 1; }
  .nowbar h2 { margin: 0; font-size: 1.15rem; font-weight: 650; }
  .nowbar .prog { color: var(--muted); font-size: .92rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .nowbar .next { color: var(--faint); font-size: .82rem; }
  .bar { height: 4px; border-radius: 4px; background: var(--line); overflow: hidden; margin-top: .45rem; }
  .bar > i { display: block; height: 100%; width: 0; background: linear-gradient(90deg, var(--accent), var(--accent-2)); }
  #status { margin: .75rem 0 0; color: var(--faint); font-size: .82rem; white-space: pre-wrap; }
  #status.error { color: var(--err); }

  /* -- channel list -------------------------------------------------------- */
  aside { background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius);
          display: flex; flex-direction: column; min-height: 0; max-height: calc(100vh - 6.5rem);
          position: sticky; top: 5rem; }
  @media (max-width: 980px) { aside { max-height: none; position: static; } }
  .search { padding: .8rem; border-bottom: 1px solid var(--line); }
  .search input { width: 100%; background: var(--panel-2); color: var(--text); border: 1px solid var(--line);
                  border-radius: 10px; padding: .55rem .75rem; font: inherit; outline: none; }
  .search input:focus { border-color: #3a4554; }
  #channels { list-style: none; margin: 0; padding: .35rem; overflow-y: auto; }
  #channels li { display: grid; grid-template-columns: 26px 44px minmax(0, 1fr); gap: .65rem; align-items: center;
                 padding: .5rem .55rem; border-radius: 10px; cursor: pointer; }
  #channels li:hover { background: var(--panel-2); }
  #channels li[aria-selected="true"] { background: linear-gradient(90deg, rgba(255,106,61,.16), rgba(255,106,61,.04));
                                       box-shadow: inset 2px 0 0 var(--accent); }
  #channels .num { color: var(--faint); font-size: .78rem; text-align: right; font-variant-numeric: tabular-nums; }
  #channels img { width: 44px; height: 30px; object-fit: contain; }
  #channels .name { font-weight: 600; font-size: .9rem; }
  #channels .title { color: var(--muted); font-size: .8rem; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  #channels .bar { height: 3px; margin-top: .3rem; }
  .empty { color: var(--faint); padding: 1rem; font-size: .85rem; }

  /* -- guide (left) and demo (right) ------------------------------------- */
  .guide { min-width: 0; display: grid; gap: 1rem; align-content: start; }
  .hello h2 { margin: .25rem 0 .3rem; font-size: 1.45rem; }
  .hello p { margin: 0; color: var(--muted); }
  .step { background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); padding: 1.1rem 1.25rem; }
  .step h3 { margin: 0 0 .55rem; font-size: 1.05rem; display: flex; align-items: center; gap: .6rem; }
  .step h3 b { width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center; font-size: .8rem;
               background: linear-gradient(135deg, var(--accent), var(--accent-2)); color: #1a0d06; }
  .step > p { margin: 0 0 .6rem; color: var(--muted); font-size: .92rem; }
  .step strong { color: var(--text); }
  .step code { background: var(--panel-2); border: 1px solid var(--line); border-radius: 6px; padding: .05rem .35rem;
               font: .82rem ui-monospace, SFMono-Regular, Menlo, monospace; color: var(--text); }
  .checks { list-style: none; margin: 0 0 .6rem; padding: 0; display: grid; gap: .4rem; font-size: .9rem; color: var(--muted); }
  .checks li { padding-left: 1.6rem; position: relative; }
  .checks li::before { position: absolute; left: 0; top: 0; font-weight: 700; }
  .checks .yes::before { content: "✓"; color: var(--ok); }
  .checks .no::before { content: "✕"; color: var(--err); }
  .checks .maybe::before { content: "?"; color: var(--accent-2); }
  .addr { display: flex; gap: .5rem; margin: 0 0 .4rem; }
  .addr input { flex: 1; min-width: 0; background: var(--panel-2); color: var(--text); border: 1px solid var(--line);
                border-radius: 10px; padding: .55rem .7rem; font: .9rem ui-monospace, SFMono-Regular, Menlo, monospace; }
  #addrnote.warn { color: var(--accent-2); } #addrnote.ok { color: var(--ok); }
  .step .tip { margin: .45rem 0 0; }
  .step.links { margin-top: 0; }
  aside .demo { padding: .8rem .8rem 0; }
  aside .screen { border-radius: 10px; }
  aside .nowbar { margin-top: .6rem; gap: .65rem; }
  aside .nowbar img { width: 40px; height: 40px; padding: 5px; border-radius: 9px; }
  aside .nowbar h2 { font-size: .95rem; }
  aside .nowbar .prog { font-size: .82rem; }
  aside #status { margin: .4rem 0 .2rem; }
  aside .search { border-top: 1px solid var(--line); }
  aside { max-height: none; }
  aside #channels { max-height: 52vh; }
  .options { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .8rem; margin: .4rem 0 .2rem; }
  @media (max-width: 1100px) { .options { grid-template-columns: 1fr; } }
  .option { background: var(--panel-2); border: 1px solid var(--line); border-radius: 12px; padding: .95rem;
            display: grid; gap: .5rem; align-content: start; min-width: 0; }
  .option.recommended { border-color: #6b3a24; background: linear-gradient(180deg, rgba(255,106,61,.09), var(--panel-2));
                        box-shadow: 0 0 0 1px rgba(255,106,61,.15); }
  .option p { margin: 0; color: var(--muted); font-size: .88rem; }
  .option > span { color: var(--faint); font-size: .76rem; margin-top: -.2rem; }
  .opthead { display: flex; align-items: center; justify-content: space-between; gap: .5rem; }
  .badge { font-size: .7rem; font-weight: 700; text-transform: uppercase; letter-spacing: .04em; padding: .2rem .5rem;
           border-radius: 999px; background: linear-gradient(135deg, var(--accent), var(--accent-2)); color: #1a0d06; }
  .badge.quiet { background: var(--panel); color: var(--faint); border: 1px solid var(--line); }
  .mini { margin: .1rem 0 0; padding-left: 1.1rem; color: var(--muted); font-size: .84rem; display: grid; gap: .2rem; }
  .option .copyrow code { background: var(--panel); }
  .warnbox { border: 1px solid #6b5420; background: linear-gradient(180deg, rgba(255,181,71,.12), rgba(255,181,71,.03));
             border-radius: var(--radius); padding: .9rem 1.1rem; }
  .warnbox[hidden] { display: none; }
  .warnbox b { color: var(--accent-2); }
  .warnbox p { margin: .35rem 0 0; color: var(--muted); font-size: .9rem; }
  .warnbox strong { color: var(--text); }
  .warnbox code { background: var(--panel-2); border: 1px solid var(--line); border-radius: 6px; padding: .05rem .35rem;
                  font: .82rem ui-monospace, SFMono-Regular, Menlo, monospace; color: var(--text); }
  /* -- pairing card ------------------------------------------------------- */
  /* Read from a sofa: big code, big QR, three short steps. */
  #pairing { grid-column: 1 / -1; display: grid; place-items: center; padding: 2rem 0 3rem; }
  #pairing[hidden] { display: none; }
  .card { width: min(880px, 100%); background: var(--panel); border: 1px solid var(--line); border-radius: 22px;
          display: grid; grid-template-columns: 1fr auto; gap: 2rem; padding: 2rem 2.25rem;
          box-shadow: 0 40px 80px -40px rgba(0,0,0,.9); }
  @media (max-width: 760px) { .card { grid-template-columns: 1fr; text-align: center; } }
  .card h2 { margin: 0 0 .35rem; font-size: 1.5rem; }
  #pairhint { color: var(--muted); margin: 0 0 1.25rem; }
  .steps { list-style: none; margin: 0 0 1.5rem; padding: 0; display: grid; gap: .7rem; text-align: left; }
  .steps li { display: flex; gap: .75rem; align-items: flex-start; color: var(--muted); }
  .steps b { flex: none; width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center;
             background: var(--panel-2); border: 1px solid var(--line); color: var(--text); font-size: .8rem; }
  .steps strong { color: var(--text); font-weight: 600; }
  #paircode { display: flex; gap: .5rem; margin: 0 0 .4rem; }
  @media (max-width: 760px) { #paircode { justify-content: center; } }
  #paircode span { font: 700 2rem/1 ui-monospace, SFMono-Regular, Menlo, monospace; letter-spacing: .18em;
                   padding: .55rem .4rem .55rem .65rem; border-radius: 12px; background: var(--panel-2);
                   border: 1px solid var(--line); }
  .actions { display: flex; gap: .6rem; align-items: center; flex-wrap: wrap; margin-top: 1rem; }
  @media (max-width: 760px) { .actions { justify-content: center; } }
  .btn { display: inline-flex; align-items: center; gap: .4rem; border-radius: 10px; padding: .6rem 1rem;
         font: 600 .9rem/1 inherit; text-decoration: none; border: 1px solid var(--line); background: var(--panel-2);
         color: var(--text); cursor: pointer; }
  .btn.primary { background: linear-gradient(135deg, var(--accent), var(--accent-2)); color: #1a0d06; border: 0; }
  .btn[hidden] { display: none; }
  #pairstate { color: var(--faint); font-size: .85rem; display: inline-flex; align-items: center; gap: .45rem; }
  .spin { width: 12px; height: 12px; border-radius: 50%; border: 2px solid var(--line); border-top-color: var(--accent-2);
          animation: spin 1s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
  .qr { display: grid; place-items: center; gap: .6rem; }
  #qrbox { background: #fff; padding: 14px; border-radius: 18px; line-height: 0;
           box-shadow: 0 20px 50px -20px rgba(255,106,61,.45), 0 0 0 6px rgba(255,255,255,.04); }
  #qrbox[hidden] { display: none; }
  #qrbox img { width: 240px; height: 240px; }
  .qr small { color: var(--faint); font-size: .78rem; }
  #pairlink { color: var(--faint); font-size: .78rem; word-break: break-all; }
  /* -- connect your apps ------------------------------------------------ */
  .links { margin-top: 1.5rem; }
  .links h3 { margin: 0 0 .25rem; font-size: 1rem; }
  .links > p { margin: 0 0 .9rem; color: var(--muted); font-size: .88rem; }
  .linkgrid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: .75rem; }
  @media (max-width: 1200px) { .linkgrid { grid-template-columns: 1fr; } }
  .linkcard { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; padding: .85rem .95rem;
              display: grid; gap: .45rem; min-width: 0; }
  .linkcard b { font-size: .9rem; }
  .linkcard span { color: var(--faint); font-size: .78rem; }
  .copyrow { display: flex; gap: .4rem; min-width: 0; }
  .copyrow code { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
                  background: var(--panel-2); border: 1px solid var(--line); border-radius: 8px;
                  padding: .45rem .55rem; font: .8rem ui-monospace, SFMono-Regular, Menlo, monospace; color: var(--text); }
  .copyrow button { border-radius: 8px; border: 1px solid var(--line); background: var(--panel-2); color: var(--text);
                    font: 600 .8rem inherit; padding: 0 .7rem; cursor: pointer; }
  .copyrow button.done { color: var(--ok); }
  .links .more { display: inline-block; margin-top: .8rem; font-size: .85rem; }
  .easy { list-style: none; margin: 0 0 1rem; padding: 0; display: grid; gap: .65rem; }
  .easy li { display: flex; gap: .75rem; align-items: flex-start; color: var(--muted); font-size: .92rem; }
  .easy b { flex: none; width: 26px; height: 26px; border-radius: 50%; display: grid; place-items: center;
            background: linear-gradient(135deg, var(--accent), var(--accent-2)); color: #1a0d06; font-size: .8rem; }
  .easy strong { color: var(--text); }
  .easy code { background: var(--panel-2); border: 1px solid var(--line); border-radius: 6px; padding: .05rem .35rem;
               font: .85rem ui-monospace, SFMono-Regular, Menlo, monospace; color: var(--text); }
  .linkcard.hero { max-width: 560px; border-color: #3a2a22; background: linear-gradient(180deg, rgba(255,106,61,.07), var(--panel)); }
  .tip { color: var(--faint); font-size: .82rem; margin: .8rem 0 0; }
  .settings { margin-top: .8rem; max-width: 560px; }
  .settings summary { cursor: pointer; color: var(--muted); font-size: .88rem; }
  .settings[open] summary { color: var(--text); margin-bottom: .7rem; }
  .settings form { display: grid; gap: .6rem; background: var(--panel); border: 1px solid var(--line);
                   border-radius: 12px; padding: .9rem; }
  .settings label { display: grid; gap: .3rem; color: var(--muted); font-size: .82rem; }
  .settings label[hidden] { display: none; }
  .settings input { background: var(--panel-2); color: var(--text); border: 1px solid var(--line); border-radius: 8px;
                    padding: .5rem .6rem; font: inherit; }
  .formrow { display: flex; gap: .5rem; align-items: center; flex-wrap: wrap; }
  #loginmsg { font-size: .82rem; color: var(--faint); }
  #loginmsg.ok { color: var(--ok); } #loginmsg.err { color: var(--err); }
  .advanced { margin-top: 1rem; }
  .advanced summary { cursor: pointer; color: var(--muted); font-size: .88rem; margin-bottom: .75rem; }
  .advanced[open] summary { color: var(--text); }
  body.pairing main > .guide, body.pairing main > aside { display: none; }
</style>
</head>
<body>
<header>
  <div class="brand"><span class="mark">N</span>NLZiet <small>via nlzietd</small></div>
  <div class="spacer"></div>
  <span class="pill" id="sessionpill"><span class="dot" id="sessiondot"></span><span id="sessiontext">verbinden…</span></span>
  <nav><button class="lang" id="langtoggle" type="button">EN</button><a href="/setup" data-i18n="t0">Alle apps</a></nav>
</header>
<main>
  <section id="pairing" hidden>
    <div class="card">
      <div>
        <h2 data-i18n="t1">Koppel nlzietd aan NLZiet</h2>
        <p id="pairhint">koppelcode ophalen…</p>
        <ol class="steps">
          <li data-i18n="t2"><b>1</b><span>Scan de QR-code met je telefoon, of open <strong>id.nlziet.nl/device</strong>.</span></li>
          <li data-i18n="t3"><b>2</b><span>Log in met je <strong>NLZiet-account</strong>.</span></li>
          <li data-i18n="t4"><b>3</b><span>Vul deze code in en bevestig. Deze pagina gaat daarna vanzelf verder.</span></li>
        </ol>
        <p id="paircode" aria-live="polite"></p>
        <div class="actions">
          <a class="btn primary" id="pairopen" target="_blank" rel="noreferrer" hidden>Open id.nlziet.nl</a>
          <button class="btn" id="pairretry" hidden data-i18n="t5">Opnieuw proberen</button>
          <span id="pairstate"></span>
        </div>
      </div>
      <div class="qr">
        <div id="qrbox" hidden><img id="qrimg" alt="QR-code met de koppelcode" width="240" height="240"></div>
        <small data-i18n="t6">scan met de camera van je telefoon</small>
        <a id="pairlink" target="_blank" rel="noreferrer"></a>
      </div>
    </div>
  </section>

  <div class="guide">
    <div class="warnbox" id="httpwarn" hidden>
      <b data-i18n="t7">Deze pagina is niet beveiligd (http)</b>
      <p data-i18n="t8">Je opent nlzietd via <code id="httpseen"></code>. Kijken in de browser werkt daardoor niet: browsers spelen Widevine alleen af via <strong>https</strong>. Tv-apps zoals OpenTV en Kodi werken wel gewoon. Wil je ook in de browser kijken? Open deze pagina via een https-adres, bijvoorbeeld je Tailscale-adres (zie stap 2).</p>
    </div>
    <section class="hello">
      <h2 data-i18n="t9">Gelukt, NLZiet is gekoppeld</h2>
      <p data-i18n="t10">Rechts speelt een voorbeeld zonder geluid. Hieronder zet je in drie stappen je eigen tv-app of speler op.</p>
    </section>

    <section class="step">
      <h3 data-i18n="t11"><b>1</b>Kan je apparaat het afspelen?</h3>
      <p data-i18n="t12">NLZiet gebruikt <strong>Widevine</strong>-beveiliging; je apparaat moet dat ondersteunen.</p>
      <ul class="checks">
        <li class="yes" data-i18n="t13"><strong>Android TV / Google TV</strong> en <strong>Chrome, Edge of Firefox</strong> (via https)</li>
        <li class="no" data-i18n="t14"><strong>iPhone, iPad, Apple TV en Safari:</strong> nog niet. Apple gebruikt FairPlay in plaats van Widevine. Op een Mac werkt Chrome wel.</li>
      </ul>
    </section>

    <section class="step">
      <h3 data-i18n="t16"><b>2</b>Klopt het adres van deze server?</h3>
      <p data-i18n="t17">Dit is het adres dat je straks in je app invult. Je tv of telefoon moet het kunnen bereiken.</p>
      <form id="addrform" class="addr">
        <input id="addr" name="addr" inputmode="url" autocapitalize="off" spellcheck="false" aria-label="Adres van deze server">
        <button class="btn primary" type="submit" data-i18n="t18">Opslaan</button>
      </form>
      <p id="addrnote" class="tip"></p>
      <p class="tip" data-i18n="t19"><strong>Gebruik je Tailscale?</strong> Vul dan je Tailscale-adres in, bijvoorbeeld <code>https://nlziet.jouw-netwerk.ts.net</code>. Dat werkt overal waar Tailscale aanstaat, en het is meteen https.</p>
      <p class="tip" data-i18n="t20"><strong>Waarom https?</strong> Kijken in de browser kan alleen via een https-adres (of op de server zelf via <code>localhost</code>). Tv-apps zoals OpenTV en Kodi werken ook met een gewoon http-adres.</p>
      <details class="advanced">
        <summary data-i18n="t21">Geen Tailscale? Andere mogelijkheden</summary>
        <ul class="checks">
          <li class="yes" data-i18n="t22"><strong>Alleen tv kijken, thuis:</strong> het thuisnetwerk-adres is genoeg, bijvoorbeeld <code>http://192.168.1.20:8099</code>. Geef de server een vast IP in je router, anders klopt het adres na een herstart niet meer.</li>
          <li class="yes" data-i18n="t23"><strong>Een andere VPN</strong> (ZeroTier, NetBird, Headscale of je eigen WireGuard): werkt ook buiten de deur. Https krijg je daar niet altijd vanzelf.</li>
          <li class="yes" data-i18n="t24"><strong>Eigen domein met een reverse proxy</strong> (Caddy of Traefik met Let’s Encrypt): een https-adres zoals <code>https://tv.thuis.jouwdomein.nl</code>, bereikbaar binnen je netwerk of VPN.</li>
          <li class="no" data-i18n="t25"><strong>Niet doen: openzetten op internet</strong> (port forwarding, Cloudflare Tunnel). Dan staat je NLZiet-account voor iedereen open, en delen buiten je huishouden mag niet volgens NLZiet.</li>
        </ul>
        <p class="tip" data-i18n="t26">Pas het adres hierboven aan als je de pagina via <code>localhost</code> of een ander adres opende dan je apps gebruiken, als je later Tailscale of een eigen domein instelt, of als het IP-adres van de server is veranderd.</p>
      </details>
    </section>

    <section class="step links" aria-label="Kijken in je eigen app">
      <h3 data-i18n="t27"><b>3</b>Zet je app op</h3>
      <p data-i18n="t28"><strong>Installeer een app.</strong> Op een Android/Google TV: <em>OpenTV</em> uit de Play Store. Op de computer: <em>IPTVnator</em> (zet bij instellingen de speler op ‘HTML5 Player’). Kies daarna in de app ‘bron toevoegen’ en een van deze twee:</p>
      <div class="options">
        <div class="option recommended">
          <div class="opthead"><b data-i18n="t29">Xtream-inlog</b><span class="badge" data-i18n="t30">aanbevolen</span></div>
          <p data-i18n="t31">Eén inlog voor alles: <strong>live tv, films, series en de gids</strong>, met posters en afleveringen.</p>
          <div class="copyrow"><code data-link="xtream"></code><button data-copy="xtream" data-i18n="cp">Kopieer</button></div>
          <span id="logincard">gebruikersnaam: nlziet · wachtwoord: nlziet (het maakt niet uit wat je invult)</span>
          <span id="porthint"></span>
          <ol class="mini">
            <li data-i18n="t32">Kies ‘Xtream’ of ‘Xtream Codes’.</li>
            <li data-i18n="t33">Server: het adres hierboven.</li>
            <li id="loginhint">Gebruikersnaam en wachtwoord: allebei <code>nlziet</code>.</li>
          </ol>
        </div>
        <div class="option">
          <div class="opthead"><b>Playlist (M3U)</b><span class="badge quiet" data-i18n="t34">alternatief</span></div>
          <p data-i18n="t35">Alleen <strong>live tv</strong>, met de gids als tweede link. Kies dit als je app geen Xtream kent, of als live tv via Xtream niet afspeelt (OpenTV bijvoorbeeld). Je kunt het ook náást Xtream gebruiken.</p>
          <div class="copyrow"><code data-link="m3u"></code><button data-copy="m3u" data-i18n="cp">Kopieer</button></div>
          <span data-i18n="t36">playlist voor Kodi, OpenTV en OTT Navigator</span>
          <div class="copyrow"><code data-link="epg"></code><button data-copy="epg" data-i18n="cp">Kopieer</button></div>
          <span data-i18n="t37">gids (XMLTV): vandaag tot in de nacht</span>
        </div>
      </div>
      <details class="settings" id="loginsettings">
        <summary data-i18n="t38">Inlog instellen of wijzigen</summary>
        <form id="loginform" autocomplete="off">
          <label><span data-i18n="lGebruikersnaam">Gebruikersnaam </span><input name="username" required maxlength="64" autocapitalize="off" spellcheck="false"></label>
          <label><span data-i18n="lNieuw">Nieuw wachtwoord </span><input name="password" type="password" required minlength="6" autocomplete="new-password"></label>
          <label id="currentrow" hidden><span data-i18n="lHuidig">Huidig wachtwoord </span><input name="current" type="password" autocomplete="current-password"></label>
          <div class="formrow">
            <button class="btn primary" type="submit" data-i18n="t18">Opslaan</button>
            <button class="btn" type="button" id="loginclear" hidden data-i18n="t39">Inlog uitzetten</button>
            <span id="loginmsg"></span>
          </div>
          <p class="tip" data-i18n="t40">Na het wijzigen moet je het nieuwe wachtwoord ook in je apps invullen. Zonder ingestelde inlog werkt elke naam en elk wachtwoord.</p>
        </form>
      </details>
      <a class="more" href="/setup" data-i18n="t41">Welke apps werken, en waarom →</a>
    </section>
  </div>

  <aside>
    <div class="demo">
      <div class="screen"><video id="video" controls autoplay muted playsinline></video></div>
      <div class="nowbar">
        <img id="nowlogo" alt="" hidden>
        <div class="meta">
          <h2 id="nowname">&nbsp;</h2>
          <div class="prog" id="nowtitle"></div>
          <div class="bar"><i id="nowbar"></i></div>
          <div class="next" id="nownext"></div>
        </div>
      </div>
      <p id="status">laden…</p>
    </div>
    <div class="search"><input id="filter" type="search" placeholder="Zoek een zender…" aria-label="Zoek een zender"></div>
    <ul id="channels" role="listbox" aria-label="Zenders"><li class="empty" data-i18n="t42">zenders laden…</li></ul>
  </aside>
</main>
<script src="https://cdn.jsdelivr.net/npm/shaka-player@4/dist/shaka-player.compiled.js"></script>
<script>
// -- language -----------------------------------------------------------------
// Dutch when the system language is Dutch, English otherwise; the NL/EN
// button overrides it and the choice is remembered in this browser.
const EN = {
"t0": "All apps", "cp": "Copy",
"t1": "Link nlzietd to NLZiet",
"t2": "<b>1</b><span>Scan the QR code with your phone, or open <strong>id.nlziet.nl/device</strong>.</span>",
"t3": "<b>2</b><span>Sign in with your <strong>NLZiet account</strong>.</span>",
"t4": "<b>3</b><span>Enter this code and confirm. This page continues by itself.</span>",
"t5": "Try again",
"t6": "scan with your phone camera",
"t7": "This page is not secure (http)",
"t8": "You opened nlzietd via <code id=\\"httpseen\\"></code>. Watching in the browser does not work then: browsers only play Widevine over <strong>https</strong>. TV apps such as OpenTV and Kodi work fine. Want to watch in the browser too? Open this page via an https address, for example your Tailscale address (see step 2).",
"t9": "Done, NLZiet is linked",
"t10": "A muted preview plays on the right. Below, set up your own TV app or player in three steps.",
"t11": "<b>1</b>Can your device play it?",
"t12": "NLZiet uses <strong>Widevine</strong> protection; your device has to support it.",
"t13": "<strong>Android TV / Google TV</strong> and <strong>Chrome, Edge or Firefox</strong> (over https)",
"t14": "<strong>iPhone, iPad, Apple TV and Safari:</strong> not yet. Apple uses FairPlay instead of Widevine. On a Mac, Chrome does work.",
"t16": "<b>2</b>Is this server address right?",
"t17": "This is the address you will enter in your app. Your TV or phone has to be able to reach it.",
"t18": "Save",
"t19": "<strong>Using Tailscale?</strong> Enter your Tailscale address, for example <code>https://nlziet.your-network.ts.net</code>. It works wherever Tailscale is on, and it is https right away.",
"t20": "<strong>Why https?</strong> Watching in a browser only works over an https address (or on the server itself via <code>localhost</code>). TV apps such as OpenTV and Kodi also work with a plain http address.",
"t21": "No Tailscale? Other options",
"t22": "<strong>Only TV apps, at home:</strong> the home network address is enough, for example <code>http://192.168.1.20:8099</code>. Give the server a fixed IP in your router, or the address may change after a restart.",
"t23": "<strong>Another VPN</strong> (ZeroTier, NetBird, Headscale or your own WireGuard): works away from home too. You do not always get https with it.",
"t24": "<strong>Your own domain with a reverse proxy</strong> (Caddy or Traefik with Let’s Encrypt): an https address such as <code>https://tv.home.yourdomain.com</code>, reachable inside your network or VPN.",
"t25": "<strong>Do not: open it to the internet</strong> (port forwarding, Cloudflare Tunnel). Your NLZiet account is then open to anyone, and NLZiet does not allow sharing outside your household.",
"t26": "Change the address above if you opened this page via <code>localhost</code> or another address than your apps use, if you set up Tailscale or a domain later, or if the server’s IP address changed.",
"t27": "<b>3</b>Set up your app",
"t28": "<strong>Install an app.</strong> On an Android/Google TV: <em>OpenTV</em> from the Play Store. On a computer: <em>IPTVnator</em> (set the player to ‘HTML5 Player’ in its settings). Then choose ‘add source’ in the app and one of these two:",
"t29": "Xtream login",
"t30": "recommended",
"t31": "One login for everything: <strong>live TV, films, series and the guide</strong>, with posters and episodes.",
"t32": "Choose ‘Xtream’ or ‘Xtream Codes’.",
"t33": "Server: the address above.",
"t34": "alternative",
"t35": "Only <strong>live TV</strong>, with the guide as a second link. Pick this if your app has no Xtream, or if live TV does not play through Xtream (OpenTV, for example). You can also use it next to Xtream.",
"t36": "playlist for Kodi, OpenTV and OTT Navigator",
"t37": "guide (XMLTV): today, into the night",
"t38": "Set or change the login",
"t39": "Turn login off",
"t40": "After a change, enter the new password in your apps too. Without a login set, any name and password work.",
"t41": "Which apps work, and why →",
"t42": "loading channels…",
"lGebruikersnaam": "Username ",
"lNieuw": "New password ",
"lHuidig": "Current password "
};
const LANG = (() => {
  const asked = new URLSearchParams(location.search).get('lang');
  if (asked === 'nl' || asked === 'en') localStorage.setItem('nlzietd-lang', asked);
  const saved = localStorage.getItem('nlzietd-lang');
  if (saved === 'nl' || saved === 'en') return saved;
  return (navigator.languages || [navigator.language || '']).some((l) => String(l).toLowerCase().startsWith('nl')) ? 'nl' : 'en';
})();
const t = (nl, en) => (LANG === 'en' ? en : nl);
document.documentElement.lang = LANG;
if (LANG === 'en') {
  for (const el of document.querySelectorAll('[data-i18n]')) if (EN[el.dataset.i18n]) el.innerHTML = EN[el.dataset.i18n];
  document.getElementById('filter').placeholder = 'Search a channel…';
  document.getElementById('qrimg').alt = 'QR code with the pairing code';
}
document.getElementById('langtoggle').textContent = LANG === 'en' ? 'NL' : 'EN';
document.getElementById('langtoggle').addEventListener('click', () => {
  localStorage.setItem('nlzietd-lang', LANG === 'en' ? 'nl' : 'en');
  location.reload();
});

// The page is served from the same origin as the manifest, so every URL is
// built from location.origin. That is what makes it work unchanged on
// localhost, a LAN address and a tailnet name.
const origin = location.origin;
const video = document.getElementById('video');
const statusEl = document.getElementById('status');

function say(text, isError) {
  statusEl.textContent = text;
  statusEl.classList.toggle('error', !!isError);
}

function setSession(state, text) {
  document.getElementById('sessiondot').className = 'dot ' + state;
  document.getElementById('sessiontext').textContent = text;
}

// EME - the browser API behind Widevine - only exists in a secure context:
// https, or http on localhost. Chrome and Edge therefore leave
// navigator.requestMediaKeySystemAccess undefined on a plain http page served
// from a LAN or tailnet address, and Shaka can only say MISSING_EME_SUPPORT
// (6020). Checking here first means the page names the actual problem instead
// of quoting a DRM error code at someone standing in their living room.
const emeAvailable = typeof navigator.requestMediaKeySystemAccess === 'function';

// The codes worth translating. Everything else falls through to Shaka's own
// message, which is at least in English rather than a number.
const DRM_HINTS = {
  6001: t('deze browser heeft geen Widevine, of staat het niet toe op deze pagina', 'this browser has no Widevine, or does not allow it on this page'),
  6002: t('de browser kon de CDM niet starten', 'the browser could not start the CDM'),
  6007: t('de licentieserver wees het verzoek af', 'the licence server refused the request'),
  6008: t('het antwoord van de licentieserver werd geweigerd', 'the licence server answer was rejected'),
  6020: t('Widevine werkt alleen via https of http://localhost', 'Widevine only works over https or http://localhost'),
};

function describe(detail) {
  const code = detail && detail.code;
  const hint = DRM_HINTS[code];
  if (hint) return t('afspelen mislukt: ', 'playback failed: ') + hint + ' (code ' + code + ')';
  return t('afspelen mislukt: ', 'playback failed: ') + ((detail && detail.message) || detail);
}

// A dead session looks like a network failure to Shaka, which is unhelpful.
// The daemon knows better: /api/status says whether there is still a session
// to use. Ask it, and when there is not, ask for a code instead of pointing at
// a config file - the person reading this is holding a remote, not a shell.
let recovering = false;

async function explainFailure(detail) {
  try {
    const session = (await (await fetch(origin + '/api/status')).json()).session || {};
    if (session.paired === false) {
      if (!recovering && !pairingPromise) {
        recovering = true;
        waitForPairing().then((ok) => {
          recovering = false;
          // A reload is the shortest path back to a clean player: the channel
          // list, the profile token and the handshake are all one pairing
          // away from being wrong.
          if (ok) location.reload();
        });
      }
      return t('de koppeling met NLZiet is verlopen. Koppel opnieuw; daarna herlaadt de pagina.', 'the link with NLZiet has expired. Link again; the page reloads afterwards.');
    }
  } catch (err) {
    // The daemon is unreachable; the original error says more than this.
  }
  return describe(detail);
}

// -- pairing ---------------------------------------------------------------
// When there is no session, the page asks the daemon for a code and shows it,
// the way a TV does. Everything below is presentation; the state machine is
// server-side (`PairingService`), and this page only reads it.
const pairingEl = document.getElementById('pairing');
const qrBox = document.getElementById('qrbox');
const qrImg = document.getElementById('qrimg');
const codeEl = document.getElementById('paircode');
const linkEl = document.getElementById('pairlink');
const openEl = document.getElementById('pairopen');
const hintEl = document.getElementById('pairhint');
const stateEl = document.getElementById('pairstate');
const retryEl = document.getElementById('pairretry');

let retryClick = null;
retryEl.addEventListener('click', () => {
  const resolve = retryClick;
  retryClick = null;
  if (resolve) resolve();
});

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function sessionState() {
  return (await (await fetch(origin + '/api/status')).json()).session || {};
}

async function pairRequest(method) {
  const response = await fetch(origin + '/api/pair', { method });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || String(response.status));
  return body;
}

function showPairing() {
  pairingEl.hidden = false;
  document.body.classList.add('pairing');
  setSession('warn', t('niet gekoppeld', 'not linked'));
  say('');
}

function hidePairing() {
  pairingEl.hidden = true;
  document.body.classList.remove('pairing');
}

// "7M2GCT" reads better as "7M2 GCT" from across a room.
function renderCode(code) {
  codeEl.replaceChildren(...[code.slice(0, 3), code.slice(3)].filter(Boolean).map((part) => {
    const span = document.createElement('span');
    span.textContent = part;
    return span;
  }));
}

let countdown = null;
function renderCountdown(seconds) {
  clearInterval(countdown);
  const until = Date.now() + seconds * 1000;
  const tick = () => {
    const left = Math.max(0, Math.round((until - Date.now()) / 1000));
    stateEl.innerHTML = '<span class="spin"></span>' + t('wachten op bevestiging · nog ', 'waiting for confirmation · ')
      + Math.floor(left / 60) + ':' + String(left % 60).padStart(2, '0');
  };
  tick();
  countdown = setInterval(tick, 1000);
}

function renderPairing(view) {
  retryEl.hidden = true;
  if (view.state === 'pending' && view.code) {
    renderCode(view.code);
    linkEl.href = openEl.href = view.url;
    linkEl.textContent = view.url.replace('https://', '').replace('http://', '');
    openEl.hidden = false;
    // The image comes from the daemon, not from a client-side QR library: the
    // page works without a CDN, and the code is the daemon's own.
    const src = origin + '/pair/qr.svg?code=' + encodeURIComponent(view.code);
    if (qrImg.getAttribute('src') !== src) qrImg.src = src;
    qrBox.hidden = false;
    hintEl.textContent = t('Eén keer koppelen; daarna vernieuwt nlzietd de sessie zelf.', 'Link once; after that nlzietd renews the session by itself.');
    renderCountdown(view.expires_in || 0);
  } else if (view.state === 'paired') {
    clearInterval(countdown);
    hintEl.textContent = t('Gekoppeld! De zenders worden geladen…', 'Linked! Loading the channels…');
    stateEl.textContent = '';
  } else if (view.state === 'expired') {
    clearInterval(countdown);
    hintEl.textContent = t('De code is verlopen, er komt zo een nieuwe…', 'The code expired, a new one is coming…');
    stateEl.textContent = '';
  } else if (view.state === 'failed') {
    clearInterval(countdown);
    hintEl.textContent = t('Koppelen is niet gelukt.', 'Linking did not work.');
    stateEl.textContent = view.detail || '';
    retryEl.hidden = false;
  } else {
    hintEl.textContent = t('koppelcode ophalen…', 'getting a pairing code…');
  }
}

let pairingPromise = null;

function waitForPairing() {
  // One pairing at a time: the daemon allows exactly one live code, and two
  // callers would fight over which one is on screen.
  if (pairingPromise) return pairingPromise;
  pairingPromise = runPairing().then(
    (ok) => { pairingPromise = null; return ok; },
    (err) => {
      pairingPromise = null;
      hintEl.textContent = t('koppelen mislukt: ', 'linking failed: ') + err.message;
      return false;
    },
  );
  return pairingPromise;
}

async function runPairing() {
  showPairing();
  let view = await pairRequest('POST');
  while (true) {
    renderPairing(view);
    if (view.state === 'paired') {
      // Tokens were saved and the session cache invalidated before the state
      // changed, so this read is confirmation rather than hope.
      const session = await sessionState().catch(() => ({}));
      if (session.paired) {
        hidePairing();
        return true;
      }
    } else if (view.state === 'expired') {
      await sleep(1000);
      view = await pairRequest('POST').catch(() => view);
      continue;
    } else if (view.state === 'failed') {
      // Wait for a click instead of retrying on its own: a failure that
      // repeats unattended is a daemon hammering the identity server.
      await new Promise((resolve) => { retryClick = resolve; });
      view = await pairRequest('POST').catch(() => view);
      continue;
    }
    await sleep(2500);
    view = await pairRequest('GET').catch(() => view);
  }
}

async function boot() {
  if (!window.shaka) {
    say(t('Shaka Player kon niet worden geladen (cdn.jsdelivr.net onbereikbaar).', 'Shaka Player could not be loaded (cdn.jsdelivr.net unreachable).'), true);
    return;
  }
  if (!emeAvailable) {
    // No Widevine on this page (plain http): the guide and the channel list
    // still work, only playback does not - the banner above explains why.
    say(location.protocol === 'https:' ? t('Deze browser heeft geen Widevine.', 'This browser has no Widevine.') : t('Afspelen kan hier niet via http; zie de melding links.', 'Playback is not possible over http; see the notice on the left.'), true);
    try { if ((await sessionState()).paired) setSession('live', t('gekoppeld', 'linked')); } catch (err) { /* daemon gone */ }
    start(false);
    return;
  }
  shaka.polyfill.installAll();
  if (!shaka.Player.isBrowserSupported()) {
    say(t('Deze browser kan geen DASH/Widevine afspelen.', 'This browser cannot play DASH/Widevine.'), true);
    return;
  }
  try {
    if (!(await sessionState()).paired) {
      // Not being logged in is a state, not an error: a fresh install looks
      // exactly like this, and the page can get out of it by itself.
      if (!await waitForPairing()) return;
    }
  } catch (err) {
    // /api/status is unreachable; let the player try and report the real thing.
  }
  setSession('live', t('gekoppeld', 'linked'));
  start();
}

// -- guide ("now" and "next") ------------------------------------------------
// From /api/now, which reads the daemon's stored guide: refreshing it every
// minute costs NLZiet nothing.
let guide = {};
const clock = (iso) => new Date(iso).toLocaleTimeString(LANG === 'en' ? 'en-GB' : 'nl-NL', { hour: '2-digit', minute: '2-digit' });
function progress(item) {
  if (!item) return 0;
  const start = Date.parse(item.start), end = Date.parse(item.end);
  return Math.min(100, Math.max(0, ((Date.now() - start) / (end - start)) * 100));
}
async function refreshGuide() {
  try { guide = await (await fetch(origin + '/api/now')).json(); } catch (err) { /* keep the last one */ }
}

async function start(canPlay = true) {
  const player = canPlay ? new shaka.Player() : null;
  if (player) {
    await player.attach(video);
    player.addEventListener('error', async (event) => {
      // detail.code is the only thing that says *why* (manifest, DRM, network).
      say(await explainFailure(event.detail), true);
    });
  }

  let channels = [];
  try {
    const response = await fetch(origin + '/api/channels');
    const body = await response.json();
    if (!response.ok) {
      // The daemon is up but its catalogue is not: say which, instead of
      // showing "no channels" as if the subscription were empty.
      say(t('kan de zenderlijst niet ophalen: ', 'cannot get the channel list: ')
        + (body.detail || body.error || response.status), true);
      return;
    }
    channels = body.sort((a, b) => a.number - b.number);
  } catch (err) {
    say(t('kan de zenderlijst niet ophalen: ', 'cannot get the channel list: ') + err, true);
    return;
  }
  if (!channels.length) {
    say(t('geen zenders in de catalogus', 'no channels in the catalogue'), true);
    return;
  }

  await refreshGuide();
  const list = document.getElementById('channels');
  const filter = document.getElementById('filter');
  let current = null;

  function row(channel) {
    const li = document.createElement('li');
    li.setAttribute('role', 'option');
    li.dataset.id = channel.id;
    li.innerHTML = '<span class="num"></span><img alt="" loading="lazy"><div>'
      + '<div class="name"></div><div class="title"></div><div class="bar"><i></i></div></div>';
    li.querySelector('.num').textContent = channel.number;
    li.querySelector('img').src = channel.logo;
    li.querySelector('.name').textContent = channel.name;
    li.addEventListener('click', () => load(channel.id));
    return li;
  }

  function paintGuide() {
    for (const li of list.children) {
      const info = guide[li.dataset.id] || {};
      const title = li.querySelector('.title');
      if (!title) continue;
      title.textContent = info.now ? info.now.title : '';
      li.querySelector('.bar > i').style.width = progress(info.now) + '%';
    }
    paintNow();
  }

  function paintNow() {
    const channel = channels.find((c) => c.id === current);
    if (!channel) return;
    const info = guide[channel.id] || {};
    const logo = document.getElementById('nowlogo');
    logo.src = channel.logo; logo.hidden = !channel.logo;
    document.getElementById('nowname').textContent = channel.name;
    document.getElementById('nowtitle').textContent = info.now
      ? clock(info.now.start) + '–' + clock(info.now.end) + '  ' + info.now.title : '';
    document.getElementById('nowbar').style.width = progress(info.now) + '%';
    document.getElementById('nownext').textContent = info.next
      ? t('Straks ', 'Next ') + clock(info.next.start) + '  ' + info.next.title : '';
    document.title = channel.name + (info.now ? ' · ' + info.now.title : '') + ' · NLZiet';
  }

  list.replaceChildren(...channels.map(row));
  filter.addEventListener('input', () => {
    const q = filter.value.trim().toLowerCase();
    for (const li of list.children) {
      const info = guide[li.dataset.id] || {};
      const hay = (li.textContent + ' ' + (info.now ? info.now.title : '')).toLowerCase();
      li.hidden = !!q && !hay.includes(q);
    }
  });
  paintGuide();
  setInterval(async () => { await refreshGuide(); paintGuide(); }, 60000);

  // Deep link: /?channel=npo1, otherwise the first channel.
  const wanted = new URLSearchParams(location.search).get('channel');
  load(channels.some((c) => c.id === wanted) ? wanted : channels[0].id);

  async function load(channelId) {
    current = channelId;
    for (const li of list.children) li.setAttribute('aria-selected', String(li.dataset.id === channelId));
    paintNow();
    if (!player) return;  // http: show what is on, but do not try to play
    // The licence endpoint is per channel because the licence token is bound
    // to one stream session; switching channels means a new one.
    player.configure({
      drm: { servers: { 'com.widevine.alpha': origin + '/licence/' + channelId } },
    });
    say(t('verbinden…', 'connecting…'));
    try {
      await player.unload();
      await player.load(origin + '/manifest/' + channelId + '.mpd');
      say('');
      history.replaceState(null, '', '?channel=' + encodeURIComponent(channelId));
    } catch (err) {
      // load() rejects with the same shaka.util.Error the event carries, so it
      // gets the same translation - plus, when the failure is really "the
      // session died overnight", the one sentence that explains it.
      say(await explainFailure(err), true);
    }
  }
}

// -- connect your apps ------------------------------------------------------
// Built from location.origin, like everything else on the page, so the links
// are right on localhost, a LAN address and a tailnet name alike.
let LINKS = {};
function paintLinks(base) {
  LINKS = { xtream: base, m3u: base + '/playlist.m3u', epg: base + '/epg.xml' };
  for (const el of document.querySelectorAll('[data-link]')) el.textContent = LINKS[el.dataset.link];
  // Many Xtream apps ask for the port in a separate field; an https address
  // without one is 443, which nobody can guess.
  try {
    const url = new URL(base);
    const port = url.port || (url.protocol === 'https:' ? '443' : '80');
    document.getElementById('porthint').textContent =
      t('Vraagt je app apart om een poort? Vul dan ' + port + ' in, en bij server alleen ', 'Does your app ask for a port separately? Enter ' + port + ', and only ')
      + url.protocol + '//' + url.hostname + t('.', ' as the server.');
  } catch (err) { /* not a URL yet */ }
}
paintLinks(origin);

// -- http warning ------------------------------------------------------------
// The browser hides Widevine on plain http, except on localhost. Say so up
// front instead of letting the demo player fail with a DRM code.
(() => {
  const local = location.hostname === 'localhost' || location.hostname.startsWith('127.');
  if (location.protocol === 'https:' || local) return;
  document.getElementById('httpseen').textContent = origin;
  document.getElementById('httpwarn').hidden = false;
})();

// -- the server's address (step 2) ---------------------------------------------
// Defaults to what this browser used. That is wrong for the apps when it was
// localhost or a LAN address and the TV is on a tailnet, so the page says so
// and lets the owner save the right one; every link above follows it.
const addrInput = document.getElementById('addr');
const addrNote = document.getElementById('addrnote');
function isPrivate(host) {
  const o = host.split('.').map(Number);
  if (o.length !== 4 || o.some((n) => Number.isNaN(n))) return false;
  return o[0] === 10 || (o[0] === 192 && o[1] === 168) || (o[0] === 172 && o[1] >= 16 && o[1] <= 31);
}
function judgeAddress(value) {
  let host = '';
  try { host = new URL(value).hostname; } catch (err) { return ['warn', t('Dit is geen geldig adres.', 'This is not a valid address.')]; }
  if (host === 'localhost' || host.startsWith('127.')) return ['warn', t('Dit adres werkt alleen op de server zelf. Vul het adres in dat je tv kan bereiken.', 'This address only works on the server itself. Enter the address your TV can reach.')];
  if (isPrivate(host)) return ['warn', t('Dit is een thuisnetwerk-adres: het werkt alleen thuis, en zonder https niet in de browser.', 'This is a home network address: it only works at home, and not in a browser without https.')];
  if (host.endsWith('.ts.net')) return ['ok', t('Tailscale-adres: werkt overal waar Tailscale aanstaat, en is https.', 'Tailscale address: works wherever Tailscale is on, and is https.')];
  return ['ok', value.startsWith('https://') ? t('Ziet er goed uit.', 'Looks good.') : t('Let op: zonder https kun je niet in de browser kijken.', 'Note: without https you cannot watch in a browser.')];
}
function paintAddress(value, saved) {
  addrInput.value = value;
  const [kind, text] = judgeAddress(value);
  addrNote.className = 'tip ' + kind;
  addrNote.textContent = (saved ? t('Opgeslagen. ', 'Saved. ') : '') + text;
  let clean = value; while (clean.endsWith('/')) clean = clean.slice(0, -1);
  paintLinks(clean);
}
fetch(origin + '/api/settings').then((r) => r.ok ? r.json() : null).then((cfg) => {
  paintAddress((cfg && cfg.public_url) || origin, false);
}).catch(() => paintAddress(origin, false));
document.getElementById('addrform').addEventListener('submit', async (event) => {
  event.preventDefault();
  const response = await fetch(origin + '/api/settings', {
    method: 'POST', headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ public_url: addrInput.value.trim() }),
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) { addrNote.className = 'tip warn'; addrNote.textContent = body.error || t('Opslaan mislukt.', 'Saving failed.'); return; }
  paintAddress(body.public_url || origin, true);
});
for (const button of document.querySelectorAll('[data-copy]')) {
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(LINKS[button.dataset.copy]);
      button.textContent = t('Gekopieerd', 'Copied'); button.classList.add('done');
      setTimeout(() => { button.textContent = t('Kopieer', 'Copy'); button.classList.remove('done'); }, 1500);
    } catch (err) {
      button.textContent = t('Selecteer zelf', 'Select it yourself');
    }
  });
}

// -- Xtream login settings -----------------------------------------------------
// Open by default (any name and password). Once set, the daemon checks it on
// every Xtream entry point; changing or clearing it needs the current one.
const loginForm = document.getElementById('loginform');
const loginMsg = document.getElementById('loginmsg');
function loginNote(text, kind) { loginMsg.textContent = text; loginMsg.className = kind || ''; }
function paintLogin(view) {
  const hint = document.getElementById('loginhint');
  const card = document.getElementById('logincard');
  document.getElementById('currentrow').hidden = !view.protected;
  document.getElementById('loginclear').hidden = !view.protected;
  if (view.protected) {
    hint.innerHTML = t('Gebruikersnaam <code></code> en het wachtwoord dat je hebt ingesteld.', 'Username <code></code> and the password you set.');
    hint.querySelector('code').textContent = view.username;
    card.textContent = t('gebruikersnaam: ', 'username: ') + view.username + t(' · wachtwoord: het wachtwoord dat je hebt ingesteld', ' · password: the one you set');
    loginForm.username.value = view.username;
  } else {
    hint.innerHTML = t('Gebruikersnaam en wachtwoord: allebei <code>nlziet</code>.', 'Username and password: both <code>nlziet</code>.');
    card.textContent = t('gebruikersnaam: nlziet · wachtwoord: nlziet (het maakt niet uit wat je invult)', 'username: nlziet · password: nlziet (anything works)');
  }
}
async function saveLogin(payload) {
  const response = await fetch(origin + '/api/xtream', {
    method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(payload),
  });
  const body = await response.json();
  if (!response.ok) throw new Error(body.error || response.status);
  return body;
}
fetch(origin + '/api/xtream').then((r) => r.ok ? r.json() : null).then((view) => {
  if (view) paintLogin(view); else document.getElementById('loginsettings').hidden = true;
}).catch(() => {});
loginForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  try {
    const view = await saveLogin({ username: loginForm.username.value, password: loginForm.password.value,
                                   current: loginForm.current.value });
    loginForm.password.value = ''; loginForm.current.value = '';
    paintLogin(view);
    loginNote(t('Opgeslagen. Vul het nieuwe wachtwoord ook in je apps in.', 'Saved. Enter the new password in your apps too.'), 'ok');
  } catch (err) { loginNote(err.message, 'err'); }
});
document.getElementById('loginclear').addEventListener('click', async () => {
  try {
    const view = await saveLogin({ clear: true, current: loginForm.current.value });
    loginForm.current.value = '';
    paintLogin(view);
    loginNote(t('Inlog uitgezet: elke naam en elk wachtwoord werkt weer.', 'Login turned off: any name and password work again.'), 'ok');
  } catch (err) { loginNote(err.message, 'err'); }
});

// Everything above is a declaration; this is the one entry point, so no `let`
// is read before it is initialised.
boot();
</script>
</body>
</html>
"""


def player_page() -> str:
    return PLAYER_PAGE


# A standalone "how to connect" page. Links are built client-side from
# location.origin, so it is correct on localhost, a LAN IP or a tailnet name
# without the server templating anything. It states plainly which apps can play
# the Widevine channels and which cannot, because that is the question every
# newcomer actually has.
SETUP_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>nlzietd - connect your player</title>
<style>
  :root { color-scheme: dark; }
  * { box-sizing: border-box; }
  body { margin: 0; font: 15px/1.5 system-ui, sans-serif; background: #0b0d10; color: #e8eaed; }
  main { max-width: 52rem; margin: 0 auto; padding: 1.5rem 1rem 3rem; }
  h1 { font-size: 1.2rem; margin: 0 0 .25rem; }
  h2 { font-size: 1rem; margin: 1.75rem 0 .5rem; color: #c7cdd6; }
  p { color: #9aa4b2; margin: .4rem 0; }
  a { color: #8ab4f8; }
  .row { display: flex; gap: .5rem; align-items: center; margin: .5rem 0; flex-wrap: wrap; }
  code, .url { font: 13px/1.4 ui-monospace, SFMono-Regular, Menlo, monospace; background: #161a20; border: 1px solid #2a3038; border-radius: .4rem; padding: .4rem .55rem; color: #e8eaed; word-break: break-all; }
  .url { flex: 1 1 22rem; }
  button { background: #1f2630; color: #e8eaed; border: 1px solid #2f3946; border-radius: .4rem; padding: .45rem .8rem; font: inherit; cursor: pointer; }
  button:hover { background: #283040; }
  table { border-collapse: collapse; width: 100%; margin-top: .5rem; font-size: .92rem; }
  th, td { text-align: left; padding: .45rem .55rem; border-bottom: 1px solid #222832; vertical-align: top; }
  th { color: #c7cdd6; font-weight: 600; }
  .yes { color: #8ce99a; }
  .no { color: #ff8f8f; }
  .note { font-size: .82rem; color: #6f7885; }
  .pill { display: inline-block; font-size: .72rem; padding: .1rem .4rem; border-radius: .3rem; border: 1px solid #2f3946; color: #9aa4b2; margin-left: .4rem; }
</style>
</head>
<body>
<main>
  <h1>Connect your player</h1>
  <p>One link works in every app below. The gateway serves the right form for
     your player automatically - you do not need to add anything to the URL.
     <a href="/">Open the browser player instead.</a></p>

  <h2>The M3U link</h2>
  <div class="row">
    <span class="url" id="m3u"></span>
    <button data-copy="m3u">Copy</button>
  </div>
  <p class="note">Android apps that want it spelled out can add
     <code>?android=1</code>; normally you do not have to.</p>

  <h2>Browser</h2>
  <div class="row">
    <span class="url" id="home"></span>
    <button data-copy="home">Copy</button>
  </div>
  <p class="note">Open this on the machine itself or over a trusted https name
     (a Tailscale <code>*.ts.net</code> name). Widevine in a browser needs
     https or localhost.</p>

  <h2>Films and series (Xtream)</h2>
  <p>NLZiet's on-demand films, series and programmes come as an Xtream login.
     Add it as a second source next to the M3U (the M3U stays the one for live
     TV): choose <em>Xtream Codes</em> / <em>Xtream login</em> in the app.</p>
  <div class="row">
    <span class="url" id="xtream"></span>
    <button data-copy="xtream">Copy</button>
  </div>
  <p class="note">Server: the address above. Username and password: anything
     you like (for example <code>nlziet</code> / <code>nlziet</code>); this
     gateway has no accounts of its own. Works in OpenTV (Android TV) and in
     browser players that read the licence from the manifest, such as
     IPTVnator. Apps without Widevine show the list but cannot play it.</p>

  <h2>Which apps can play the channels?</h2>
  <p>The TV channels are Widevine-protected. An app plays them only if it has a
     Widevine CDM <em>and</em> reads the DRM lines in the playlist. The pairing
     screen (the QR card) is plain video, so it shows in anything.</p>
  <table>
    <thead><tr><th>App</th><th>TV channels</th><th>Pairing card</th><th>Notes</th></tr></thead>
    <tbody>
      <tr><td>Kodi + inputstream.adaptive</td><td class="yes">yes</td><td class="yes">yes</td><td>any OS; best on Android TV / Shield (Widevine L1)</td></tr>
      <tr><td>Chrome / Edge (this browser player)</td><td class="yes">yes</td><td class="yes">yes</td><td>needs https or localhost</td></tr>
      <tr><td>OTT Navigator</td><td class="yes">yes</td><td class="yes">yes</td><td>turn on hardware codecs</td></tr>
      <tr><td>Prysm</td><td class="yes">yes</td><td class="yes">yes</td><td>ExoPlayer-based</td></tr>
      <tr><td>VLC, mpv, ffplay</td><td class="no">no</td><td class="yes">yes</td><td>no Widevine CDM</td></tr>
      <tr><td>TiviMate, IPTV Smarters, Perfect Player, Televizo, XCIPTV</td><td class="no">no</td><td class="yes">yes</td><td>ignore the DRM lines</td></tr>
      <tr><td>iOS / Apple TV</td><td class="no">no</td><td class="yes">yes</td><td>FairPlay only, no Widevine</td></tr>
    </tbody>
  </table>
  <p class="note">This is a limit of Widevine, not of the gateway: an app with
     no CDM cannot play protected TV, and nothing here decrypts the stream.</p>
</main>
<script>
  const origin = location.origin;
  document.getElementById('m3u').textContent = origin + '/playlist.m3u';
  document.getElementById('home').textContent = origin + '/';
  document.getElementById('xtream').textContent = origin;
  for (const btn of document.querySelectorAll('button[data-copy]')) {
    btn.addEventListener('click', async () => {
      const text = document.getElementById(btn.dataset.copy).textContent;
      try {
        await navigator.clipboard.writeText(text);
        const old = btn.textContent; btn.textContent = 'Copied'; setTimeout(() => btn.textContent = old, 1200);
      } catch (e) {
        // Clipboard needs a secure context; select the text as a fallback.
        const r = document.createRange(); r.selectNode(document.getElementById(btn.dataset.copy));
        getSelection().removeAllRanges(); getSelection().addRange(r);
      }
    });
  }
</script>
</body>
</html>
"""


def setup_page() -> str:
    return SETUP_PAGE


# User-Agent substrings of players whose MediaDrm/ExoPlayer stack already POSTs
# the raw Widevine challenge, so they want the PLAIN licence URL (no Kodi
# `||R{SSM}|R` wrapper). Kept here beside `playlist` so it is covered by the
# same tests. Kodi is deliberately absent: it is the default, and it also runs
# on Android, where its own UA must NOT be read as "Android flavor".
ANDROID_DRM_AGENTS = (
    "ott navigator",
    "ottnavigator",
    "prysm",
    "exoplayer",
)


def wants_android_flavor(user_agent: str) -> bool:
    """True when the client's UA is a known Android DRM player that wants the
    plain licence URL. Kodi (any platform) returns False and gets the default.
    """
    ua = user_agent.lower()
    if "kodi" in ua:
        return False
    return any(token in ua for token in ANDROID_DRM_AGENTS)


def pairing_playlist(base: str, view: dict, stream: bool = False) -> str:
    """The playlist an M3U player gets while there is no session.

    An M3U player can show a name, a logo and, when you press play, a stream.
    So the code goes in the name (first, because names get truncated), the QR in
    `tvg-logo`, and the entry points at the pairing *video* when ffmpeg is
    available - a full-screen card with the same QR, big enough to scan from a
    sofa. Without an encoder the entry falls back to the QR image itself:
    smaller, but still a code on the screen.

    Why the playlist mints the code instead of waiting for the page: whoever
    opens the playlist on a TV is the person who needs the code.
    """
    lines = ["#EXTM3U"]
    if view.get("code"):
        image = f"{base}/pair/qr.png"
        entry = f"{base}/pair/stream.m3u8" if stream else image
        lines.append(
            f'#EXTINF:-1 tvg-id="nlzietd-pair" tvg-name="NLZIET koppelen" '
            f'tvg-logo="{image}" group-title="NLZIET koppelen",'
            f'{view["code"]} · log in op id.nlziet.nl/device'
        )
        if stream:
            # These are plain H.264/TS, not DASH+Widevine: the KODIPROP lines
            # belong to the real channels, and a player must not try to ask for
            # a licence for a card it drew itself.
            lines.append("#KODIPROP:inputstream=inputstream.adaptive")
            lines.append("#KODIPROP:inputstream.adaptive.manifest_type=hls")
        lines.append(entry)
    else:
        # The daemon could not mint a code (identity server unreachable, or no
        # pairing support). Say so in the name instead of showing channel
        # entries that would all fail; the page has the details.
        lines.append(
            '#EXTINF:-1 tvg-id="nlzietd-pair" '
            'group-title="NLZIET koppelen",NLZIET niet gekoppeld · open de '
            'webpagina van nlzietd'
        )
        lines.append(f"{base}/")
    return "\n".join(lines) + "\n"


def playlist(
    base: str, channels: dict[str, Channel], android: bool = False
) -> str:
    """An M3U for Kodi's `inputstream.adaptive` — and for Android apps that
    read the same `#KODIPROP` lines.

    `license_key` has two shapes. Kodi wants the four-field form
    `url|headers|request data|response`; empty headers and `R{SSM}|R` mean POST
    the raw challenge as the body and take the raw response back — exactly what
    our licence route speaks. Native Android TV players (OTT Navigator, Prysm)
    read those same `#KODIPROP` lines but want a *plain* licence URL: their
    ExoPlayer/MediaDrm already sends the raw challenge by itself. `android=True`
    emits that simpler form, so `?android=1` on the playlist URL serves them.

    The `#EXTM3U` header carries `url-tvg` pointing at our own `/epg.xml`, so a
    player that honours it (Kodi's IPTV Simple Client, OTT Navigator) loads the
    guide with no extra configuration. The programme `tvg-id`s match the
    channel keys, which is what lets the guide bind to these rows.
    """
    lines = [f'#EXTM3U url-tvg="{base}/epg.xml"']
    for channel in channels.values():
        lines.append(
            f'#EXTINF:-1 tvg-id="{channel.id}" tvg-name="{channel.name}" '
            f'tvg-logo="{channel.logo}" group-title="NLZiet",{channel.name}'
        )
        lines.append("#KODIPROP:inputstream=inputstream.adaptive")
        lines.append("#KODIPROP:inputstream.adaptive.manifest_type=mpd")
        lines.append("#KODIPROP:inputstream.adaptive.license_type=com.widevine.alpha")
        licence = f"{base}/licence/{channel.id}"
        if not android:
            licence += "||R{SSM}|R"
        lines.append(f"#KODIPROP:inputstream.adaptive.license_key={licence}")
        lines.append(f"{base}/manifest/{channel.id}.mpd")
    return "\n".join(lines) + "\n"
