// -- language -----------------------------------------------------------------
// Dutch when the system language is Dutch, English otherwise; the NL/EN
// button overrides it and the choice is remembered in this browser.
const EN = {
"t0": "All apps", "t43": "Settings", "sv0": "NLZiet", "sv1": "your subscription", "sv2": "TVtolk", "sv3": "this server, at your home", "sv4": "Your TV", "sv5": "or phone, browser", "sv6": "encrypted stream", "sv7": "M3U · Xtream", "sv8": "config", "sv9": "login", "svcap": "TVtolk signs in to NLZiet once and translates the channels, guide and films into M3U and Xtream for your TV. Your app sends its config back. The stream stays encrypted: only your app decrypts it, with Widevine.",
"t1": "Link TVtolk to NLZiet",
"t2": "<b>1</b><span>Scan the QR code with your phone, or open <strong>id.nlziet.nl/device</strong>.</span>",
"t3": "<b>2</b><span>Sign in with your <strong>NLZiet account</strong>.</span>",
"t4": "<b>3</b><span>Enter this code and confirm. This page continues by itself.</span>",
"t5": "Try again",
"t6": "scan with your phone camera",
"t7": "This page is not secure (http)",
"t8": "You opened TVtolk via <code id=\"httpseen\"></code>. Watching in the browser does not work then: browsers only play Widevine over <strong>https</strong>. TV apps such as OpenTV and Kodi work fine. Want to watch in the browser too? Open this page via an https address, for example your Tailscale address (see step 2).",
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
"t28": "<strong>Pick an IPTV app and add a source.</strong> Which form an app takes is fairly random: one app does not accept an M3U, another does not accept Xtream. So always start with A. If live TV works with it right away, add B for films and series, and take care not to add the same channels a second time. If A does not work, try B.",
"t44": "<strong>Tested by us and works well:</strong> OpenTV on Android TV (live TV, guide, films and series) and IPTVnator on a computer (films and series).",
"t29": "B · On demand <small>Xtream</small>",
"t30": "then",
"t31": "<strong>NLZiet's films and series</strong>, with posters and episodes. This login brings the channels too. Already have live TV through A? Then turn those channels off, or skip them if the app asks.",
"t41": "A · Live TV <small>M3U</small>",
"t32": "Choose ‘Xtream’ or ‘Xtream Codes’.",
"t33": "Server: the address above.",
"t34": "start here",
"t35": "<strong>Every channel with the guide.</strong> In the app, choose ‘M3U’ or ‘playlist’, paste the playlist and put the guide link under ‘EPG’ or ‘TV guide’.",
"t36": "playlist",
"t37": "guide (XMLTV): today, into the night",
"t38": "Set or change the login",
"t39": "Turn login off",
"t40": "After a change, enter the new password in your apps too. Without a login set, any name and password work.",
"appsh": "Which apps work?", "appst": "<table class=\"apps\"> <thead><tr><th>App</th><th>Live TV</th><th>Films &amp; series</th><th>Note</th></tr></thead> <tbody> <tr><td>IPTVnator (computer)</td><td class=\"yes\">yes, Xtream</td><td class=\"yes\">yes, Xtream</td><td>player set to ‘HTML5 Player’</td></tr> <tr><td>OpenTV (Android TV)</td><td class=\"yes\">yes, playlist</td><td class=\"yes\">yes, Xtream</td><td>live via Xtream does not work</td></tr> <tr><td>Kodi + inputstream.adaptive</td><td class=\"yes\">yes, playlist</td><td class=\"no\">no</td><td>best on Android TV / Shield</td></tr> <tr><td>OTT Navigator, Prysm</td><td class=\"yes\">yes, playlist</td><td class=\"no\">no</td><td>turn hardware decoders on</td></tr> <tr><td>This page (Chrome, Edge, Firefox)</td><td class=\"yes\">yes</td><td class=\"no\">no</td><td>over https only</td></tr> <tr><td>TiviMate, IPTV Smarters, VLC</td><td class=\"no\">no</td><td class=\"no\">no</td><td>no Widevine</td></tr> <tr><td>iPhone, iPad, Apple TV</td><td class=\"no\">not yet</td><td class=\"no\">not yet</td><td>Apple uses FairPlay</td></tr> </tbody> </table>",
"t42": "loading channels…",
"lGebruikersnaam": "Username ",
"lNieuw": "New password ",
"lHuidig": "Current password "
};
const LANG = (() => {
  const asked = new URLSearchParams(location.search).get('lang');
  if (asked === 'nl' || asked === 'en') localStorage.setItem('tvtolk-lang', asked);
  const saved = localStorage.getItem('tvtolk-lang');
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
  localStorage.setItem('tvtolk-lang', LANG === 'en' ? 'nl' : 'en');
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
    hintEl.textContent = t('Eén keer koppelen; daarna vernieuwt TVtolk de sessie zelf.', 'Link once; after that TVtolk renews the session by itself.');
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

document.getElementById('appslink').addEventListener('click', () => { document.getElementById('apps').open = true; });
if (location.hash === '#apps') document.getElementById('apps').open = true;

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
  const icon = button.innerHTML;
  const check = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  button.title = button.ariaLabel = t('Kopieer', 'Copy');
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(LINKS[button.dataset.copy]);
      button.innerHTML = check; button.classList.add('done'); button.title = t('Gekopieerd', 'Copied');
    } catch (err) {
      button.title = t('Selecteer het adres zelf', 'Select the address yourself');
    }
    setTimeout(() => { button.innerHTML = icon; button.classList.remove('done'); button.title = t('Kopieer', 'Copy'); }, 1500);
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

// -- settings view -------------------------------------------------------------
// Opened with #instellingen. Built from /api/admin with createElement only:
// channel names come from NLZiet and never go through innerHTML. Once an
// Xtream login is set the API wants it (HTTP Basic); it is kept for this tab.
const settingsView = document.getElementById('settingsview');
let adminAuth = sessionStorage.getItem('tvtolk-admin') || '';
function el(tag, attrs, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (k === 'text') node.textContent = v;
    else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else if (v === true) node.setAttribute(k, '');
    else if (v !== false && v != null) node.setAttribute(k, v);
  }
  for (const kid of kids) if (kid != null) node.append(kid);
  return node;
}
async function adminCall(path, method, body) {
  const headers = { 'content-type': 'application/json' };
  if (adminAuth) headers.authorization = 'Basic ' + adminAuth;
  const response = await fetch(origin + path, { method: method || 'GET', headers,
                                                body: body === undefined ? undefined : JSON.stringify(body) });
  const data = await response.json().catch(() => ({}));
  if (response.status === 401) { const e = new Error(data.error || '401'); e.auth = true; throw e; }
  if (!response.ok && response.status !== 429) throw new Error(data.error || String(response.status));
  return data;
}
function when(epoch) {
  if (!epoch) return t('nog niet', 'not yet');
  return new Date(epoch * 1000).toLocaleString(LANG === 'en' ? 'en-GB' : 'nl-NL', { dateStyle: 'short', timeStyle: 'short' });
}
function card(title, ...kids) { return el('section', { class: 'step' }, el('h3', { text: title }), ...kids); }
function row(label, hint, control) {
  return el('div', { class: 'row' }, el('span', {}, label, hint ? el('small', { text: hint }) : null), control);
}
function settingsLogin(message) {
  const user = el('input', { type: 'text', autocomplete: 'username', placeholder: t('gebruikersnaam', 'username') });
  const pass = el('input', { type: 'password', autocomplete: 'current-password', placeholder: t('wachtwoord', 'password') });
  const note = el('span', { class: 'msg err', text: message || '' });
  const form = el('form', { onsubmit: (event) => {
    event.preventDefault();
    adminAuth = btoa(unescape(encodeURIComponent(user.value + ':' + pass.value)));
    sessionStorage.setItem('tvtolk-admin', adminAuth);
    loadSettings();
  } }, el('div', { class: 'row' }, user, pass, el('button', { class: 'btn primary', type: 'submit', text: t('Inloggen', 'Log in') }), note));
  settingsView.replaceChildren(settingsHeader(), card(t('Inloggen', 'Log in'),
    el('p', { class: 'tip', text: t('De instellingen zijn beveiligd met de Xtream-inlog uit stap 3.', 'Settings are protected by the Xtream login from step 3.') }), form));
  user.focus();
}
function settingsHeader() {
  return el('div', { class: 'row' }, el('span', {}, el('h2', { text: t('Instellingen', 'Settings') })),
            el('a', { class: 'btn', href: '#', text: t('Terug', 'Back') }));
}
async function loadSettings() {
  let data;
  try { data = await adminCall('/api/admin'); }
  catch (err) {
    if (err.auth) {
      const tried = Boolean(adminAuth);
      adminAuth = ''; sessionStorage.removeItem('tvtolk-admin');
      return settingsLogin(tried ? t('Onjuiste gebruikersnaam of wachtwoord.', 'Wrong username or password.') : '');
    }
    settingsView.replaceChildren(settingsHeader(), el('p', { class: 'msg err', text: err.message }));
    return;
  }
  renderSettings(data);
}
function renderSettings(data) {
  const s = data.settings;
  const note = el('span', { class: 'msg' });
  async function save(changes, okText) {
    note.className = 'msg'; note.textContent = t('opslaan…', 'saving…');
    try {
      Object.assign(s, await adminCall('/api/admin/settings', 'POST', changes));
      note.className = 'msg ok'; note.textContent = okText || t('Opgeslagen.', 'Saved.');
    } catch (err) {
      if (err.auth) return settingsLogin(t('Log opnieuw in.', 'Log in again.'));
      note.className = 'msg err'; note.textContent = err.message;
    }
  }
  const parts = [settingsHeader()];
  if (!data.protected) {
    parts.push(el('div', { class: 'warnbox' }, el('b', { text: t('Iedereen op je netwerk kan deze instellingen wijzigen', 'Anyone on your network can change these settings') }),
      el('p', { text: t('Stel een Xtream-inlog in (stap 3, ‘Inlog instellen of wijzigen’); daarna vraagt deze pagina erom.', 'Set an Xtream login (step 3, ‘Set or change the login’); this page will then ask for it.') })));
  }

  // Account
  const a = data.account;
  const unpair = el('button', { class: 'btn', type: 'button', text: t('Ontkoppelen', 'Unlink'), onclick: async () => {
    if (!confirm(t('NLZiet ontkoppelen? Je apps spelen daarna niets af tot je opnieuw koppelt.', 'Unlink NLZiet? Your apps play nothing until you link again.'))) return;
    try { await adminCall('/api/admin/unpair', 'POST', {}); location.hash = ''; location.reload(); }
    catch (err) { note.className = 'msg err'; note.textContent = err.message; }
  } });
  parts.push(card(t('Account', 'Account'),
    row(t('NLZiet', 'NLZiet'), a.paired ? (a.can_renew ? t('Gekoppeld; de sessie vernieuwt zichzelf.', 'Linked; the session renews itself.') : t('Gekoppeld, maar kan zichzelf niet vernieuwen.', 'Linked, but cannot renew itself.')) : t('Niet gekoppeld.', 'Not linked.'),
        a.paired ? unpair : el('a', { class: 'btn primary', href: '#', text: t('Koppelen', 'Link') })),
    row(t('Profiel', 'Profile'), null, el('code', { text: a.profile || t('eerste profiel', 'first profile') }))));

  // Status
  const st = data.status;
  const syncNote = el('span', { class: 'msg' });
  const syncBtn = el('button', { class: 'btn', type: 'button', text: t('Nu synchroniseren', 'Sync now'), onclick: async () => {
    try {
      const r = await adminCall('/api/admin/sync', 'POST', {});
      syncNote.className = 'msg ' + (r.started ? 'ok' : '');
      syncNote.textContent = r.started ? t('Gestart; gids en catalogus worden bijgewerkt.', 'Started; guide and catalogue are being updated.')
                                       : t('Net al gedaan of bezig; probeer het over een paar minuten.', 'Just done or running; try again in a few minutes.');
    } catch (err) { syncNote.className = 'msg err'; syncNote.textContent = err.message; }
  } });
  parts.push(card(t('Status', 'Status'),
    row(t('Laatste synchronisatie', 'Last sync'), t('Elk uur; gids twee keer per dag, catalogus dagelijks.', 'Every hour; guide twice a day, catalogue daily.'),
        el('span', {}, el('b', { text: when(st.sync && st.sync.last) }))),
    row(t('NLZiet-aanroepen vandaag', 'NLZiet calls today'), t('Sinds de server startte.', 'Since the server started.'), el('b', { text: String(st.calls_today ?? '–') })),
    row(t('Catalogus', 'Catalogue'), null, el('b', { text: st.films + t(' films · ', ' films · ') + st.series + t(' series', ' series') })),
    el('div', { class: 'row' }, el('span', {}), syncNote, syncBtn)));

  // Guide, catch-up, films and series
  const options = (from, to, current, label) => el('select', { onchange: (e) => save({ [label]: Number(e.target.value) }) },
    ...Array.from({ length: to - from + 1 }, (_, i) => el('option', { value: from + i, selected: from + i === current, text: String(from + i) })));
  const vod = el('input', { type: 'checkbox', checked: s.vod, onchange: (e) => save({ vod: e.target.checked }) });
  parts.push(card(t('Gids, terugkijken en films', 'Guide, catch-up and films'),
    row(t('Dagen gids vooruit', 'Guide days ahead'), t('1 = vandaag tot in de nacht. Elke extra dag kost 38 NLZiet-aanroepen per keer bijwerken.', '1 = today into the night. Every extra day costs 38 NLZiet calls per refresh.'), options(1, 3, s.guide_days, 'guide_days')),
    row(t('Dagen terugkijken', 'Catch-up days'), t('0 = uit. Werkt alleen voor dagen waarvan de server de gids heeft bewaard, en als NLZiet terugkijken toestaat.', '0 = off. Only works for days whose guide the server kept, and when NLZiet allows replay.'), options(0, 7, s.catchup_days, 'catchup_days')),
    row(t('Films en series via Xtream', 'Films and series via Xtream'), t('Uit: Xtream-apps tonen alleen live tv.', 'Off: Xtream apps show live TV only.'), vod)));

  // Channels: visible and order, saved on every change.
  const list = el('ul', { class: 'chlist' });
  const chans = data.channels.slice();
  function paintChannels() {
    list.replaceChildren(...chans.map((c, i) => {
      const box = el('input', { type: 'checkbox', checked: !c.hidden, 'aria-label': c.name, onchange: (e) => {
        c.hidden = !e.target.checked; li.className = c.hidden ? 'off' : '';
        save({ hidden: chans.filter((x) => x.hidden).map((x) => x.id) });
      } });
      const move = (d) => () => { const j = i + d; [chans[i], chans[j]] = [chans[j], chans[i]]; paintChannels();
                                  save({ order: chans.map((x) => x.id) }, t('Volgorde opgeslagen.', 'Order saved.')); };
      const li = el('li', { class: c.hidden ? 'off' : '' }, box, c.logo ? el('img', { src: c.logo, alt: '', loading: 'lazy' }) : el('span'),
        el('span', { text: c.name }),
        el('span', {}, el('button', { class: 'mv', type: 'button', text: '▲', disabled: i === 0, 'aria-label': t('omhoog', 'up'), onclick: move(-1) }),
           ' ', el('button', { class: 'mv', type: 'button', text: '▼', disabled: i === chans.length - 1, 'aria-label': t('omlaag', 'down'), onclick: move(1) })));
      return li;
    }));
  }
  paintChannels();
  const reset = el('button', { class: 'btn', type: 'button', text: t('Standaardvolgorde', 'Default order'), onclick: async () => {
    await save({ order: [], hidden: [] }); loadSettings();
  } });
  parts.push(card(t('Zenders', 'Channels'),
    el('p', { class: 'tip', text: t('Vinkje uit = verborgen in playlist, Xtream en gids. Pijltjes = volgorde. Ververs daarna de bron in je app.', 'Unticked = hidden from playlist, Xtream and guide. Arrows = order. Then refresh the source in your app.') }),
    list, el('div', { class: 'row' }, el('span', {}), reset)));

  // Advanced
  const cors = el('textarea', { spellcheck: 'false', placeholder: 'https://iptvnator.example' });
  cors.value = s.cors_origins.join(String.fromCharCode(10));
  const log = el('input', { type: 'checkbox', checked: s.log_requests, onchange: (e) => save({ log_requests: e.target.checked }) });
  const dbg = el('input', { type: 'checkbox', checked: s.debug_routes, onchange: (e) => save({ debug_routes: e.target.checked }) });
  parts.push(card(t('Geavanceerd', 'Advanced'),
    el('div', {}, el('span', { text: t('Browser-apps die de server mogen lezen (CORS), één adres per regel', 'Browser apps allowed to read the server (CORS), one address per line') }),
       el('small', { class: 'tip', text: t(' Nodig voor web-apps zoals IPTVnator op een eigen adres.', ' Needed for web apps such as IPTVnator on their own address.') })),
    cors,
    el('div', { class: 'row' }, el('span', {}), el('button', { class: 'btn', type: 'button', text: t('CORS opslaan', 'Save CORS'),
      onclick: () => save({ cors_origins: cors.value.split(String.fromCharCode(10)).map((x) => x.trim()).filter(Boolean) }) })),
    row(t('Verzoeklog', 'Request log'), t('Schrijft elke aanvraag in het systeemlog (wachtwoorden gemaskeerd). Handig bij problemen.', 'Writes every request to the system log (passwords masked). Handy when troubleshooting.'), log),
    row(t('Debug-routes', 'Debug routes'), t('/api/ticket met technische details. Laat uit tenzij je iets uitzoekt.', '/api/ticket with technical details. Leave off unless you are investigating.'), dbg),
    el('p', { class: 'tip', text: t('Adres en Xtream-inlog stel je in op de startpagina (stap 2 en 3). Netwerk, https en opslag staan in de omgevingsvariabelen (TVTOLK_*), omdat een fout daarin deze pagina onbereikbaar maakt.', 'Address and Xtream login are on the start page (steps 2 and 3). Network, https and storage stay in environment variables (TVTOLK_*), because a mistake there would make this page unreachable.') })));
  parts.push(el('div', { class: 'row' }, el('span', {}), note));
  settingsView.replaceChildren(...parts);
}
function routeView() {
  const on = location.hash === '#instellingen';
  document.body.classList.toggle('settings-mode', on);
  if (on) { window.scrollTo(0, 0); loadSettings(); }
}
window.addEventListener('hashchange', routeView);

// Everything above is a declaration; this is the one entry point, so no `let`
// is read before it is initialised.
boot();
routeView();
