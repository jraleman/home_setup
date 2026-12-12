/* Living Room TV remote. Talks to Kodi over JSON-RPC on the same address
   (http://<tv>:8080/jsonrpc), so it needs no configuration. When Kodi also
   allows remote control from other systems, it listens on Kodi's WebSocket
   (port 9090) too: the player updates the moment something changes, and the
   phone's keyboard opens by itself when the TV asks for text. */
"use strict";

// Home rows, top to bottom: Continue watching, the season's row (only in
// season), then Live TV channel groups (by their name in Kodi; the row title
// can differ).
const ROWS = [
  { title: "Continue watching", type: "continue" },
  { title: "", type: "seasonal", shape: "poster" },
  { title: "Entertainment", group: "★ Entertainment" },
  { title: "Cartoons", group: "Cartoons" },
  { title: "Sports", group: "★ Sports" },
  { title: "Panamá", group: "Panamá" },
  { title: "Home & Food", group: "★ Home & Food" },
  { title: "Nature & Learning", group: "★ Nature & Learning" },
  { title: "Reality", group: "★ Reality" },
  { title: "LGBTQ+", group: "★ LGBTQ+" },
];
const CONTINUE = "plugin://plugin.video.continuewatching/";
// Christmas, Halloween… (scripts/seasonal): the add-on lists nothing off-season,
// and gives the row's title in this property when it lists the row.
const SEASONAL = "plugin://plugin.video.seasonal/";
const SEASONAL_LABEL = "Window(Home).Property(Seasonal.Label)";
// Movies: In progress and Recently added, then a row per genre with at least
// MIN_GENRE movies, each showing ROW_MAX (shuffled daily) and a "See all" tile.
const MIN_GENRE = 6, ROW_MAX = 30;
// Music: a row per radio genre (the Radio instance's channel groups), then
// these Live TV groups (by their name in Kodi).
const MUSIC_TV = [{ title: "Plena mixes", group: "Plena" }];
// The stations' stream addresses, for Play on: This phone (Kodi doesn't hand
// those out): written next to this page by scripts/radio/build-radio.py --web.
const RADIO_WEB = "radio.json";
const WS_PORT = 9090;
const SEEK_BACK = -10, SEEK_FWD = 30;     // seconds, for videos

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const wide = matchMedia("(min-width: 1024px)");   // content + TV panel side by side
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const shell = $("#shell");

// ---- JSON-RPC ----------------------------------------------------------------
let rpcId = 0;
async function rpc(method, params = {}) {
  let res;
  try {
    res = await fetch("jsonrpc", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", id: ++rpcId, method, params }),
    });
  } catch (e) { setOffline(true); throw e; }
  if (!res.ok) throw new Error(res.status === 401 ? "The TV wants a password" : `The TV answered ${res.status}`);
  const json = await res.json();
  setOffline(false);
  if (json.error) throw new Error(json.error.message || "The TV couldn't do that");
  return json.result;
}
// Run a call; on failure say why (unless quiet) and return null.
async function safe(fn, quiet) {
  try { return await fn(); }
  catch (e) { if (!quiet && !(e instanceof TypeError)) toast(e.message); return null; }
}

let offline = false;
let restarting = null;             // a restart under way: { until, text, down } (see restartTV)
const OFFLINE_TEXT = "Can't reach the TV. Check that it's on, and that this device is on the home Wi-Fi.";
function setOffline(on) {
  if (on === offline) return;
  offline = on;
  $("#offline").hidden = !on;
  if (on) {
    const r = restarting && Date.now() < restarting.until ? restarting : null;
    if (r) r.down = true;
    $("#offline-text").textContent = r ? r.text : OFFLINE_TEXT;
  } else if (restarting && restarting.down) {
    toast("The TV box is back");
    restarting = null;
  }
  if (!on && !addonsKnown) soon(checkAddons, 300);   // the TV wasn't there when the page opened
}

// ---- artwork -----------------------------------------------------------------
// Everything goes through Kodi's image cache (/image/<image://…>). It fetches
// outside pictures such as channel logos for us, so they load from the TV,
// fast, and the page can look at their pixels (see plate()).
function kodiQuote(s) {   // Kodi's own URL encoding: lower-case hex, keeps -_.!()
  return encodeURIComponent(s)
    .replace(/[~*']/g, (c) => "%" + c.charCodeAt(0).toString(16))
    .replace(/%[0-9A-F]{2}/g, (m) => m.toLowerCase());
}
function imageUrl(u) {
  if (!u) return "";
  if (!u.startsWith("image://")) u = "image://" + kodiQuote(u) + "/";
  return "image/" + encodeURIComponent(u);
}

// Kodi sends its cached pictures without a Content-Type, and Safari on iPhone
// won't show an image like that (other browsers guess). So each picture is
// fetched here, given its type from its first bytes, and shown from a blob:
// URL. Only pictures on screen, or about to be, are fetched, a few at a time,
// so a long row doesn't queue up a hundred requests to the TV.
const PIC_MAX = 500;                 // blob URLs kept, oldest dropped first
const pics = new Map();              // Kodi image URL -> Promise of a blob: URL
const picQueue = [];
let picBusy = 0;
function picType(buf) {
  const b = new Uint8Array(buf, 0, Math.min(12, buf.byteLength));
  const ascii = (i, s) => [...s].every((c, k) => b[i + k] === c.charCodeAt(0));
  if (b[0] === 0xff && b[1] === 0xd8) return "image/jpeg";
  if (b[0] === 0x89 && ascii(1, "PNG")) return "image/png";
  if (ascii(0, "GIF8")) return "image/gif";
  if (ascii(0, "RIFF") && ascii(8, "WEBP")) return "image/webp";
  if (ascii(0, "<svg") || ascii(0, "<?xml")) return "image/svg+xml";
  return "image/jpeg";
}
function pumpPics() {
  while (picBusy < 6 && picQueue.length) {
    const job = picQueue.shift();
    picBusy++;
    fetch(job.src)
      .then((r) => { if (!r.ok) throw new Error(String(r.status)); return r.arrayBuffer(); })
      .then((buf) => URL.createObjectURL(new Blob([buf], { type: picType(buf) })))
      .then(job.resolve, job.reject)
      .finally(() => { picBusy--; pumpPics(); });
  }
}
function fetchPic(src) {
  let p = pics.get(src);
  if (p) { pics.delete(src); pics.set(src, p); return p; }     // most recent last
  p = new Promise((resolve, reject) => picQueue.push({ src, resolve, reject }));
  p.catch(() => pics.delete(src));                             // try again next time
  pics.set(src, p);
  pumpPics();
  if (pics.size > PIC_MAX) {
    const [old, oldP] = pics.entries().next().value;
    pics.delete(old);
    oldP.then((u) => URL.revokeObjectURL(u), () => {});
  }
  return p;
}
// <img> elements wait here until they're near the screen (rows scroll sideways,
// so the margin reaches further left and right).
const picSeen = new IntersectionObserver((entries) => {
  for (const e of entries) {
    if (!e.isIntersecting) continue;
    picSeen.unobserve(e.target);
    loadPic(e.target);
  }
}, { rootMargin: "300px 600px" });
function loadPic(img) {
  const src = img.dataset.pic;
  fetchPic(src).then(
    (u) => { if (img.dataset.pic === src) img.src = u; },
    () => { if (img.dataset.pic === src) img.dispatchEvent(new Event("error")); });
}
function showPic(img, url) {       // url: a picture's own address, or image://…
  img.dataset.pic = imageUrl(url);
  picSeen.observe(img);
}

// Logos come in every colour, and a black one vanishes on navy. Look at each
// logo once: mostly see-through and dark gets a light plate behind it. A logo
// with its own background (a JPEG, a coloured box) stays on navy.
const PLATES = "logo-plates-1";     // bump if the rule below changes
let plates = {};
try { plates = JSON.parse(localStorage.getItem(PLATES) || "{}"); } catch { plates = {}; }
let platesTimer;
function plate(img, art, key) {
  if (plates[key]) { art.dataset.plate = plates[key]; return; }
  const look = () => {
    let kind = "dark";
    try {
      const c = document.createElement("canvas");
      c.width = c.height = 24;
      const g = c.getContext("2d", { willReadFrequently: true });
      g.drawImage(img, 0, 0, 24, 24);
      const d = g.getImageData(0, 0, 24, 24).data;
      let lum = 0, n = 0;
      for (let i = 0; i < d.length; i += 4) {
        if (d[i + 3] < 160) continue;
        lum += 0.2126 * d[i] + 0.7152 * d[i + 1] + 0.0722 * d[i + 2];
        n++;
      }
      if (n && n < 0.9 * 576 && lum / n < 128) kind = "light";
    } catch { return; }   // couldn't read it: leave it on navy
    plates[key] = kind;
    art.dataset.plate = kind;
    clearTimeout(platesTimer);
    platesTimer = setTimeout(() => {
      const keys = Object.keys(plates);
      keys.slice(0, Math.max(0, keys.length - 800)).forEach((k) => delete plates[k]);
      try { localStorage.setItem(PLATES, JSON.stringify(plates)); } catch { /* full or private */ }
    }, 1500);
  };
  if (img.complete && img.naturalWidth) look();
  else img.addEventListener("load", look, { once: true });
}

// ---- small helpers -----------------------------------------------------------
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const s = document.createElementNS(ns, "svg");
  s.setAttribute("class", "ic");
  s.setAttribute("aria-hidden", "true");
  const u = document.createElementNS(ns, "use");
  u.setAttribute("href", "#i-" + name);
  s.append(u);
  return s;
}
function useIcon(root, name) {
  const u = $("use", root);
  if (u && u.getAttribute("href") !== "#i-" + name) u.setAttribute("href", "#i-" + name);
}
function setText(target, text) {
  const e = typeof target === "string" ? $(target) : target;
  if (e.textContent !== text) e.textContent = text;
}
let toastTimer;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("is-on");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("is-on"), 2400);
}
const announce = (msg) => setText("#announce", msg);
function buzz() { if (navigator.vibrate) navigator.vibrate(10); }
// Kodi labels can carry formatting like [B]…[/B] or [COLOR red]…[/COLOR]
const cleanLabel = (s) => String(s ?? "")
  .replace(/\[(?:\/?(?:B|I|LIGHT|UPPERCASE|LOWERCASE|CAPITALIZE)|\/?COLOR[^\]]*|CR)\]/gi, (m) => (m.toUpperCase() === "[CR]" ? " " : ""))
  .replace(/\s+/g, " ").trim();
const toSecs = (t) => (t ? t.hours * 3600 + t.minutes * 60 + t.seconds : 0);
function fmt(s) {
  s = Math.max(0, Math.round(s));
  const h = Math.floor(s / 3600), m = Math.floor(s / 60) % 60, sec = String(s % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${sec}` : `${m}:${sec}`;
}
const hhmm = (ms) => new Date(ms).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const initials = (name) => cleanLabel(name).split(/\s+/).filter((w) => /\w/.test(w)).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
// Run fn once, ms from now, however many times it's asked for meanwhile.
const timers = new Map();
function soon(fn, ms = 150) { clearTimeout(timers.get(fn)); timers.set(fn, setTimeout(fn, ms)); }
function langName(code) {
  try { return code ? new Intl.DisplayNames([navigator.language || "en"], { type: "language" }).of(code) : ""; }
  catch { return code || ""; }
}

// ---- tabs and layout -----------------------------------------------------------
const TABS = ["home", "remote", "send", "chat"];
const scrollMemo = {};
function showTab(name) {
  if (name === "movies" || name === "music") { setView(name, true); name = "home"; }   // #movies, #music
  if (!TABS.includes(name) || (name === "chat" && addonsKnown && !addons[CHAT_ADDON])) name = "home";
  const was = shell.dataset.tab;
  if (was !== name) scrollMemo[was] = window.scrollY;
  shell.dataset.tab = name;
  // the chat scrolls itself, with its box at the bottom (phones: above the tab bar)
  document.documentElement.classList.toggle("chat-on", name === "chat");
  if (chat) chat.setActive(name === "chat");
  const hash = name === "home" && view !== "tv" ? view : name;
  if (location.hash !== "#" + hash) history.replaceState(history.state, "", "#" + hash);
  const shown = wide.matches && name === "remote" ? "home" : name;   // the remote is always on screen when wide
  $$(".tabs button").forEach((b) => {
    if (b.dataset.tab === shown) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  if (shown === "home") loadView();
  if (was !== name) window.scrollTo(0, scrollMemo[name] || 0);
}

// Home shows Live TV, Movies or Music, like the TV's own menu.
const VIEWS = ["tv", "movies", "music"];
const VIEW_KEY = "home-view";
let view = "tv";
function setView(name, quiet) {
  if (!VIEWS.includes(name)) name = "tv";
  const was = view;
  view = name;
  try { localStorage.setItem(VIEW_KEY, name); } catch { /* private mode */ }
  $$(".views [data-view]").forEach((b) => {
    const on = b.dataset.view === name;
    b.setAttribute("aria-selected", String(on));
    b.tabIndex = on ? 0 : -1;
  });
  VIEWS.forEach((v) => { $("#view-" + v).hidden = v !== name; });
  $("#q").placeholder = { tv: "Find a channel", movies: "Find a movie", music: "Find a station" }[name];
  if (was !== name) closeGrid();
  if (shell.dataset.tab === "home" && !quiet) {   // quiet: showTab, which sets the address itself
    const hash = name === "tv" ? "home" : name;
    if (location.hash !== "#" + hash) history.replaceState(history.state, "", "#" + hash);
    loadView();
  }
  if ($("#q").value.trim()) search();
}
function loadView(force) {
  if (view === "movies") return loadMovies(force);
  if (view === "music") return loadMusic(force);
  return loadRows(force);
}
$$(".views [data-view]").forEach((b) => b.addEventListener("click", () => { buzz(); setView(b.dataset.view); }));
// arrows move between the three, as in any tab list
$(".views").addEventListener("keydown", (e) => {
  const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key];
  if (!d) return;
  e.preventDefault();
  const next = VIEWS[(VIEWS.indexOf(view) + d + VIEWS.length) % VIEWS.length];
  setView(next);
  $(`.views [data-view="${next}"]`).focus();
});
$$(".tabs button").forEach((b) => b.addEventListener("click", () => { buzz(); showTab(b.dataset.tab); }));

// The full player: a sheet over the page on phones and tablets, always open in
// the TV panel on wide screens.
let sheetOpen = false;
function applyFull() {
  const now = $("#now"), sheet = sheetOpen && !wide.matches;
  now.classList.toggle("is-full", wide.matches || sheet);
  now.classList.toggle("is-sheet", sheet);
  document.documentElement.classList.toggle("sheet-open", sheet);
  $("#now-open").setAttribute("aria-expanded", String(sheet));
  // Wide: the details (tracks, next, queue, description) get their own card
  // under the remote, so the remote stays on screen. Phones: inside the sheet.
  const more = $(".now-more"), home = wide.matches ? $(".tv") : now;
  if (more.parentElement !== home) home.append(more);
  checkPlot();
}
function morph(change) {
  if (!document.startViewTransition || calm.matches || document.hidden) { change(); return; }
  // if the browser skips the animation, the change still happens
  document.startViewTransition(change).ready.catch(() => {});
}
function setSheet(open) {
  if (open === sheetOpen || (open && wide.matches)) return;
  sheetOpen = open;
  morph(applyFull);
  if (open) {
    history.pushState({ sheet: true }, "", location.hash);   // the phone's Back button closes it
    $("#now-close").focus({ preventScroll: true });
  } else {
    if (history.state && history.state.sheet) history.back();
    $("#now-open").focus({ preventScroll: true });
  }
}
window.addEventListener("popstate", () => {
  const m = $("#menu");                          // a menu opened from the sheet goes with it
  if (m.open) m.close();
  if (sheetOpen) { sheetOpen = false; morph(applyFull); }
  else if (gridOpen) closeGrid(true);
});
$("#now-open").addEventListener("click", () => setSheet(true));
$("#now-close").addEventListener("click", () => setSheet(false));
wide.addEventListener("change", () => {
  if (wide.matches && sheetOpen) { sheetOpen = false; if (history.state && history.state.sheet) history.back(); }
  applyFull();
  showTab(shell.dataset.tab);
});

// ---- now playing ---------------------------------------------------------------
const np = {
  player: null,          // { playerid, channelid, playlistid, position }
  key: "",               // which item is showing, to notice a change
  live: false,           // no end: Live TV, or a live stream
  tv: false,             // a Live TV channel (CH−/CH+)
  radio: false,          // a radio station (previous/next station in its genre)
  windowed: false, last: null, seekAt: 0,   // spotting live streams that say they aren't
  time: 0, total: 0, speed: 0, at: 0,     // seconds; at = when time was read
  epg: null,             // live TV: the programme now and next
  plot: "",
  queue: 0, prev: false, // playlist items after/before this one
  seeking: false,
  ad: false,             // an ad break (from the Ad Break Badge service on the TV)
};

let pollSeq = 0;
async function pollNow() {
  if (document.hidden) return;
  const seq = ++pollSeq;
  const players = await safe(() => rpc("Player.GetActivePlayers"), true);
  if (!players || seq !== pollSeq) return;
  const p = players.find((x) => x.type === "video") || players[0];
  if (!p) { renderIdle(); renderBreaks(); return; }
  const audio = p.type === "audio";        // radio: the song comes from the music player's labels
  const res = await safe(() => Promise.all([
    rpc("Player.GetItem", { playerid: p.playerid,
      properties: ["title", "showtitle", "channel", "art", "thumbnail", "file", "plot"] }),
    rpc("Player.GetProperties", { playerid: p.playerid,
      properties: ["time", "totaltime", "speed", "live", "canseek", "playlistid", "position",
                   "subtitleenabled", "currentsubtitle", "subtitles", "currentaudiostream", "audiostreams"] }),
    rpc("XBMC.GetInfoLabels", { labels: audio ? [AD_INFO, BREAKS_PROP, "MusicPlayer.Title", "MusicPlayer.Artist"] : [AD_INFO, BREAKS_PROP] }).catch(() => null),
  ]), true);
  if (!res || seq !== pollSeq) return;
  renderNow(p, res[0].item, res[1], res[2] || {});
  if (res[2]) { setAd(parseAd(res[2][AD_INFO])); setBreaks(parseAd(res[2][BREAKS_PROP])); }
  else renderBreaks();
}

// Break Time (service.livingroom.breaks) covers ad breaks on the TV with
// trivia, memes and "on this day". Its on/off is one setting for the whole
// house: the service keeps it in BREAKS_PROP ({"on": true|false}, empty when
// it isn't on the TV), takes a change as NotifyAll livingroom.breaks "set",
// and answers with "state" (see the WebSocket handler).
const BREAKS_PROP = "Window(Home).Property(LivingRoom.Breaks)";
const breaks = { on: null, until: 0 };   // until: a change sent from here, not confirmed yet
function setBreaks(state, confirmed) {
  if (confirmed) breaks.until = 0;
  else if (Date.now() < breaks.until) return;      // a poll from before the change
  breaks.on = state && typeof state.on === "boolean" ? state.on : null;
  renderBreaks();
}
function renderBreaks() {
  const row = $("#breaks-row");
  const show = breaks.on !== null && !!np.player && !np.radio;
  if (row.hidden === !show && $("#breaks-switch").getAttribute("aria-checked") === String(!!breaks.on)) return;
  row.hidden = !show;
  $("#breaks-switch").setAttribute("aria-checked", String(!!breaks.on));
  setText("#breaks-hint", breaks.on ? "Ads on the TV: muted, with trivia and memes" : "Off: ads play on the TV as usual");
  moreEmpty();
}
$("#breaks-switch").addEventListener("click", async () => {
  if (breaks.on === null) return;
  buzz();
  const on = !breaks.on;
  if (await safe(() => rpc("JSONRPC.NotifyAll", { sender: "livingroom.breaks", message: "set", data: { on } })) == null) return;
  breaks.on = on;
  breaks.until = Date.now() + 4000;
  renderBreaks();
  toast(on ? "The TV covers ad breaks again" : "Ad breaks play as usual on the TV");
});

// Ad breaks: the TV's Ad Break Badge service (service.livingroom.ads) keeps
// this up to date and announces every change (Other.ad, see onNotify).
const AD_INFO = "Window(Home).Property(LivingRoom.Ad.Info)";
function parseAd(text) {
  try { return JSON.parse(text || "null"); } catch { return null; }
}
function setAd(info) {
  const on = !!(info && info.ad) && !!np.player;
  if (on === np.ad) return;
  np.ad = on;
  $("#now-ad").hidden = !on;
  $("#now").classList.toggle("is-ad", on);
}

function renderNow(p, item, props, labels = {}) {
  const channel = item.type === "channel";
  const key = [p.playerid, item.type, item.id ?? "", item.file || item.label].join("|");
  const changed = key !== np.key;
  // a radio station: the song and artist it's playing, under the station's logo
  const radio = channel && p.type === "audio";
  const station = cleanLabel(item.label || item.channel);
  const song = radio ? cleanLabel(labels["MusicPlayer.Title"]) : "";
  const artist = radio ? cleanLabel(labels["MusicPlayer.Artist"]) : "";
  const hasSong = !!song && song !== station;
  const title = radio && hasSong ? song : cleanLabel(channel ? item.label || item.channel : item.title || item.label);
  const time = toSecs(props.time), total = toSecs(props.totaltime);
  // YouTube live streams arrive as a "video" with a short sliding window (or
  // one that keeps growing): Kodi says live: false, but the position hovers
  // near the end and even steps back. Spot that, and show it as live.
  if (changed) np.windowed = total > 0 && total <= 120 && /🔴|\bLIVE\b/.test(title);
  else if (!np.windowed && np.last && props.speed >= 1 && performance.now() - np.seekAt > 4000) {
    const gone = (performance.now() - np.last.at) / 1000;
    np.windowed = (np.last.total > 0 && total > np.last.total + 1.5)      // the window keeps growing
      || time < np.last.time - 1.5                                         // or it slides back
      || (total <= 120 && gone >= 3 && time - np.last.time < gone * props.speed - 2.5);   // or holds still
  }
  np.last = { time, total, at: performance.now() };
  // a Live TV channel: the skip buttons change channel instead
  const tv = channel || (!!props.live && /^pvr:\/\//.test(item.file || ""));
  const live = tv || !!props.live || np.windowed;
  np.key = key;
  np.live = live;
  np.tv = tv;
  np.radio = radio;
  np.player = { playerid: p.playerid, channelid: channel ? item.id : null, movieid: item.type === "movie" ? item.id : null,
                playlistid: props.playlistid, position: props.position };
  if (radio && !music) loadMusic();         // for the genre, and the next/previous station
  if (radio && changed) { loadViz(); setTimeout(loadViz, 3000); }   // Shuffle picks one as the station starts
  if (!np.seeking) { np.time = time; np.at = performance.now(); }
  np.total = total;
  np.speed = props.speed;

  const now = $("#now");
  now.classList.remove("is-idle");
  now.classList.toggle("is-live", live);
  now.classList.toggle("is-tv", tv);
  now.classList.toggle("is-radio", radio);
  setText("#now-title", title);
  setText("#now-sub", radio ? (hasSong ? [artist, station].filter(Boolean).join(" · ") : stationGenre(item.id) || "Radio")
    : cleanLabel(channel ? item.title : item.showtitle || item.channel || ""));
  setPlayIcon(props.speed);
  // the skip buttons: the next/previous station in the genre, the channel, or 10 s back and 30 s on
  const back = $("#ctl-back"), fwd = $("#ctl-fwd");
  useIcon(back, radio ? "prev" : tv ? "chev-down" : "back10");
  useIcon(fwd, radio ? "next" : tv ? "chev-up" : "fwd30");
  back.setAttribute("aria-label", radio ? "Previous station" : tv ? "Channel down" : "Back 10 seconds");
  fwd.setAttribute("aria-label", radio ? "Next station" : tv ? "Channel up" : "Forward 30 seconds");
  $("#seek").disabled = live || !props.canseek || !np.total;
  renderStreams(props);

  if (changed) {
    announce("Now playing: " + title);
    setNowArt(item);
    np.epg = null;
    np.plot = cleanLabel(item.plot);
    renderMore();
    refreshQueue();
    if (np.player.channelid) loadEpg(true);
    // a YouTube video sent from this page: remember its title for "Sent recently"
    const vid = /(?:video_id=|[?&]file=)([\w-]{11})(?![\w-])/.exec(item.file || "");
    if (vid && title) nameRecent(vid[1], title);
  } else if (np.player.channelid) loadEpg(false);
  tick();
  markPlaying();
}

function setNowArt(item) {
  const a = item.art || {};
  const url = a.thumb || a["tvshow.fanart"] || a.fanart || a.icon || item.thumbnail || "";
  const now = $("#now"), art = $("#now-art"), img = $("#now-img");
  delete art.dataset.plate;
  if (!url) {
    delete img.dataset.pic;
    img.hidden = true; img.removeAttribute("src");
    now.style.removeProperty("--art");
    art.classList.remove("is-logo");
    return;
  }
  const src = imageUrl(url);
  // a channel whose picture is just its logo: fit it, don't crop it
  let plain = url;
  try { plain = decodeURIComponent(url); } catch { /* keep it as is */ }
  const logo = item.type === "channel" && !/ytimg\.com/i.test(plain) && (!a.thumb || a.thumb === a.icon);
  art.classList.toggle("is-logo", logo);
  now.classList.toggle("no-glow", logo);
  if (img.dataset.pic === src) { if (logo) plate(img, art, url); return; }
  img.dataset.pic = src;
  fetchPic(src).then((u) => {
    if (img.dataset.pic !== src) return;        // something else started meanwhile
    img.src = u;
    img.hidden = false;
    if (logo) plate(img, art, url);
    now.style.setProperty("--art", `url("${u}")`);
  }, () => {
    if (img.dataset.pic !== src) return;
    img.hidden = true; img.removeAttribute("src");
    now.style.removeProperty("--art");
  });
}

function renderIdle() {
  if (np.key === "idle") return;
  Object.assign(np, { key: "idle", player: null, live: false, tv: false, radio: false, windowed: false, last: null,
                      epg: null, plot: "", total: 0, speed: 0, queue: 0, prev: false });
  setAd(null);
  const now = $("#now");
  now.classList.add("is-idle");
  now.classList.remove("is-live", "is-tv", "is-radio");
  setText("#now-title", "Nothing's playing");
  setText("#now-sub", "Choose a channel, a movie or a station.");
  setMeta("", false);
  const img = $("#now-img");
  delete img.dataset.pic;
  img.hidden = true; img.removeAttribute("src");
  now.style.removeProperty("--art");
  $("#now-art").classList.remove("is-logo");
  delete $("#now-art").dataset.plate;
  $("#now-bar").hidden = true;
  useIcon($("#ctl-back"), "back10");
  useIcon($("#ctl-fwd"), "fwd30");
  setPlayIcon(1);
  renderStreams({});
  renderMore();
  markPlaying();
  announce("Nothing's playing");
}

function setPlayIcon(speed) {
  const b = $("#ctl-pp"), paused = speed === 0;
  useIcon(b, paused ? "play" : "pause");
  b.setAttribute("aria-label", paused ? "Play" : "Pause");
}

function setMeta(text, live) {
  const m = $("#now-meta"), sig = (live ? "live|" : "") + text;
  if (m.dataset.sig === sig) return;
  m.dataset.sig = sig;
  m.replaceChildren();
  if (live) m.append(el("span", "live", "Live"));
  if (text) m.append(el("span", null, text));
}

function setSeek(frac, label) {
  const s = $("#seek"), v = Math.round(Math.min(1, Math.max(0, frac)) * 1000);
  if (+s.value !== v) s.value = v;
  s.style.setProperty("--p", v / 10 + "%");
  if (label) s.setAttribute("aria-valuetext", label);
}

// Runs every second: moves the progress along between polls.
function tick() {
  const bar = $("#now-bar");
  if (!np.player) { bar.hidden = true; return; }
  if (np.live) {
    const e = np.epg, t = Date.now();
    if (!e || !(e.end > e.start)) { bar.hidden = true; setMeta(np.radio ? stationGenre(np.player.channelid) || "Radio" : "", true); return; }
    bar.hidden = false;
    setSeek((t - e.start) / (e.end - e.start), `Programme from ${hhmm(e.start)} to ${hhmm(e.end)}`);
    setText("#t-pos", hhmm(e.start));
    setText("#t-end", hhmm(e.end));
    setMeta("", true);
    if (t > e.end + 5000 && t - e.fetched > 15000) loadEpg(true);
    return;
  }
  if (!np.total) { bar.hidden = true; setMeta(np.speed === 0 ? "Paused" : "", false); return; }
  bar.hidden = false;
  if (np.seeking) return;
  const cur = Math.min(np.total, np.time + (np.speed ? ((performance.now() - np.at) / 1000) * np.speed : 0));
  setSeek(cur / np.total, `${fmt(cur)} of ${fmt(np.total)}`);
  setText("#t-pos", fmt(cur));
  setText("#t-end", "−" + fmt(np.total - cur));
  setMeta(np.speed === 0 ? "Paused" : np.speed === 1 ? `Ends at ${hhmm(Date.now() + (np.total - cur) * 1000)}` : "", false);
}

// Live TV: what's on now and next, from the TV guide.
let epgBusy = false;
async function loadEpg(force) {
  const id = np.player && np.player.channelid;
  if (!id || epgBusy) return;
  if (!force && np.epg && np.epg.channelid === id && Date.now() - np.epg.fetched < 60000) return;
  epgBusy = true;
  const r = await safe(() => rpc("PVR.GetChannelDetails", { channelid: id, properties: ["broadcastnow", "broadcastnext"] }), true);
  epgBusy = false;
  const d = r && r.channeldetails;
  if (!d || !np.player || np.player.channelid !== id) return;
  const b = d.broadcastnow, n = d.broadcastnext, t = Date.now();
  if (!b) { np.epg = { channelid: id, fetched: t }; renderMore(); tick(); return; }
  // Work from "seconds in" and the length, so the TV's time zone doesn't matter.
  const parse = (s) => Date.parse(String(s).replace(" ", "T") + "Z");
  const len = parse(b.endtime) - parse(b.starttime);
  const start = t - (b.progress || 0) * 1000;
  np.epg = { channelid: id, fetched: t, start, end: start + (len > 0 ? len : (b.runtime || 0) * 60000),
             plot: cleanLabel(b.plot || b.plotoutline), next: n && n.title ? cleanLabel(n.title) : "" };
  renderMore();
  tick();
}

function renderMore() {
  const e = np.epg, next = $("#now-next");
  next.hidden = !(e && e.next && e.end);
  if (!next.hidden) next.replaceChildren(el("span", "when", "Next at " + hhmm(e.end)), el("span", null, e.next));
  const plot = (np.live && e && e.plot) || np.plot || "";
  const wrap = $("#now-plot-wrap");
  if ($("#now-plot").textContent !== plot) {
    setText("#now-plot", plot);
    wrap.classList.remove("is-open");
    setText("#plot-more", "More");
    $("#plot-more").setAttribute("aria-expanded", "false");
  }
  wrap.hidden = !plot;
  renderQueue();
  checkPlot();
}
// the details card is left out when it would be empty
function moreEmpty() {
  $(".now-more").hidden = ["#pickers", "#breaks-row", "#now-next", "#now-queue", "#now-plot-wrap"].every((s) => $(s).hidden);
}
// "More" only when the description is cut short
function checkPlot() {
  requestAnimationFrame(() => {
    const wrap = $("#now-plot-wrap"), p = $("#now-plot");
    $("#plot-more").hidden = !wrap.classList.contains("is-open") && p.scrollHeight <= p.clientHeight + 2;
  });
}
$("#plot-more").addEventListener("click", () => {
  const wrap = $("#now-plot-wrap"), open = !wrap.classList.contains("is-open");
  wrap.classList.toggle("is-open", open);
  setText("#plot-more", open ? "Less" : "More");
  $("#plot-more").setAttribute("aria-expanded", String(open));
});

// subtitles and audio tracks: a button each, which opens a menu
const tracks = { subs: [], sub: null, auds: [], aud: null };   // sub/aud: the index that's on
function renderStreams(props) {
  const name = (s, kind) => cleanLabel(s.name) || langName(s.language) || `${kind} ${s.index + 1}`;
  tracks.subs = (props.subtitles || []).map((s) => ({ index: s.index, name: name(s, "Subtitles") }));
  tracks.sub = props.subtitleenabled && props.currentsubtitle ? props.currentsubtitle.index : null;
  tracks.auds = (props.audiostreams || []).map((a) => ({ index: a.index, name: name(a, "Audio") }));
  tracks.aud = props.currentaudiostream ? props.currentaudiostream.index : null;
  renderPickers();
}
function renderPickers() {
  const { subs, auds } = tracks;
  $("#pick-sub").hidden = !subs.length;
  $("#pick-audio").hidden = auds.length < 2;
  const showViz = np.radio && !!(viz.list && viz.list.length);
  $("#pick-viz").hidden = !showViz;
  $("#pickers").hidden = !subs.length && auds.length < 2 && !showViz;
  const sub = subs.find((s) => s.index === tracks.sub), aud = auds.find((a) => a.index === tracks.aud) || auds[0];
  setPick($("#pick-sub"), "Subtitles", sub ? sub.name : "Off");
  setPick($("#pick-audio"), "Audio track", aud ? aud.name : "");
  if (showViz) setPick($("#pick-viz"), "Visualizer", vizLabel());
  // the CC button on the compact player: only when there are subtitles to pick
  const cc = $("#now-cc");
  cc.hidden = !subs.length;
  $("#now").classList.toggle("has-cc", !!subs.length);
  cc.dataset.on = String(!!sub);
  cc.setAttribute("aria-label", "Subtitles: " + (sub ? sub.name : "Off"));
  moreEmpty();
  refreshMenu();
}
function setPick(b, kind, value) {
  setText($(".pick-val", b), value);
  b.setAttribute("aria-label", `${kind}: ${value}`);
}
function setSub(index) {          // a track's index, or null for off
  const p = np.player;
  if (!p) return;
  tracks.sub = index;
  renderPickers();
  safe(() => rpc("Player.SetSubtitle", index == null
    ? { playerid: p.playerid, subtitle: "off" }
    : { playerid: p.playerid, subtitle: index, enable: true }));
  soon(pollNow, 400);
}
function setAudio(index) {
  const p = np.player;
  if (!p) return;
  tracks.aud = index;
  renderPickers();
  safe(() => rpc("Player.SetAudioStream", { playerid: p.playerid, stream: index }));
  soon(pollNow, 400);
}

// How subtitles look: Kodi's own subtitle settings, so they apply to everything
// played on the TV, and straight away. The background type goes first: Kodi
// only lets you change the colours that go with the background in use.
const SUB_SIZES = [
  { id: "s", label: "Small", size: 34, px: 14 },
  { id: "m", label: "Medium", size: 42, px: 17 },    // Kodi's default
  { id: "l", label: "Large", size: 52, px: 21 },
  { id: "xl", label: "Extra large", size: 62, px: 25 },
];
const SUB_YELLOW = "FFFFE14D";
const SUB_LOOKS = [
  { id: "classic", label: "Classic", set: [["subtitles.backgroundtype", 0], ["subtitles.colorpick", "FFFFFFFF"],
      ["subtitles.bordercolorpick", "FF000000"], ["subtitles.bordersize", 25]] },
  { id: "yellow", label: "Yellow", set: [["subtitles.backgroundtype", 0], ["subtitles.colorpick", SUB_YELLOW],
      ["subtitles.bordercolorpick", "FF000000"], ["subtitles.bordersize", 25]] },
  { id: "box", label: "Boxed", set: [["subtitles.backgroundtype", 2], ["subtitles.colorpick", "FFFFFFFF"],
      ["subtitles.bgcolorpick", "FF000000"], ["subtitles.bgopacity", 75]] },
  { id: "shadow", label: "Shadow", set: [["subtitles.backgroundtype", 1], ["subtitles.colorpick", "FFFFFFFF"],
      ["subtitles.bordercolorpick", "FF000000"], ["subtitles.bordersize", 8], ["subtitles.shadowcolor", "FF000000"],
      ["subtitles.shadowopacity", 100], ["subtitles.shadowsize", 30]] },
];
const subLook = { size: null, look: null };
async function loadSubLook() {
  const get = (setting) => rpc("Settings.GetSettingValue", { setting }).then((r) => r.value);
  const r = await safe(() => Promise.all(["subtitles.fontsize", "subtitles.backgroundtype", "subtitles.colorpick"].map(get)), true);
  if (!r) return;
  const [size, bg, color] = r, c = String(color).toUpperCase();
  subLook.size = size;
  subLook.look = bg === 2 || bg === 3 ? "box" : bg === 1 ? "shadow"
    : c === "FFFFFFFF" ? "classic" : c === SUB_YELLOW ? "yellow" : null;   // null: set up some other way on the TV
  refreshMenu();
}
async function setSubLook(apply, changes) {
  apply();
  refreshMenu();
  for (const [setting, value] of changes) {
    if (await safe(() => rpc("Settings.SetSettingValue", { setting, value })) === null) { loadSubLook(); return; }
  }
}

function subMenu() {
  if (!tracks.subs.length) return null;
  return { title: "Subtitles", sections: [
    { type: "list", label: "Subtitle track", items: [
      { label: "Off", checked: tracks.sub == null, act: () => setSub(null) },
      ...tracks.subs.map((s) => ({ label: s.name, checked: s.index === tracks.sub, act: () => setSub(s.index) })),
    ] },
    { type: "sizes", title: "Size", items: SUB_SIZES.map((z) => ({
      label: z.label, px: z.px, checked: subLook.size === z.size,
      act: () => setSubLook(() => (subLook.size = z.size), [["subtitles.fontsize", z.size]]) })) },
    { type: "looks", title: "Style", items: SUB_LOOKS.map((l) => ({
      id: l.id, label: l.label, checked: subLook.look === l.id,
      act: () => setSubLook(() => (subLook.look = l.id), l.set) })),
      note: "Size and style change on the TV straight away, for everything you watch." },
  ] };
}
function audioMenu() {
  if (tracks.auds.length < 2) return null;
  return { title: "Audio track", sections: [{ type: "list", label: "Audio track", items: tracks.auds.map((a) => ({
    label: a.name, checked: a.index === (tracks.aud ?? tracks.auds[0].index), act: () => setAudio(a.index) })) }] };
}
$("#pick-sub").addEventListener("click", (e) => { buzz(); openMenu(e.currentTarget, subMenu); loadSubLook(); });
$("#now-cc").addEventListener("click", (e) => { buzz(); openMenu(e.currentTarget, subMenu); loadSubLook(); });
$("#pick-audio").addEventListener("click", (e) => { buzz(); openMenu(e.currentTarget, audioMenu); });
$("#pick-viz").addEventListener("click", (e) => { buzz(); openMenu(e.currentTarget, vizMenu); loadViz(); });

// The TV's music visualizer, while a radio station plays there. The
// Visualizer Shuffle service (service.livingroom.viz) keeps the choice:
// "shuffle" (a different one for each station) or one add-on.
const VIZ_HINTS = {
  "visualization.projectm": "Swirls, tunnels and fractals: 52 looks, a new one every 30 s",
  "visualization.shadertoy": "Glowing rings, galaxies and waves: 13 looks",
  "visualization.spectrum": "Bars in 3D",
  "visualization.waveform": "The sound wave, in rust on navy",
};
const VIZ_MODE = "Window(Home).Property(LivingRoom.Viz.Mode)";
const viz = { list: null, now: "", mode: "" };    // mode: "" when the service isn't on the TV
async function loadViz() {
  const r = await safe(() => Promise.all([
    viz.list ? null : rpc("Addons.GetAddons", { type: "xbmc.player.musicviz", enabled: true, properties: ["name"] }),
    rpc("Settings.GetSettingValue", { setting: "musicplayer.visualisation" }),
    rpc("XBMC.GetInfoLabels", { labels: [VIZ_MODE] }),
  ]), true);
  if (!r) return;
  const order = Object.keys(VIZ_HINTS), rank = (id) => (order.indexOf(id) + 1) || 99;
  if (r[0]) viz.list = (r[0].addons || []).map((a) => ({ id: a.addonid, name: cleanLabel(a.name) })).sort((a, b) => rank(a.id) - rank(b.id));
  viz.now = r[1].value || "";
  viz.mode = r[2][VIZ_MODE] || "";
  renderPickers();
  refreshMenu();
}
const vizName = (id) => ((viz.list || []).find((v) => v.id === id) || {}).name || "";
function vizLabel() {
  return viz.mode === "shuffle" ? "Shuffle" + (vizName(viz.now) ? ` · ${vizName(viz.now)}` : "") : vizName(viz.now) || "Off";
}
function vizMenu() {
  if (!viz.list || !viz.list.length) return null;
  const items = viz.list.map((v) => ({ label: v.name, hint: VIZ_HINTS[v.id] || "",
    checked: viz.mode !== "shuffle" && viz.now === v.id, act: () => setViz(v.id) }));
  if (viz.mode) items.unshift({ label: "Shuffle", hint: "projectM or Shadertoy, a different look for each station", checked: viz.mode === "shuffle", act: () => setViz("shuffle") });
  return { title: "Visualizer", sections: [{ type: "list", label: "Visualizer", items,
    note: "What the TV shows while a radio station plays. It changes on the TV straight away." }] };
}
async function setViz(id) {
  if (viz.mode) {
    // the service sets it, remembers it, and reloads what's on screen
    if (await safe(() => rpc("JSONRPC.NotifyAll", { sender: "livingroom.viz", message: "set", data: { viz: id } })) == null) return;
    viz.mode = id;
    if (id !== "shuffle") viz.now = id;
  } else {
    // no service: set it here, and open the music screen again, which is when Kodi loads it
    if (await safe(() => rpc("Settings.SetSettingValue", { setting: "musicplayer.visualisation", value: id })) == null) return;
    viz.now = id;
    const g = await safe(() => rpc("GUI.GetProperties", { properties: ["currentwindow"] }), true);
    if (g && g.currentwindow && g.currentwindow.id === 12006) {
      await safe(() => rpc("GUI.ActivateWindow", { window: "home" }), true);
      setTimeout(() => safe(() => rpc("GUI.ActivateWindow", { window: "visualisation" }), true), 400);
    }
  }
  renderPickers();
  refreshMenu();
  setTimeout(loadViz, 2500);       // Shuffle picks one a moment later
}

// the queue (Kodi's video playlist)
async function refreshQueue() {
  const p = np.player;
  if (!p || np.live || !(p.playlistid >= 0)) { np.queue = 0; np.prev = false; renderQueue(); return; }
  const r = await safe(() => rpc("Playlist.GetProperties", { playlistid: p.playlistid, properties: ["size"] }), true);
  np.queue = r ? Math.max(0, r.size - (p.position || 0) - 1) : 0;
  np.prev = (p.position || 0) > 0;
  renderQueue();
}
function renderQueue() {
  const q = $("#now-queue");
  q.hidden = !np.queue;
  setText(q, np.queue === 1 ? "1 more in the queue" : `${np.queue} more in the queue`);
  $('#transport [data-act="next"]').hidden = !np.queue;
  $('#transport [data-act="prev"]').hidden = !np.prev;
  $("#send-queue").hidden = !(np.player && !np.live);
  moreEmpty();
}

// ---- player buttons ----------------------------------------------------------------
$("#now").addEventListener("click", (ev) => {
  const b = ev.target.closest("button[data-act]");
  if (b && !b.hasAttribute("data-repeat")) transport(b.dataset.act);
});
async function transport(act) {
  buzz();
  if (act === "mute" || act === "volup" || act === "voldown") { tvVolume(act.replace("vol", "")); return; }
  const p = np.player;
  if (!p) return;
  const id = p.playerid;
  await safe(async () => {
    if (act === "playpause") {
      const r = await rpc("Player.PlayPause", { playerid: id, play: "toggle" });
      if (r && typeof r.speed === "number") {
        np.time = np.time + (np.speed ? ((performance.now() - np.at) / 1000) * np.speed : 0);
        np.at = performance.now();
        np.speed = r.speed;
        setPlayIcon(r.speed);
        tick();
      }
    } else if (act === "stop") {
      await rpc("Player.Stop", { playerid: id });
    } else if (act === "back" || act === "fwd") {
      if (np.radio) {
        await stationStep(act === "back" ? -1 : 1);
      } else if (np.tv) {
        await rpc("Input.ExecuteAction", { action: act === "back" ? "channeldown" : "channelup" });
      } else {
        const d = act === "back" ? SEEK_BACK : SEEK_FWD;
        np.seekAt = performance.now();
        await rpc("Player.Seek", { playerid: id, value: { seconds: d } });
        np.time = Math.max(0, np.time + d);
        tick();
      }
    } else if (act === "prev" || act === "next") {
      await rpc("Player.GoTo", { playerid: id, to: act === "prev" ? "previous" : "next" });
    }
  });
  soon(pollNow, 350);
}

// dragging the progress bar
const seek = $("#seek");
seek.addEventListener("input", () => {
  np.seeking = true;
  const f = seek.value / 1000;
  seek.style.setProperty("--p", f * 100 + "%");
  setText("#t-pos", fmt(f * np.total));
  setText("#t-end", "−" + fmt(np.total * (1 - f)));
});
seek.addEventListener("change", async () => {
  const f = seek.value / 1000, p = np.player;
  if (p && !np.live && np.total) {
    np.time = f * np.total;
    np.at = np.seekAt = performance.now();
    await safe(() => rpc("Player.Seek", { playerid: p.playerid, value: { percentage: f * 100 } }));
  }
  np.seeking = false;
  soon(pollNow, 400);
});

// Volume is the TV's own, over HDMI-CEC: the TV Power add-on's service presses
// the TV's volume up, down or mute key (Kodi itself stays at full volume). The
// TV can't say what its volume is, so there's no level here: it shows its own
// volume bar on screen.
function tvVolume(key) {
  return safe(() => rpc("JSONRPC.NotifyAll", { sender: "livingroom.power", message: "volume", data: { key } }));
}

// Press and hold to repeat (arrows, volume). Fires on touch-down, so it feels
// like a real remote; Enter or Space on a focused button fires it once.
function holdRepeat(btn, fire, every = 140) {
  let wait, again;
  const stop = () => { clearTimeout(wait); clearInterval(again); btn.classList.remove("is-held"); };
  btn.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    e.preventDefault();               // no focus ring, no text selection
    stop();
    fire();
    wait = setTimeout(() => { btn.classList.add("is-held"); again = setInterval(fire, every); }, 420);
  });
  ["pointerup", "pointercancel", "pointerleave"].forEach((t) => btn.addEventListener(t, stop));
  btn.addEventListener("click", (e) => { if (e.detail === 0) fire(); });
  btn.addEventListener("contextmenu", (e) => e.preventDefault());
}
// held: a step every 250 ms, as each takes the TV ~150 ms
$$("#volume [data-repeat], #remote-vol [data-repeat]").forEach((b) => holdRepeat(b, () => transport(b.dataset.act), 250));
$("#rv-mute").addEventListener("click", () => transport("mute"));

// ---- menus: subtitles, audio track, message style ---------------------------------------
// One <dialog> for all of them: a sheet from the bottom on phones, a popover by
// its button on bigger screens. (A <select> can't be styled, and on iPhone it
// opens the system's picker wheel.) A menu is described by a function that
// returns { title, sections }, so it can be redrawn when the TV changes
// something, e.g. a new subtitle track; it's only redrawn when it differs.
const menu = $("#menu"), menuBody = $("#menu-body");
const popover = matchMedia("(min-width: 600px)");
let menuNow = null;                 // { trigger, build, sig }
function openMenu(trigger, build) {
  const m = build();
  if (!m) return;
  if (menu.open) menu.close();
  menuNow = { trigger, build, sig: "" };
  drawMenu(m);
  trigger.setAttribute("aria-expanded", "true");
  menu.classList.toggle("is-pop", popover.matches);
  menu.showModal();
  placeMenu();
  const first = $('[aria-checked="true"]', menuBody) || $("button", menuBody);
  if (first) first.focus({ preventScroll: true });
}
function refreshMenu() {
  if (!menuNow || !menu.open) return;
  const m = menuNow.build();
  if (!m) { menu.close(); return; }
  const btns = $$("button", menuBody), at = btns.indexOf(document.activeElement);
  if (!drawMenu(m)) return;
  if (at >= 0) { const b = $$("button", menuBody)[at]; if (b) b.focus({ preventScroll: true }); }
  placeMenu();
}
function drawMenu(m) {
  const sig = JSON.stringify(m);          // the actions aren't in it, just what shows
  if (sig === menuNow.sig) return false;
  menuNow.sig = sig;
  setText("#menu-title", m.title);
  menuBody.replaceChildren(...m.sections.map(menuSection));
  return true;
}
function menuSection(s) {
  const sec = el("section", "menu-sec");
  if (s.title) sec.append(el("h3", null, s.title));
  const box = el("div", { list: "opts", sizes: "sizes", looks: "looks" }[s.type]);
  box.setAttribute("role", "radiogroup");
  box.setAttribute("aria-label", s.title || s.label || "");
  for (const it of s.items) {
    const b = el("button");
    b.type = "button";
    b.setAttribute("role", "radio");
    b.setAttribute("aria-checked", String(!!it.checked));
    if (s.type === "list") {
      b.className = "opt";
      const check = icon("check");
      check.classList.add("check");
      const text = el("span", "opt-text", it.label);
      if (it.hint) text.append(el("span", "opt-hint", it.hint));
      b.append(text, check);
    } else if (s.type === "sizes") {
      const aa = el("span", null, "Aa");
      aa.style.fontSize = it.px + "px";
      b.setAttribute("aria-label", it.label);
      b.title = it.label;
      b.append(aa);
    } else {                                     // looks: a little video frame with a subtitle on it
      b.className = "look look-" + it.id;
      const scene = el("span", "scene");
      scene.append(el("span", "line", "Hello there!"));
      b.append(scene, el("span", "look-name", it.label));
    }
    b.addEventListener("click", () => { buzz(); it.act(); });
    box.append(b);
  }
  sec.append(box);
  if (s.note) sec.append(el("p", "menu-note", s.note));
  return sec;
}
function placeMenu() {
  if (!menu.open || !menuNow) return;
  if (!menu.classList.contains("is-pop")) { menu.style.left = menu.style.top = ""; return; }
  const r = menuNow.trigger.getBoundingClientRect(), w = menu.offsetWidth, h = menu.offsetHeight, gap = 8, edge = 10;
  // line up with the button's nearer edge; open below it, or above when there's more room there
  let left = r.left + r.width / 2 > innerWidth / 2 ? r.right - w : r.left;
  left = Math.min(Math.max(edge, left), innerWidth - w - edge);
  const below = innerHeight - r.bottom - gap - edge, above = r.top - gap - edge;
  const top = h <= below || below >= above ? Math.min(r.bottom + gap, innerHeight - h - edge) : Math.max(edge, r.top - gap - h);
  menu.style.left = left + "px";
  menu.style.top = top + "px";
}
menu.addEventListener("close", () => {
  if (menuNow) menuNow.trigger.setAttribute("aria-expanded", "false");
  menuNow = null;
});
menu.addEventListener("click", (e) => { if (e.target === menu) menu.close(); });   // outside the menu
$("#menu-close").addEventListener("click", () => menu.close());
// arrows move between the choices in a group, as in a radio group
menu.addEventListener("keydown", (e) => {
  const group = e.target.closest && e.target.closest('[role="radiogroup"]');
  const d = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
  if (!group || !d) return;
  e.preventDefault();
  const btns = $$("button", group), i = btns.indexOf(e.target);
  btns[(i + d + btns.length) % btns.length].focus();
});
document.addEventListener("scroll", () => soon(placeMenu, 0), { capture: true, passive: true });
popover.addEventListener("change", () => { if (menu.open) menu.close(); });

// TV power, over HDMI-CEC: when the TV is off, the power button just turns it
// on. Otherwise (on, or not saying) it opens a dialog (#power-dlg) whose first
// choice turns the TV off (or presses its power button); restarts come below it.
// Kodi's JSON-RPC can't do CEC, so the small script.livingroom.power add-on
// does it (Addons.ExecuteAddon). It also asks the TV whether it's on and leaves
// the answer in a Home window property, which the button shows. Kodi itself
// stays on, so this page keeps working while the TV is off.
const POWER_ADDON = "script.livingroom.power";
const POWER_PROP = "Window(Home).Property(LivingRoom.TVPower)";
let tvPower = "", powerTimers = [];
const tvOff = () => tvPower === "standby" || tvPower === "to-standby";
function setPower(state) {
  tvPower = state || "";
  const b = $("#power"), on = tvPower === "on" || tvPower === "to-on";
  b.dataset.state = tvPower || "unknown";
  b.setAttribute("aria-label", tvOff()
    ? (tvPower === "standby" ? "Turn on the TV. The TV is off" : "Turn on the TV. The TV is turning off")
    : "TV power and restart" + (!tvPower ? "" : on && tvPower.startsWith("to-") ? ". The TV is turning on" : ". The TV is on"));
  b.title = b.getAttribute("aria-label");
  // off: the button turns it on there and then, no dialog
  if (tvOff()) b.removeAttribute("aria-haspopup"); else b.setAttribute("aria-haspopup", "dialog");
  powerChoice();
}
// the dialog's first choice, for the TV as it is now
function powerChoice() {
  const on = tvPower === "on" || tvPower === "to-on", known = !!tvPower;
  $("#power-title").textContent = !known ? "TV power" : on ? "Turn off the TV?" : "Turn on the TV?";
  $("#power-tv").textContent = !known ? "Press the TV's power button" : on ? "Turn off the TV" : "Turn on the TV";
  $("#power-tv-hint").textContent = !known ? "The TV isn't saying whether it's on or off"
    : on ? "Kodi keeps running, so this page still works" : "Wakes it up and switches it over to Kodi";
  $("[data-power]").dataset.state = !known ? "unknown" : on ? "on" : "off";
}
async function readPower() {
  const r = await safe(() => rpc("XBMC.GetInfoLabels", { labels: [POWER_PROP] }), true);
  if (r) setPower(r[POWER_PROP]);
}
// ask the TV (the add-on writes the answer a moment later), then read it
async function askPower() {
  if (document.hidden) return;
  const ok = await safe(() => rpc("Addons.ExecuteAddon", { addonid: POWER_ADDON, params: ["status"] }), true);
  if (ok !== null) setTimeout(readPower, 1500);
}
// "toggle" from the dialog; "on" from the button when the TV is off, so a
// stale state here can never switch it off instead
async function togglePower(how = "toggle") {
  const was = how === "on" ? "standby" : tvPower;
  try {
    await rpc("Addons.ExecuteAddon", { addonid: POWER_ADDON, params: [how] });
  } catch (e) {
    if (!(e instanceof TypeError)) {              // offline: the banner already says so
      toast(/invalid params/i.test(e.message) ? "The TV Power add-on isn't installed on the TV" : e.message);
    }
    return;
  }
  if (was === "on") { setPower("to-standby"); toast("Turning the TV off…"); }
  else if (was === "standby" || was === "to-standby") { setPower("to-on"); toast("Turning the TV on…"); }
  else toast("Pressing the TV's power button…");
  // the add-on records where the TV ends up once it has switched
  powerTimers.forEach(clearTimeout);
  powerTimers = [2500, 6000, 11000, 16000].map((ms) => setTimeout(readPower, ms));
}
// Restart: Kodi alone, or the whole Raspberry Pi, from the same dialog.
// LibreELEC starts Kodi again by itself 2 seconds after it quits
// (kodi.service: Restart=always), so Application.Quit is a restart.
// While it's down, the offline banner says it's restarting, and the page
// reconnects by itself (WebSocket, polling).
const powerDlg = $("#power-dlg");
$("#power").addEventListener("click", () => {
  buzz();
  if (tvOff()) { togglePower("on"); return; }
  powerChoice();
  powerDlg.showModal();
});
powerDlg.addEventListener("click", (e) => { if (e.target === powerDlg) powerDlg.close(); });   // outside it
$("[data-power]", powerDlg).addEventListener("click", () => { buzz(); powerDlg.close(); togglePower(); });
for (const b of $$("[data-restart]", powerDlg)) {
  b.addEventListener("click", () => { buzz(); powerDlg.close(); restartTV(b.dataset.restart); });
}
async function restartTV(kind) {
  const pi = kind === "reboot";
  if (offline) { toast("Can't reach the TV right now"); return; }
  restarting = {
    until: Date.now() + (pi ? 180000 : 90000),
    text: pi ? "Restarting the Raspberry Pi… This page reconnects by itself in a minute or so."
             : "Restarting Kodi… This page reconnects by itself in a few seconds.",
    down: false,
  };
  try {
    await rpc(pi ? "System.Reboot" : "Application.Quit");
  } catch (e) {
    // Kodi can close the connection before it answers: that's it going down.
    if (!(e instanceof TypeError)) { restarting = null; toast(e.message); return; }
  }
  toast(pi ? "Restarting the Raspberry Pi…" : "Restarting Kodi…");
}

// ---- home rows -----------------------------------------------------------------
let groups = null, rowsAt = 0, rowsBusy = false;

async function loadRows(force) {
  const box = $("#rows");
  if (rowsBusy || (!force && Date.now() - rowsAt < 30000 && box.children.length)) return;
  rowsBusy = true;
  rowsAt = Date.now();
  if (!box.children.length) ROWS.forEach((r) => { const row = rowEl(r); row.hidden = r.type === "seasonal"; box.append(row); });
  if (!groups) await loadGroups();
  await Promise.all(ROWS.map((r, i) => fillRow(box.children[i], r)));
  rowsBusy = false;
}
async function loadGroups() {               // Live TV's channel groups, by name
  const g = await safe(() => rpc("PVR.GetChannelGroups", { channeltype: "tv" }), true);
  if (g) { groups = {}; (g.channelgroups || []).forEach((x) => (groups[x.label] = x.channelgroupid)); }
  return groups;
}

function rowEl(r) {
  const row = el("section", "row");
  const head = el("div", "row-head"), nav = el("div", "row-nav");
  const back = el("button", "icon-btn"), on = el("button", "icon-btn");
  back.type = on.type = "button";
  back.append(icon("chev-left")); on.append(icon("chev-right"));
  back.setAttribute("aria-label", `Scroll ${r.title} back`);
  on.setAttribute("aria-label", `Scroll ${r.title} on`);
  nav.append(back, on);
  head.append(el("h2", "row-title", r.title), nav);
  const strip = el("div", "strip");
  for (let i = 0; i < 6; i++) strip.append(el("div", "skeleton" + (r.shape ? " is-" + r.shape : "")));
  row.append(head, strip);
  const step = (d) => strip.scrollBy({ left: d * strip.clientWidth * 0.85, behavior: calm.matches ? "auto" : "smooth" });
  back.addEventListener("click", () => step(-1));
  on.addEventListener("click", () => step(1));
  row.ends = () => {
    const start = strip.scrollLeft < 8, end = strip.scrollLeft + strip.clientWidth > strip.scrollWidth - 8;
    back.disabled = start;
    on.disabled = end;
    strip.classList.toggle("at-end", end);
  };
  strip.addEventListener("scroll", () => requestAnimationFrame(row.ends), { passive: true });
  return row;
}

async function fillRow(row, r) {
  let tiles;
  if (r.type === "continue") {
    const res = await safe(() => rpc("Files.GetDirectory", { directory: CONTINUE, media: "video",
      properties: ["art", "thumbnail", "title", "resume"] }), true);
    if (!res) return;
    tiles = (res.files || []).map(continueTile);
  } else if (r.type === "seasonal") {
    const res = await safe(() => rpc("Files.GetDirectory", { directory: SEASONAL, media: "video",
      properties: ["art", "thumbnail", "title", "year"] }), true);
    if (!res) return;
    const lab = await safe(() => rpc("XBMC.GetInfoLabels", { labels: [SEASONAL_LABEL] }), true);
    const title = lab && cleanLabel(lab[SEASONAL_LABEL]);
    if (!title || !(res.files || []).length) { row.hidden = true; return; }   // off-season
    setRowTitle(row, title);
    fillStrip(row, res.files.map((f) => seasonalTile(f, title)));
    return;
  } else {
    if (!groups) return;                       // couldn't ask yet: keep the placeholders
    const id = groups[r.group];
    if (id == null) { row.hidden = true; return; }
    const res = await safe(() => rpc("PVR.GetChannels", { channelgroupid: id,
      properties: ["icon", "broadcastnow", "hidden"] }), true);
    if (!res) return;
    tiles = (res.channels || []).filter((c) => !c.hidden).map(channelTile);
  }
  fillStrip(row, tiles, r.type === "continue" ? "Channels you watch and videos you start show up here." : "No channels in this group yet.");
}
function fillStrip(row, tiles, empty) {
  row.hidden = false;
  const strip = $(".strip", row), sig = tiles.map((t) => t.key).join("|");
  if (tiles.length && strip.dataset.sig === sig) {
    // same tiles as before: update what's on, keep the scroll position
    tiles.forEach((t, i) => updateTile(strip.children[i], t));
  } else {
    strip.dataset.sig = sig;
    strip.replaceChildren(...(tiles.length ? tiles.map(tileEl) : [el("p", "empty", empty || "Nothing here yet.")]));
    strip.scrollLeft = 0;
  }
  row.ends();
  markPlaying();
}
// Rows that come and go with what's on the TV (movie genres, radio genres): a
// row is kept by its key, so its scroll position survives a refresh.
function syncRows(box, defs) {
  const old = new Map($$(":scope > .row", box).map((r) => [r.dataset.key, r]));
  defs.forEach((d, i) => {
    let row = old.get(d.key);
    if (row) old.delete(d.key);
    else { row = rowEl(d); row.dataset.key = d.key; }
    if (box.children[i] !== row) box.insertBefore(row, box.children[i] || null);
    if (!d.tiles.length && d.hideEmpty) { row.hidden = true; return; }
    fillStrip(row, d.tiles, d.empty);
  });
  old.forEach((r) => r.remove());
}
function placeholderRows(box, shape, titles) {   // while the first answer is on its way
  if (box.children.length) return;
  titles.forEach((title, i) => { const r = rowEl({ title, shape }); r.dataset.key = "_" + i; box.append(r); });
}

function setRowTitle(row, title) {
  setText($(".row-title", row), title);
  const [back, on] = $$(".row-nav button", row);
  back.setAttribute("aria-label", `Scroll ${title} back`);
  on.setAttribute("aria-label", `Scroll ${title} on`);
}
// A seasonal movie plays on the TV; a show opens its episodes.
function seasonalTile(f, season) {
  const art = f.art || {}, show = f.filetype === "directory", name = cleanLabel(f.title || f.label);
  return { key: f.file, name, info: show ? "Series" : f.year ? String(f.year) : "",
           art: art.poster || art.thumb || f.thumbnail || "", cover: true, shape: "poster",
           play: { file: f.file }, open: show ? () => openSeasonalShow(f.file, name, season) : null };
}
async function openSeasonalShow(dir, name, season) {
  buzz();
  const res = await safe(() => rpc("Files.GetDirectory", { directory: dir, media: "video",
    properties: ["art", "thumbnail", "title", "season", "episode"] }));
  if (!res) return;
  const eps = res.files || [];
  if (!eps.length) { toast(`${name} isn't in the ${season} row any more`); return; }
  showGrid(name, eps.map((e) => {
    const art = e.art || {}, title = cleanLabel(e.title || e.label);
    return { key: e.file, name: title, info: e.episode > 0 ? `S${e.season || 1} E${e.episode}` : "",
             art: art.thumb || art.landscape || e.thumbnail || "", cover: true, play: { file: e.file } };
  }));
}
function continueTile(f) {
  const m = /[?&]action=channel&id=(\d+)/.exec(f.file);
  const pct = f.resume && f.resume.total ? (100 * f.resume.position) / f.resume.total : 0;
  const art = f.art || {};
  const thumb = art.thumb || art.landscape || f.thumbnail;
  // a channel whose picture is just its logo: fit it, don't crop it
  // (a YouTube picture is never a logo, even when Kodi uses it as the icon too)
  const logo = !!m && !/ytimg\.com/i.test(thumb || "") && (!thumb || thumb === art.icon || /logo/i.test(thumb));
  return { key: f.file.replace(/[?&]r=[^&]*/, ""), name: cleanLabel(f.label), art: thumb, cover: !logo, pct,
           channelid: m ? +m[1] : null, play: m ? { channelid: +m[1] } : { file: f.file } };
}
function channelTile(c) {
  const b = c.broadcastnow;
  return { key: "ch" + c.channelid, name: cleanLabel(c.label), info: b ? cleanLabel(b.title) : "",
           art: c.icon, cover: /ytimg\.com/i.test(c.icon || ""),   // YouTube channels use a video picture, not a logo
           pct: b ? b.progresspercentage : 0, channelid: c.channelid, play: { channelid: c.channelid } };
}

function tileEl(t) {
  // a station has a star beside its button, so its tile is a box with two buttons in it
  const b = el(t.station ? "div" : "button", "tile" + (t.shape ? " is-" + t.shape : "") + (t.more ? " is-more" : ""));
  const hit = t.station ? el("button", "tile-hit") : b;
  hit.type = "button";
  if (t.channelid) b.dataset.channelid = t.channelid;
  if (t.movieid) b.dataset.movieid = t.movieid;
  if (t.station) b.dataset.station = t.station.name;
  const art = el("div", "art " + (t.cover ? "is-cover" : "is-logo"));
  art.dataset.initials = initials(t.name);
  if (t.more) {
    const box = el("span", "more-box");
    box.append(el("span", "more-n", t.count), el("span", "more-what", t.what));
    art.append(box);
  } else if (t.art) {
    const img = el("img");
    img.alt = "";
    img.decoding = "async";
    img.addEventListener("error", () => { picSeen.unobserve(img); img.remove(); art.classList.add("is-missing"); }, { once: true });
    if (!t.cover) plate(img, art, t.art);
    art.append(img);
    showPic(img, t.art);
  } else art.classList.add("is-missing");
  const bar = el("div", "bar");
  art.append(bar);
  hit.append(art, el("div", "name", t.name), el("div", "info"));
  if (t.station) {
    const star = el("button", "star");
    star.type = "button";
    star.append(icon("star"));
    star.addEventListener("click", () => { buzz(); toggleFav(t.station); });
    b.append(hit, star);
  }
  updateTile(b, t);
  hit.addEventListener("click", () => {
    if (t.open) { t.open(hit); return; }                         // a movie's details, or See all
    if (t.station && listenOn === "phone") { pocketPlay(t.station); return; }
    // tapping what's already on shows the player instead of starting it again
    if (t.channelid && np.player && np.player.channelid === t.channelid) {
      if (wide.matches) toast(`${t.name} is on now`); else setSheet(true);
      return;
    }
    play(t.play, t.name);
  });
  return b;
}
function updateTile(b, t) {
  if (!b || !b.classList.contains("tile")) return;
  const star = $(".star", b);
  if (star && t.station) {
    const on = isFav(t.station.name);
    star.setAttribute("aria-pressed", String(on));
    star.setAttribute("aria-label", `Favourite: ${t.name}`);
    star.title = on ? "Remove from favourites" : "Add to favourites";
  }
  setText($(".info", b), t.info || "");
  $(".info", b).hidden = !t.info;
  const bar = $(".bar", b);
  bar.hidden = !(t.pct > 0);
  bar.style.width = Math.min(100, t.pct || 0) + "%";
}

function markPlaying() {
  const id = np.player && np.player.channelid, mid = np.player && np.player.movieid;
  const here = pocket.station && pocket.station.name;
  $$(".tile[data-channelid], .tile[data-movieid]").forEach((t) => {
    const on = t.dataset.channelid ? !!id && +t.dataset.channelid === id : !!mid && +t.dataset.movieid === mid;
    t.classList.toggle("is-playing", on);
    t.classList.toggle("is-here", !on && !!here && t.dataset.station === here);
    if (on) t.setAttribute("aria-current", "true"); else t.removeAttribute("aria-current");
  });
  $$(".here-badge").forEach((b) => { if (!b.closest(".tile.is-here")) b.remove(); });
  $$(".tile.is-here .art").forEach((a) => { if (!$(".here-badge", a)) a.append(hereBadge()); });
}

async function play(item, name, options) {
  buzz();
  toast(`Starting ${name || "it"}…`);
  const r = await safe(() => rpc("Player.Open", options ? { item, options } : { item }));
  if (r == null) return;
  setTimeout(pollNow, 1200);
  setTimeout(() => loadView(true), 6000);
}

// ---- movies -----------------------------------------------------------------------
let movies = null, moviesAt = 0, moviesLoading = null;
const isPluto = (file) => /\/Pluto TV\//i.test(file || "");   // Pluto's movies have ads; the Internet Archive's don't
function loadMovies(force) {
  if (moviesLoading) return moviesLoading;
  if (!force && movies && Date.now() - moviesAt < 60000) return Promise.resolve(movies);
  placeholderRows($("#rows-movies"), "poster", ["Recently added", "", ""]);
  moviesLoading = safe(() => rpc("VideoLibrary.GetMovies", {
    properties: ["title", "year", "genre", "art", "file", "resume", "dateadded", "lastplayed"],
    sort: { method: "title", ignorearticle: true } }), true)
    .then((r) => {
      moviesLoading = null;
      if (r) { movies = r.movies || []; moviesAt = Date.now(); drawMovies(); }
      return movies || [];
    });
  return moviesLoading;
}
function movieTile(m) {
  const art = m.art || {}, res = m.resume || {};
  return { key: "mv" + m.movieid, movieid: m.movieid, name: cleanLabel(m.title), info: m.year ? String(m.year) : "",
           art: art.poster || art.thumb || art.landscape || "", cover: true, shape: "poster",
           pct: res.total ? (100 * res.position) / res.total : 0, open: (btn) => openMovie(m.movieid, btn) };
}
// the same order all day, a new one tomorrow, so a genre's first 30 change
const today = () => Math.floor((Date.now() - new Date().getTimezoneOffset() * 60000) / 86400000);
function daily(id) { let h = (id * 2654435761 + today() * 40503) >>> 0; h ^= h >>> 15; return Math.imul(h, 2246822519) >>> 0; }
function moreTile(title, tiles, what) {
  return { key: "more:" + title, name: "See all", count: String(tiles.length), what, shape: tiles[0].shape, more: true,
           open: () => showGrid(title, tiles) };
}
function drawMovies() {
  const all = movies.map((m) => ({ m, t: movieTile(m) }));
  const started = all.filter((x) => x.m.resume && x.m.resume.position > 0)
    .sort((a, b) => String(b.m.lastplayed).localeCompare(String(a.m.lastplayed)));
  const recent = [...all].sort((a, b) => String(b.m.dateadded).localeCompare(String(a.m.dateadded)) || b.m.movieid - a.m.movieid);
  const count = new Map();
  movies.forEach((m) => (m.genre || []).forEach((g) => count.set(g, (count.get(g) || 0) + 1)));
  const genres = [...count].filter(([, n]) => n >= MIN_GENRE).sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0])).map(([g]) => g);
  const row = (key, title, list) => {
    const tiles = list.slice(0, ROW_MAX).map((x) => x.t);
    if (list.length > ROW_MAX) tiles.push(moreTile(title, list.map((x) => x.t), "movies"));
    return { key, title, shape: "poster", tiles };
  };
  syncRows($("#rows-movies"), [
    { key: "started", title: "In progress", shape: "poster", tiles: started.map((x) => x.t), hideEmpty: true },
    { ...row("recent", "Recently added", recent.slice(0, 24)), empty: "No movies on the TV yet." },
    ...genres.map((g) => row("g:" + g, g, all.filter((x) => (x.m.genre || []).includes(g))
      .sort((a, b) => daily(a.m.movieid) - daily(b.m.movieid)))),
  ]);
}

// A movie's details, then Play (or Resume) on the TV
const movieDlg = $("#movie");
let movieNow = null;                      // { m, trigger }
async function openMovie(id, trigger) {
  buzz();
  const r = await safe(() => rpc("VideoLibrary.GetMovieDetails", { movieid: id,
    properties: ["title", "year", "genre", "runtime", "rating", "plot", "art", "file", "resume", "playcount", "mpaa"] }));
  const m = r && r.moviedetails;
  if (!m) return;
  movieNow = { m, trigger };
  drawMovie(m);
  if (!movieDlg.open) movieDlg.showModal();
  $("#movie-play").focus({ preventScroll: true });
}
const resumeAt = (m) => (m.resume && m.resume.position > 30 ? m.resume.position : 0);
function drawMovie(m) {
  const art = m.art || {}, mins = Math.round((m.runtime || 0) / 60), pluto = isPluto(m.file);
  const len = !mins ? "" : mins < 60 ? `${mins} min` : `${Math.floor(mins / 60)} h` + (mins % 60 ? ` ${mins % 60} min` : "");
  const rated = cleanLabel(m.mpaa).replace(/^Rated\s*/i, "");
  setText("#movie-title", cleanLabel(m.title));
  setText("#movie-meta", [m.year || "", len, m.rating ? `★ ${m.rating.toFixed(1)}` : "", rated, m.playcount ? "Watched" : ""].filter(Boolean).join(" · "));
  $("#movie-tags").replaceChildren(el("li", "tag " + (pluto ? "is-ads" : "is-free"), pluto ? "Pluto TV · with ads" : "Internet Archive · no ads"),
    ...(m.genre || []).map((g) => el("li", "tag", g)));
  setText("#movie-plot", cleanLabel(m.plot) || "No description.");
  const pos = resumeAt(m);
  setText($("#movie-play span"), pos ? `Resume from ${fmt(pos)}` : "Play");
  $("#movie-restart").hidden = !pos;
  $("#movie-queue").hidden = !(np.player && !np.live);
  // the poster, and the backdrop blurred behind the top of the sheet
  const img = $("#movie-img"), hero = $("#movie-hero"), poster = art.poster || art.thumb || "", back = art.fanart || art.landscape || poster;
  img.hidden = true; img.removeAttribute("src");
  hero.style.removeProperty("background-image");
  const id = String(m.movieid);
  img.dataset.for = hero.dataset.for = id;
  if (poster) fetchPic(imageUrl(poster)).then((u) => { if (img.dataset.for === id) { img.src = u; img.hidden = false; } }, () => {});
  if (back) fetchPic(imageUrl(back)).then((u) => { if (hero.dataset.for === id) hero.style.backgroundImage = `url("${u}")`; }, () => {});
}
function playMovie(resume) {
  if (!movieNow) return;
  const m = movieNow.m;
  movieDlg.close();
  play({ movieid: m.movieid }, cleanLabel(m.title), { resume });
}
$("#movie-play").addEventListener("click", () => playMovie(!!(movieNow && resumeAt(movieNow.m))));
$("#movie-restart").addEventListener("click", () => playMovie(false));
$("#movie-queue").addEventListener("click", async () => {
  const p = np.player;
  if (!movieNow || !p) return;
  buzz();
  const m = movieNow.m;
  const r = await safe(() => rpc("Playlist.Add", { playlistid: p.playlistid >= 0 ? p.playlistid : 1, item: { movieid: m.movieid } }));
  if (r == null) return;
  toast(`${cleanLabel(m.title)} is in the queue`);
  movieDlg.close();
  refreshQueue();
});
$("#movie-close").addEventListener("click", () => movieDlg.close());
movieDlg.addEventListener("click", (e) => { if (e.target === movieDlg) movieDlg.close(); });   // outside the card
movieDlg.addEventListener("close", () => {
  const t = movieNow && movieNow.trigger;
  movieNow = null;
  if (t && t.isConnected) t.focus({ preventScroll: true });
});

// ---- music: radio stations by genre, and the plena mixes -----------------------------
let music = null, musicTv = [], musicAt = 0, musicLoading = null;   // music: [{ name, stations: [{ id, name, icon, genre }] }]
function loadMusic(force) {
  if (musicLoading) return musicLoading;
  if (!force && music && Date.now() - musicAt < 60000) return Promise.resolve(music);
  placeholderRows($("#rows-music"), "square", ["", "", ""]);
  musicLoading = (async () => {
    const g = await safe(() => rpc("PVR.GetChannelGroups", { channeltype: "radio" }), true);
    if (!g) return music;
    // every genre is a channel group; Kodi's own "All channels" group is left out
    const list = (g.channelgroups || []).filter((x) => x.label !== "All channels");
    const res = await safe(() => Promise.all(list.map((x) => rpc("PVR.GetChannels",
      { channelgroupid: x.channelgroupid, properties: ["icon", "hidden"] }))), true);
    if (!res) return music;
    music = list.map((x, i) => ({ name: x.label, stations: (res[i].channels || []).filter((c) => !c.hidden)
      .map((c) => ({ id: c.channelid, name: cleanLabel(c.label), icon: channelIcon(c.icon, "radio"), genre: x.label })) }))
      .filter((x) => x.stations.length);
    if (!groups) await loadGroups();
    musicTv = await Promise.all(MUSIC_TV.map(async (r) => {
      const id = groups && groups[r.group];
      const c = id == null ? null : await safe(() => rpc("PVR.GetChannels", { channelgroupid: id, properties: ["icon", "broadcastnow", "hidden"] }), true);
      return { ...r, channels: c ? (c.channels || []).filter((x) => !x.hidden) : [] };
    }));
    musicAt = Date.now();
    drawMusic();
    radioUrls();                               // ready for a tap on This phone (iPhones play only from the tap itself)
    return music;
  })().finally(() => { musicLoading = null; });
  return musicLoading;
}
// A logo on the TV box itself (a stand-in from scripts/radio): Kodi's web server
// only hands it out by the name it was cached under when the TV showed it.
function channelIcon(icon, kind) {
  return icon && icon.startsWith("/") ? `image://pvrchannel_${kind}@${kodiQuote(icon)}/` : icon || "";
}
function stationTile(s, withGenre) {
  return { key: "ra" + s.id, name: s.name, info: withGenre ? s.genre : "", art: s.icon, cover: false, shape: "square",
           channelid: s.id, play: { channelid: s.id }, station: s };
}
function drawMusic() {
  if (!music) return;
  const all = music.flatMap((g) => g.stations);
  const fav = favs.map((n) => all.find((s) => s.name === n)).filter(Boolean);
  syncRows($("#rows-music"), [
    { key: "fav", title: "Favourites", shape: "square", tiles: fav.map((s) => stationTile(s, true)), hideEmpty: true },
    ...music.map((g) => ({ key: "r:" + g.name, title: g.name, shape: "square", tiles: g.stations.map((s) => stationTile(s)) })),
    ...musicTv.map((r) => ({ key: "tv:" + r.group, title: r.title, tiles: r.channels.map(channelTile), hideEmpty: true })),
  ]);
  updatePocket();
}
function stationGroup(id) { return music && music.find((g) => g.stations.some((s) => s.id === id)); }
function stationGenre(id) { const g = stationGroup(id); return g ? g.name : ""; }
function neighbour(st, d) {                 // the next or previous station in the same genre
  const g = music && music.find((x) => x.name === st.genre);
  if (!g) return null;
  const i = g.stations.findIndex((s) => s.name === st.name);
  return g.stations[(i + d + g.stations.length) % g.stations.length];
}
async function stationStep(d) {             // on the TV
  if (!music) await loadMusic();
  const id = np.player && np.player.channelid, g = stationGroup(id);
  if (!g) { await rpc("Input.ExecuteAction", { action: d < 0 ? "channeldown" : "channelup" }); return; }
  const s = neighbour(g.stations.find((x) => x.id === id), d);
  toast(s.name);
  await rpc("Player.Open", { item: { channelid: s.id } });
}

// favourites: kept on this phone, by the station's name (its channel number can change)
const FAV = "fav-stations";
let favs = (() => { try { return JSON.parse(localStorage.getItem(FAV)) || []; } catch { return []; } })();
const isFav = (name) => favs.includes(name);
function toggleFav(st) {
  const on = !isFav(st.name);
  favs = on ? [...favs, st.name] : favs.filter((n) => n !== st.name);
  try { localStorage.setItem(FAV, JSON.stringify(favs)); } catch { /* private mode */ }
  toast(on ? `${st.name} is in Favourites` : `${st.name} is out of Favourites`);
  drawMusic();
}

// Play on: the TV, or this phone (this computer, with a mouse)
const LISTEN = "listen-on";
const ON_COMPUTER = matchMedia("(hover: hover) and (pointer: fine)").matches;
const HERE = ON_COMPUTER ? "this computer" : "this phone";
document.documentElement.classList.toggle("on-computer", ON_COMPUTER);
$$(".here-name").forEach((e) => setText(e, ON_COMPUTER ? "This computer" : "This phone"));
$("#pocket").setAttribute("aria-label", "Playing on " + HERE);
let listenOn = "tv";
function setListen(where) {
  listenOn = where === "phone" ? "phone" : "tv";
  try { localStorage.setItem(LISTEN, listenOn); } catch { /* private mode */ }
  $$("[data-listen]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.listen === listenOn)));
  const hint = $("#listen-hint");
  setText(hint, listenOn !== "phone" ? "" : ON_COMPUTER ? "Stations play here, on this computer. Plena mixes still play on the TV."
    : "Stations play here, on this phone's speaker or headphones. Plena mixes still play on the TV.");
  hint.hidden = listenOn !== "phone";
  if (listenOn === "phone") radioUrls();      // ready before the first tap (iPhones only play straight from a tap)
}
$$("[data-listen]").forEach((b) => b.addEventListener("click", () => { buzz(); moveTo(b.dataset.listen); }));
// Choosing the other side moves the station that's playing: from the TV to
// here (the TV stops once it plays here), or from here to the TV, after
// asking if the TV is showing something else.
async function moveTo(where) {
  if (where === listenOn) return;
  if (where === "phone") {
    setListen("phone");
    const s = np.radio && np.player && stationById(np.player.channelid);
    if (s) { pocket.handoff = np.player.playerid; pocketPlay(s); }
    return;
  }
  const st = pocket.station;
  if (st && np.player && !np.radio && !(await askTake(st))) return;   // keep it here
  setListen("tv");
  if (st) { pocketStop(); play({ channelid: st.id }, st.name); }
}
function stationById(id) { const g = stationGroup(id); return g ? g.stations.find((s) => s.id === id) : null; }
function askTake(st) {
  const d = $("#take-dlg");
  setText("#take-title", `Switch the TV to ${st.name}?`);
  setText("#take-text", `The TV is playing ${$("#now-title").textContent}. That stops, and ${st.name} moves from ${HERE} to the TV.`);
  d.returnValue = "";
  d.showModal();
  return new Promise((res) => d.addEventListener("close", () => res(d.returnValue === "yes"), { once: true }));
}

// ---- a station on this phone ----------------------------------------------------------
// Two players: a plain one, and one whose sound the page can read for the
// bars. A stream only lets a page read it when it says so (CORS: "cors" in
// radio.json); the second player, given one that doesn't, would play
// silence. Phones always use the plain one: sound routed through the page
// can stop when the phone locks.
const plainAudio = $("#pocket-audio");
const tappedAudio = new Audio();
tappedAudio.preload = "none";
tappedAudio.crossOrigin = "anonymous";
let pocketAudio = plainAudio;
const noTap = new Set();                        // stations that refused after all
const pocket = { station: null, state: "", handoff: null };    // state: loading, playing, paused; handoff: the TV's player to stop
let radioWeb = null, radioWebAt = 0;
async function radioUrls() {
  if (radioWeb && Date.now() - radioWebAt < 3600000) return radioWeb;
  try {
    const r = await fetch(RADIO_WEB, { cache: "no-cache" });
    if (!r.ok) throw new Error(r.status);
    const map = {};
    ((await r.json()).stations || []).forEach((x) => (map[x.name] = { url: x.url, cors: !!x.cors }));
    radioWeb = map;
    radioWebAt = Date.now();
  } catch { /* keep what we had */ }
  return radioWeb;
}
async function pocketPlay(st) {
  buzz();
  // no await when the addresses are here already: an iPhone only plays from the tap itself
  const urls = radioWeb || await radioUrls();
  const s = urls && urls[st.name];
  if (!s) { toast(urls ? `${st.name} can't play on ${HERE} yet` : "Can't get the stations from the TV box"); return; }
  const tap = ON_COMPUTER && s.cors && !noTap.has(st.name) && !!window.AudioContext;
  const player = tap ? tappedAudio : plainAudio;
  if (player !== pocketAudio) { pocketAudio.pause(); pocketAudio.removeAttribute("src"); pocketAudio.load(); pocketAudio = player; }
  if (tap) startAnalyser();
  pocket.station = st;
  pocketAudio.src = s.url;
  setPocket("loading");
  pocketAudio.play().catch((e) => { if (e.name !== "AbortError") pocketFail(); });
}
function pocketFail() {
  const st = pocket.station;
  if (st && pocketAudio === tappedAudio) { noTap.add(st.name); pocketPlay(st); return; }   // try again without the bars' reading
  const moving = pocket.handoff != null;
  pocketStop();
  if (moving) setListen("tv");                 // it stays on the TV
  if (st) toast(`${st.name} doesn't play in this browser.` + (moving ? " It's still on the TV." : " Try it on the TV."));
}
function pocketStop() {
  pocket.handoff = null;
  pocketAudio.pause();
  pocketAudio.removeAttribute("src");
  pocketAudio.load();
  pocket.station = null;
  setPocket("");
}
function pocketToggle() {
  if (!pocket.station) return;
  if (pocket.state === "paused") pocketPlay(pocket.station);   // live radio: start again from now, not from the pause
  else { pocketAudio.pause(); setPocket("paused"); }
}
function pocketStep(d) {
  const s = pocket.station && neighbour(pocket.station, d);
  if (s) pocketPlay(s);
}
function setPocket(state) {
  pocket.state = state;
  updatePocket();
  markPlaying();
  eqUpdate();
  if ("mediaSession" in navigator) navigator.mediaSession.playbackState = state === "playing" || state === "loading" ? "playing" : state ? "paused" : "none";
}
function updatePocket() {
  const st = pocket.station, box = $("#pocket");
  box.hidden = !st;
  document.documentElement.classList.toggle("has-pocket", !!st);
  if (!st) return;
  setText("#pocket-name", st.name);
  setText("#pocket-where", pocket.state === "loading" ? "Tuning in…" : pocket.state === "paused" ? "Paused" : `On ${HERE} · ${st.genre}`);
  const pp = $("#pocket-pp"), paused = pocket.state === "paused";
  useIcon(pp, paused ? "play" : "pause");
  pp.setAttribute("aria-label", paused ? "Play" : "Pause");
  const img = $("#pocket-img"), src = st.icon ? imageUrl(st.icon) : "";
  if (img.dataset.pic !== src) {
    img.dataset.pic = src;
    img.hidden = true;
    if (src) fetchPic(src).then((u) => { if (img.dataset.pic === src) { img.src = u; img.hidden = false; } }, () => {});
  }
  if ("mediaSession" in navigator && window.MediaMetadata) {
    const m = navigator.mediaSession.metadata;
    if (!m || m.title !== st.name) {
      navigator.mediaSession.metadata = new MediaMetadata({ title: st.name, artist: st.genre, album: "Living Room radio",
        artwork: src ? [{ src: new URL(src, location.href).href }] : [] });
    }
  }
}
for (const a of [plainAudio, tappedAudio]) {
  a.addEventListener("playing", () => {
    if (a !== pocketAudio || !pocket.station) return;
    setPocket("playing");
    if (pocket.handoff != null) {             // moved from the TV: it can stop now
      const id = pocket.handoff;
      pocket.handoff = null;
      safe(() => rpc("Player.Stop", { playerid: id }));
      toast(`${pocket.station.name} moved to ${HERE}`);
    }
  });
  a.addEventListener("waiting", () => { if (a === pocketAudio && pocket.station && pocket.state !== "paused") setPocket("loading"); });
  a.addEventListener("error", () => { if (a === pocketAudio && pocket.station && a.getAttribute("src")) pocketFail(); });
}

// The bars: what the station sounds like (computers, streams that allow
// it), or a gentle animation. They move only while it plays here.
let actx = null, analyser = null, eqRaf = 0;
const eqBins = new Uint8Array(32);
const EQ_BANDS = [[1, 3], [3, 6], [6, 11], [11, 20]];   // bass to treble, of 32 bins
function startAnalyser() {                     // from the tap: a browser starts sound only then
  try {
    if (!actx) {
      actx = new AudioContext();
      analyser = actx.createAnalyser();
      analyser.fftSize = 64;
      analyser.smoothingTimeConstant = 0.7;
      actx.createMediaElementSource(tappedAudio).connect(analyser);
      analyser.connect(actx.destination);
    }
    if (actx.state === "suspended") actx.resume();
  } catch { /* no Web Audio: the animation instead */ }
}
function eqLoop() {
  eqRaf = 0;
  const on = pocket.state === "playing" && !document.hidden;
  const real = on && pocketAudio === tappedAudio && !!analyser && !calm.matches;   // reduced motion: still bars
  const root = document.documentElement;
  root.classList.toggle("eq-on", on);
  root.classList.toggle("eq-real", real);
  if (!real) return;
  analyser.getByteFrequencyData(eqBins);
  const levels = EQ_BANDS.map(([a, b]) => { let m = 0; for (let i = a; i < b; i++) m = Math.max(m, eqBins[i]); return Math.max(0.12, m / 255); });
  $$(".eq").forEach((e) => [...e.children].forEach((bar, i) => bar.style.setProperty("--l", levels[i].toFixed(3))));
  eqRaf = requestAnimationFrame(eqLoop);
}
function eqUpdate() { if (!eqRaf) eqLoop(); }
document.addEventListener("visibilitychange", eqUpdate);
calm.addEventListener("change", eqUpdate);
function hereBadge() {
  const b = el("span", "here-badge"), eq = el("span", "eq");
  eq.setAttribute("aria-hidden", "true");
  for (let i = 0; i < 4; i++) eq.append(el("i"));
  b.append(eq, el("span", null, `On ${HERE}`));
  return b;
}
$("#pocket").addEventListener("click", (e) => {
  const b = e.target.closest("[data-pocket]");
  if (!b) return;
  buzz();
  ({ toggle: pocketToggle, stop: pocketStop, prev: () => pocketStep(-1), next: () => pocketStep(1) })[b.dataset.pocket]();
});
if ("mediaSession" in navigator) {       // the lock screen's and headphones' buttons
  const on = (what, fn) => { try { navigator.mediaSession.setActionHandler(what, fn); } catch { /* not this one */ } };
  on("play", () => pocket.station && pocketPlay(pocket.station));
  on("pause", () => pocket.state !== "paused" && pocketToggle());
  on("stop", pocketStop);
  on("previoustrack", () => pocketStep(-1));
  on("nexttrack", () => pocketStep(1));
}

// ---- See all: every movie in a genre ---------------------------------------------------
let gridOpen = false;
function showGrid(title, tiles) {
  buzz();
  setText("#grid-title", title);
  const items = $("#grid-items");
  items.className = "results-grid is-" + (tiles[0] && tiles[0].shape || "wide");
  items.replaceChildren(...tiles.map(tileEl));
  markPlaying();
  if (!gridOpen) history.pushState({ grid: true }, "", location.hash);   // the phone's Back button closes it
  gridOpen = true;
  $("#grid").hidden = !!$("#q").value.trim();
  $("#views").hidden = true;
  window.scrollTo(0, 0);
  $("#grid-back").focus({ preventScroll: true });
}
function closeGrid(fromBack) {
  if (!gridOpen) return;
  gridOpen = false;
  $("#grid").hidden = true;
  $("#views").hidden = !!$("#q").value.trim();
  if (!fromBack && history.state && history.state.grid) history.back();
}
$("#grid-back").addEventListener("click", () => closeGrid());

// ---- search: channels, movies and stations ------------------------------------------
let all = null, allAt = 0, allLoading = null;
const fold = (s) => cleanLabel(s).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
function loadAll() {
  if (all && Date.now() - allAt < 10 * 60000) return Promise.resolve(all);
  if (!allLoading) {
    allLoading = Promise.all([
      safe(() => rpc("PVR.GetChannels", { channelgroupid: "alltv", properties: ["icon", "hidden", "broadcastnow"] }), true),
      loadMovies(), loadMusic(),
    ]).then(([tv]) => {
      allLoading = null;
      const list = [];
      if (tv) (tv.channels || []).filter((c) => !c.hidden).forEach((c) => list.push({ kind: "tv", key: fold(c.label), tile: () => channelTile(c) }));
      (movies || []).forEach((m) => list.push({ kind: "movies", key: fold(m.title), extra: fold((m.genre || []).join(" ")), tile: () => movieTile(m) }));
      (music || []).forEach((g) => g.stations.forEach((s) => list.push({ kind: "music", key: fold(s.name), extra: fold(g.name), tile: () => stationTile(s, true) })));
      if (tv && movies && music) { all = list; allAt = Date.now(); }   // cache only a full answer
      return list;
    });
  }
  return allLoading;
}
const KINDS = { tv: ["Channels", "channel"], movies: ["Movies", "movie"], music: ["Radio", "station"] };
async function search() {
  const q = $("#q"), raw = q.value.trim();
  $("#q-clear").hidden = !q.value;
  $("#results").hidden = !raw;
  $("#views").hidden = !!raw || gridOpen;
  $("#grid").hidden = !!raw || !gridOpen;
  if (!raw) return;
  const words = fold(raw).split(/\s+/).filter(Boolean);
  if (!all) setText("#results-title", "Looking…");
  const list = await loadAll();
  if (q.value.trim() !== raw) return;          // they kept typing
  const found = [];
  for (const x of list) {
    let score = 0;
    for (const w of words) {
      const i = x.key.indexOf(w);
      if (i < 0) { score = -1; break; }
      score += i === 0 ? 3 : /[^a-z0-9]/.test(x.key[i - 1]) ? 2 : 1;   // start of name > start of a word > inside
    }
    // a genre counts too ("jazz", "horror"), below any name that matches
    if (score < 0 && x.extra && words.every((w) => x.extra.includes(w))) score = 0.5;
    if (score > 0) found.push([score, x]);
  }
  found.sort((a, b) => b[0] - a[0] || a[1].key.length - b[1].key.length || a[1].key.localeCompare(b[1].key));
  // a group each for channels, movies and stations: the one you're looking at first
  const order = [view, ...VIEWS.filter((v) => v !== view)];
  const groupsFound = order.map((k) => ({ k, items: found.filter(([, x]) => x.kind === k) })).filter((g) => g.items.length);
  const n = found.length;
  setText("#results-title", !n ? `Nothing called “${raw}”` : n === 1 ? "1 result" : `${n} results`);
  $("#results-hint").hidden = !!n;
  $("#results-grid").replaceChildren(...groupsFound.map(({ k, items }) => {
    const sec = el("section", "result-group"), shown = items.slice(0, 60);
    const [title, one] = KINDS[k];
    sec.append(el("h3", "result-title", `${title} · ${items.length}` + (items.length > shown.length ? `, the first ${shown.length}` : "")));
    const tiles = shown.map(([, x]) => x.tile());
    const grid = el("div", "results-grid is-" + (tiles[0].shape || "wide"));
    grid.setAttribute("aria-label", `${items.length} ${one}${items.length === 1 ? "" : "s"}`);
    grid.append(...tiles.map(tileEl));
    sec.append(grid);
    return sec;
  }));
  markPlaying();
}
$("#q").addEventListener("input", () => soon(search, 120));
$("#q").addEventListener("focus", () => { loadAll(); }, { once: true });
$("#search").addEventListener("submit", (e) => { e.preventDefault(); $("#q").blur(); });
$("#q").addEventListener("keydown", (e) => { if (e.key === "Escape" && $("#q").value) { e.preventDefault(); clearSearch(); } });
function clearSearch() { $("#q").value = ""; search(); $("#q").focus(); }
$("#q-clear").addEventListener("click", clearSearch);

// ---- remote ------------------------------------------------------------------------
function sendKey(method) { buzz(); safe(() => rpc(method)); }
$$("#dpad [data-key]").forEach((b) => {
  if (b.dataset.key === "Input.Select") {
    b.addEventListener("pointerdown", (e) => { if (e.pointerType === "mouse") e.preventDefault(); });
    b.addEventListener("click", () => sendKey("Input.Select"));
  } else holdRepeat(b, () => sendKey(b.dataset.key));
});
// (only keys and windows: the volume row has its own, the TV's, see tvVolume)
$$(".keys button[data-key], .keys button[data-window]").forEach((b) => {
  b.addEventListener("pointerdown", (e) => { if (e.pointerType === "mouse") e.preventDefault(); });
  b.addEventListener("click", () => {
    if (b.dataset.window) { buzz(); safe(() => rpc("GUI.ActivateWindow", { window: b.dataset.window })); }
    else sendKey(b.dataset.key);
  });
});
function flashKey(method) {
  const b = $(`#dpad [data-key="${method}"]`);
  if (!b || $("#dpad").hidden) return;
  b.classList.add("is-flash");
  setTimeout(() => b.classList.remove("is-flash"), 140);
}

// Buttons or a swipe pad, remembered on this device.
const MODE = "remote-mode";
function setMode(mode) {
  if (mode !== "swipe") mode = "buttons";
  $$("[data-mode]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
  $("#dpad").hidden = mode === "swipe";
  $("#swipe").hidden = mode !== "swipe";
  try { localStorage.setItem(MODE, mode); } catch { /* private mode */ }
}
$$("[data-mode]").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));

// The swipe pad: each finger-width of travel is one arrow press, so a long
// drag scrolls a long list; a tap is OK; holding still is Options.
(function swipePad() {
  const pad = $("#swipe"), dot = $("#swipe-dot"), STEP = 44;
  let s = null, hold;
  const place = (e) => { const r = pad.getBoundingClientRect(); dot.style.translate = `${e.clientX - r.left}px ${e.clientY - r.top}px`; };
  const pulse = () => { dot.classList.remove("is-pulse"); void dot.offsetWidth; dot.classList.add("is-pulse"); };
  const dir = (dx, dy) => (Math.abs(dx) > Math.abs(dy) ? (dx > 0 ? "Input.Right" : "Input.Left") : (dy > 0 ? "Input.Down" : "Input.Up"));
  pad.addEventListener("pointerdown", (e) => {
    try { pad.setPointerCapture(e.pointerId); } catch { /* not every pointer can be captured */ }
    s = { x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY, t: performance.now(), moved: false, held: false };
    place(e);
    dot.classList.add("is-on");
    hold = setTimeout(() => { if (s && !s.moved) { s.held = true; sendKey("Input.ContextMenu"); pulse(); } }, 600);
  });
  pad.addEventListener("pointermove", (e) => {
    if (!s) return;
    place(e);
    const dx = e.clientX - s.x, dy = e.clientY - s.y;
    if (Math.hypot(e.clientX - s.x0, e.clientY - s.y0) > 10) clearTimeout(hold);
    if (Math.max(Math.abs(dx), Math.abs(dy)) < STEP) return;
    s.moved = true;
    sendKey(dir(dx, dy));
    pulse();
    s.x = e.clientX; s.y = e.clientY;
  });
  const end = (e) => {
    if (!s) return;
    clearTimeout(hold);
    if (e.type === "pointerup" && !s.moved && !s.held) {
      const dx = e.clientX - s.x0, dy = e.clientY - s.y0;
      if (Math.hypot(dx, dy) < 12) { sendKey("Input.Select"); pulse(); }
      else if (performance.now() - s.t < 350) { sendKey(dir(dx, dy)); pulse(); }   // a short flick
    }
    s = null;
    dot.classList.remove("is-on");
  };
  pad.addEventListener("pointerup", end);
  pad.addEventListener("pointercancel", end);
})();

// Text typed here shows up in the TV's text box as you type; Send confirms it.
function liveText(input) {
  let busy = false, sent = null;
  const push = async () => {
    if (busy || input.value === sent) return;
    busy = true;
    sent = input.value;
    await safe(() => rpc("Input.SendText", { text: sent, done: false }), true);
    busy = false;
    if (input.value !== sent) push();
  };
  input.addEventListener("input", push);
  return { reset() { sent = null; } };
}
const typeLive = liveText($("#type-text"));
$("#type-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = $("#type-text");
  if (!input.value) return;
  const ok = await safe(() => rpc("Input.SendText", { text: input.value, done: true }));
  if (ok !== null) { toast("Sent to the TV"); input.value = ""; typeLive.reset(); }
});

// The TV asked for text: open a box here, with the phone's own keyboard.
const kbd = $("#kbd"), kbdText = $("#kbd-text"), kbdLive = liveText(kbdText);
function openKeyboard(data) {
  setText("#kbd-title", cleanLabel(data.title) || "The TV wants some text");
  kbdText.type = data.type === "password" ? "password" : "text";
  kbdText.inputMode = data.type === "number" || data.type === "seconds" ? "numeric" : data.type === "ip" ? "decimal" : "text";
  kbdText.value = data.value || "";
  kbdLive.reset();
  if (!kbd.open) kbd.showModal();
  kbdText.focus();
}
$("#kbd-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const ok = await safe(() => rpc("Input.SendText", { text: kbdText.value, done: true }));
  if (ok !== null) { kbd.close(); toast("Sent to the TV"); }
});
$("#kbd-close").addEventListener("click", () => kbd.close());

// A computer's keyboard drives the TV whenever the remote is on screen.
document.addEventListener("keydown", (e) => {
  if (menu.open) return;                         // the menu handles its own keys (Escape closes it)
  if (e.composedPath().includes($("#chat-host"))) return;    // typing in the chat (its keys come from its shadow root)
  if (e.key === "Escape" && sheetOpen) { e.preventDefault(); setSheet(false); return; }
  if (e.ctrlKey || e.metaKey || e.altKey || e.isComposing || e.repeat && e.key === " ") return;
  if (kbd.open || powerDlg.open || sheetOpen || !(wide.matches || shell.dataset.tab === "remote")) return;
  const t = e.target;
  if (t.closest && t.closest("input, textarea, select, [contenteditable='true']")) return;
  if ((e.key === "Enter" || e.key === " ") && t.closest && t.closest("button, a")) return;
  const keys = { ArrowUp: "Input.Up", ArrowDown: "Input.Down", ArrowLeft: "Input.Left", ArrowRight: "Input.Right",
                 Enter: "Input.Select", Backspace: "Input.Back", Escape: "Input.Back",
                 c: "Input.ContextMenu", i: "Input.Info", h: "Input.Home" };
  const acts = { " ": "playpause", "+": "volup", "=": "volup", "-": "voldown", m: "mute", x: "stop" };
  const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
  if (keys[k]) { e.preventDefault(); sendKey(keys[k]); flashKey(keys[k]); }
  else if (acts[k]) { e.preventDefault(); transport(acts[k]); }
  else if (k === "g") { e.preventDefault(); safe(() => rpc("GUI.ActivateWindow", { window: "tvguide" })); }
});

// ---- send a link, or a message ------------------------------------------------------
// Which link goes where, and the platforms: links.js, shared with the chat.
const { youtubeId, fullUrl, platformOf, PLATFORMS, LINK_ADDON, SC_ADDON } = Links;
const SEND_HINT = "Paste a link from any of these, or a direct video link.";
const CHAT_ADDON = "webinterface.livingroom.chat";
const PAD_ADDON = "webinterface.livingroom.pad";
const addons = { [LINK_ADDON]: false, [SC_ADDON]: false, [CHAT_ADDON]: false, [PAD_ADDON]: false };
let addonsKnown = false;
// Which helpers the TV has (asked once it answers): without them, links go
// straight to Kodi as before. The Chat tab and the gamepad button show only
// with their pages.
async function checkAddons() {
  await Promise.all(Object.keys(addons).map(async (addonid) => {
    const r = await safe(() => rpc("Addons.GetAddonDetails", { addonid, properties: ["enabled"] }), true);
    addons[addonid] = !!(r && r.addon && r.addon.enabled);
  }));
  addonsKnown = !offline;           // the TV didn't answer: ask again when it's back (setOffline)
  $("#chat-tab").hidden = !addons[CHAT_ADDON];
  $("#pad-link").hidden = !addons[PAD_ADDON];
  if (addons[CHAT_ADDON]) loadChat();
  else if (addonsKnown && shell.dataset.tab === "chat") showTab("home");
}

// ---- the chat tab ------------------------------------------------------------------
// The living room chat lives in its own add-on, which also gives guests a page
// of its own (the TV's QR code). Here it's a tab: chat.js, from that add-on,
// draws it in #chat-host (a shadow root, so neither page's styles reach the
// other's). It loads with the page, for the count on the tab, and shares this
// page's WebSocket. Who you are and what you've read are in this browser's
// localStorage, the same for both pages (they're on the same address).
const CHAT_JS = "/addons/" + CHAT_ADDON + "/chat.js";
let chat = null, chatLoading = null;
function loadChat() {
  if (chatLoading) return chatLoading;
  $("#chat-fail").hidden = true;
  chatLoading = new Promise((resolve, reject) => {
    const s = document.createElement("script");
    s.src = CHAT_JS;
    s.onload = resolve;
    s.onerror = () => { s.remove(); reject(new Error("chat.js")); };
    document.head.append(s);
  }).then(() => LivingRoomChat.mount($("#chat-host"), {
    active: shell.dataset.tab === "chat",
    live: () => wsOk,
    toast,
    play: playFromChat,
    onUnread: showChatCount,
    onCompose: (on) => document.documentElement.classList.toggle("chat-typing", on),
  })).then((c) => {
    chat = c;
    chat.setActive(shell.dataset.tab === "chat");
  }).catch(() => {
    chatLoading = null;
    $("#chat-fail").hidden = false;
  });
  return chatLoading;
}
$("#chat-retry").addEventListener("click", loadChat);
// new messages from others, on the tab
function showChatCount(n) {
  const c = $("#chat-count");
  c.textContent = n > 99 ? "99+" : String(n);
  c.hidden = !n;
  $("#chat-tab").setAttribute("aria-label", n ? `Chat, ${n} new` : "Chat");
}
// Play on TV and Queue under a link in the chat: as from Send (it lands in Sent recently)
function playFromChat(raw, queue) {
  if (queue && np.live) { toast("Live TV is on, and it has no queue. Tap Play on TV to switch."); return; }
  sendUrl(raw, queue ? "queue" : "play");
}
function brandIcon(p) {
  const s = icon("link");
  $("use", s).setAttribute("href", "#b-" + p.id);
  s.classList.add("brand");
  s.style.setProperty("--brand", p.color);
  return s;
}

// The strip: the pasted link's platform lights up, and the line under it says
// what plays from there. Tapping a logo shows its line too.
let shownPlatform = null;
function showPlatform(p) {
  shownPlatform = p;
  $$("#platforms .platform").forEach((b) => {
    const on = !!p && b.dataset.id === p.id;
    b.classList.toggle("is-on", on);
    b.setAttribute("aria-pressed", String(on));
  });
  const ic = $("#send-ic");
  $("use", ic).setAttribute("href", p ? "#b-" + p.id : "#i-link");
  ic.style.setProperty("--brand", p ? p.color : "");
  ic.classList.toggle("is-on", !!p);
  setText("#send-hint", p ? p.hint : SEND_HINT);
}
function renderPlatforms() {
  $("#platforms").replaceChildren(...PLATFORMS.map((p) => {
    const li = el("li"), b = el("button", "platform");
    b.type = "button";
    b.dataset.id = p.id;
    b.style.setProperty("--brand", p.color);
    b.setAttribute("aria-pressed", "false");
    b.append(brandIcon(p), el("span", null, p.name));
    b.addEventListener("click", () => { buzz(); showPlatform(shownPlatform === p ? platformOf($("#send-url").value) : p); });
    li.append(b);
    return li;
  }));
  showPlatform(null);
}
$("#send-url").addEventListener("input", (e) => showPlatform(platformOf(e.target.value)));

// What Kodi should open for a link, or null (and says why) when it can't.
function fileFor(url, p) {
  const t = Links.target(url, addons);
  if (t.platform) showPlatform(t.platform);
  if (t.error) { toast(t.error); return null; }
  return t;
}
// Returns false (and says why) when it isn't a link we can play.
function sendUrl(raw, mode = "play") {
  const url = fullUrl(raw);
  if (!url) return false;
  if (!/^https?:\/\//i.test(url)) { toast("That doesn't look like a link. Paste the whole address."); return false; }
  const p = platformOf(url), target = fileFor(url, p);
  if (!target) return false;
  saveRecent({ url, id: youtubeId(url) });
  if (mode === "queue" && np.player && !np.live) {
    safe(() => rpc("Playlist.Add", { playlistid: np.player.playlistid >= 0 ? np.player.playlistid : 1, item: { file: target.file } }))
      .then((r) => { if (r != null) { toast("Added to the queue"); refreshQueue(); } });
  } else play({ file: target.file }, target.what);
  return true;
}
function sent() { $("#send-url").value = ""; showPlatform(null); }
$("#send-form").addEventListener("submit", (e) => {
  e.preventDefault();
  if (sendUrl($("#send-url").value)) sent();
});
$("#send-queue").addEventListener("click", () => { if (sendUrl($("#send-url").value, "queue")) sent(); });
renderPlatforms();
checkAddons();

// "Sent recently" stays in this browser, not on the TV.
const RECENT = "recent";
function loadRecent() {
  let list;
  try { list = JSON.parse(localStorage.getItem(RECENT) || "[]"); } catch { list = []; }
  return (Array.isArray(list) ? list : [])
    .map((r) => (typeof r === "string" ? { url: r, id: youtubeId(r) } : r))     // older versions kept plain links
    .filter((r) => r && r.url);
}
function storeRecent(list) {
  try { localStorage.setItem(RECENT, JSON.stringify(list.slice(0, 12))); } catch { /* full or private */ }
  renderRecent();
}
function saveRecent(entry) {
  const list = loadRecent(), old = list.find((r) => r.url === entry.url);
  storeRecent([{ ...old, ...entry }, ...list.filter((r) => r.url !== entry.url)]);
}
function nameRecent(id, title) {
  const list = loadRecent();
  let changed = false;
  list.forEach((r) => { if (r.id === id && r.title !== title) { r.title = title; changed = true; } });
  if (changed) storeRecent(list);
}
function prettyUrl(u) { return u.replace(/^https?:\/\/(www\.)?/i, ""); }
// What to call a link before (or without) the TV telling us its title
function linkName(r) {
  if (r.title) return r.title;
  if (r.id) return "YouTube video";
  const p = platformOf(r.url);
  if (p) return p.name;
  try {
    const u = new URL(r.url), file = decodeURIComponent(u.pathname.split("/").filter(Boolean).pop() || "");
    return file || u.hostname.replace(/^www\./, "");
  } catch { return prettyUrl(r.url); }
}
function renderRecent() {
  const list = loadRecent();
  $("#recent-empty").hidden = !!list.length;
  $("#recent").replaceChildren(...list.map((r) => {
    const li = el("li"), thumb = el("div", "recent-thumb"), text = el("div");
    if (r.id) {
      const img = el("img");
      img.alt = "";
      img.addEventListener("error", () => { picSeen.unobserve(img); img.replaceWith(icon("link")); }, { once: true });
      thumb.append(img);
      showPic(img, `https://i.ytimg.com/vi/${r.id}/mqdefault.jpg`);
    } else {
      const p = platformOf(r.url);
      thumb.append(p ? brandIcon(p) : icon("link"));
    }
    text.append(el("span", "recent-title", linkName(r)), el("span", "recent-url", prettyUrl(r.url)));
    const again = el("button", "icon-btn play"), rm = el("button", "icon-btn");
    again.type = rm.type = "button";
    again.append(icon("play"));
    rm.append(icon("x"));
    again.setAttribute("aria-label", "Play again: " + linkName(r));
    rm.setAttribute("aria-label", "Remove from the list");
    again.addEventListener("click", () => sendUrl(r.url));
    rm.addEventListener("click", () => storeRecent(loadRecent().filter((x) => x.url !== r.url)));
    li.append(thumb, text, again, rm);
    return li;
  }));
}

// ---- messages on the TV ----------------------------------------------------------
// Three levels in the corner (Kodi's GUI.ShowNotification, each with its own
// icon, title and time on screen), or full screen until someone presses OK,
// which JSON-RPC can't do, so the small script.livingroom.message add-on does it.
// The style picked last is remembered in this browser.
const MSG_ADDON = "script.livingroom.message";
const MSG_STYLES = [
  { id: "info", label: "Info", icon: "info", hint: "In the corner of the TV for 10 seconds.",
    show: { title: "Message", image: "info", displaytime: 10000 } },
  { id: "headsup", label: "Heads-up", icon: "warn", hint: "In the corner of the TV for 15 seconds, with a warning sign.",
    show: { title: "Heads-up", image: "warning", displaytime: 15000 } },
  { id: "urgent", label: "Urgent", icon: "bell", hint: "In the corner of the TV for 30 seconds, in red.",
    show: { title: "Urgent", image: "error", displaytime: 30000 } },
  { id: "screen", label: "Full screen", icon: "tv", hint: "In the middle of the TV until someone presses OK on the remote." },
];
const MSG_STYLE = "msgStyle", MSG_RECENT = "recentMessages";
let msgStyle = MSG_STYLES.find((m) => m.id === localStorage.getItem(MSG_STYLE)) || MSG_STYLES[0];
function renderMsgStyle() {
  const b = $("#msg-style");
  useIcon(b, msgStyle.icon);
  setPick(b, "Message style", msgStyle.label);
  setText("#msg-hint", msgStyle.hint);
}
function msgMenu() {
  return { title: "Message style", sections: [{ type: "list", label: "Message style", items: MSG_STYLES.map((m) => ({
    label: m.label, hint: m.hint, checked: m.id === msgStyle.id,
    act: () => {
      msgStyle = m;
      try { localStorage.setItem(MSG_STYLE, m.id); } catch { /* full or private */ }
      renderMsgStyle();
      menu.close();
    } })) }] };
}
$("#msg-style").addEventListener("click", (e) => { buzz(); openMenu(e.currentTarget, msgMenu); });

// The last few messages, as chips under the box: a tap puts one back in the box.
function loadMsgs() {
  try { const l = JSON.parse(localStorage.getItem(MSG_RECENT) || "[]"); return Array.isArray(l) ? l.filter((t) => typeof t === "string") : []; }
  catch { return []; }
}
function storeMsgs(list) {
  try { localStorage.setItem(MSG_RECENT, JSON.stringify(list.slice(0, 5))); } catch { /* full or private */ }
  renderMsgs();
}
// Each chip has an × to forget that message; "Clear" forgets them all.
function renderMsgs() {
  const list = loadMsgs(), box = $("#msg-recent");
  box.hidden = !list.length;
  const chips = list.map((t) => {
    const chip = el("span", "chip"), use = el("button", "chip-text", t), rm = el("button", "chip-x");
    use.type = rm.type = "button";
    use.setAttribute("aria-label", "Use again: " + t);
    use.addEventListener("click", () => { buzz(); const i = $("#msg-text"); i.value = t; i.focus(); });
    rm.append(icon("x"));
    rm.setAttribute("aria-label", "Forget: " + t);
    rm.addEventListener("click", () => { buzz(); storeMsgs(loadMsgs().filter((x) => x !== t)); });
    chip.append(use, rm);
    return chip;
  });
  const clear = el("button", "link-btn msg-clear", "Clear");
  clear.type = "button";
  clear.setAttribute("aria-label", "Forget all recent messages");
  clear.addEventListener("click", () => { buzz(); storeMsgs([]); toast("Recent messages cleared"); });
  box.replaceChildren(...chips, clear);
}

async function showMessage(text, style) {
  // Wake the screensaver first, so the message isn't hidden behind it (any
  // Input.* call does; "noop" does nothing else).
  await safe(() => rpc("Input.ExecuteAction", { action: "noop" }), true);
  if (style.id === "screen") {
    try {
      // URL-encoded: Kodi splits add-on parameters at commas
      await rpc("Addons.ExecuteAddon", { addonid: MSG_ADDON, params: [text, "Message"].map(encodeURIComponent) });
      return true;
    } catch (e) {
      if (!(e instanceof TypeError)) toast(/invalid params/i.test(e.message) ? "The TV Message add-on isn't installed on the TV" : e.message);
      return false;
    }
  }
  return (await safe(() => rpc("GUI.ShowNotification", { ...style.show, message: text }))) !== null;
}
$("#msg-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = $("#msg-text"), text = input.value.trim();
  if (!text) return;
  buzz();
  if (!(await showMessage(text, msgStyle))) return;
  toast(tvPower === "standby" ? "Sent, but the TV is off"
    : msgStyle.id === "screen" ? "On the TV until someone presses OK" : "Shown on the TV");
  input.value = "";
  storeMsgs([text, ...loadMsgs().filter((t) => t !== text)]);
});
renderMsgStyle();
renderMsgs();

// ---- live updates from the TV -------------------------------------------------------
let ws = null, wsOk = false, wsTries = 0, wsTimer;
function connectWs() {
  if (!("WebSocket" in window) || document.hidden || (ws && ws.readyState <= 1)) return;
  clearTimeout(wsTimer);
  try { ws = new WebSocket(`ws://${location.hostname}:${WS_PORT}/jsonrpc`); } catch { return; }
  ws.onopen = () => { wsOk = true; wsTries = 0; if (chat) chat.resync(); };
  ws.onmessage = (ev) => {
    let m;
    try { m = JSON.parse(ev.data); } catch { return; }
    if (!m || !m.method) return;
    if (m.params && m.params.sender === "livingroom.chat") {
      if (chat) chat.notify(m.method, m.params.data);
    } else if (m.params && m.params.sender === "livingroom.ads") {
      if (m.method === "Other.ad") setAd(m.params.data);
    } else if (m.params && m.params.sender === "livingroom.breaks") {
      if (m.method === "Other.state") setBreaks(m.params.data, true);
    } else onNotify(m.method, (m.params && m.params.data) || {});
  };
  ws.onclose = () => {
    wsOk = false;
    ws = null;
    if (!document.hidden) wsTimer = setTimeout(connectWs, Math.min(30000, 2000 * 2 ** wsTries++));
  };
}
function onNotify(method, data) {
  if (method.startsWith("Player.")) {
    if (method === "Player.OnSeek") np.seekAt = performance.now();
    soon(pollNow, 120);
    if (method === "Player.OnStop") setTimeout(() => { moviesAt = 0; loadView(true); }, 4000);   // Continue watching, In progress update ~3 s after
  } else if (method.startsWith("Playlist.")) soon(refreshQueue, 200);
  else if (method === "Input.OnInputRequested") openKeyboard(data);
  else if (method === "Input.OnInputFinished") { if (kbd.open) kbd.close(); }
  else if (method === "System.OnQuit" || method === "System.OnRestart" || method === "System.OnSleep") setOffline(true);
}

// polling: the fallback without the WebSocket, and the clock for progress with it
let pollTimer;
async function pollLoop() {
  clearTimeout(pollTimer);
  await pollNow();
  pollTimer = setTimeout(pollLoop, wsOk ? 5000 : 2000);
}

// ---- header: name, weather, clock -------------------------------------------------
async function loadInfo(tries = 0) {
  const r = await safe(() => rpc("XBMC.GetInfoLabels",
    { labels: ["System.FriendlyName", "Weather.Temperature", "Weather.Conditions"] }), true);
  if (!r) return;
  const ready = (v) => v && !/busy/i.test(v);         // Kodi answers "Busy" while it looks things up
  const name = r["System.FriendlyName"];
  if (ready(name)) { setText("#tv-name", name); document.title = name; }
  const temp = r["Weather.Temperature"], cond = r["Weather.Conditions"];
  if (ready(temp) && ready(cond)) {
    const w = $("#weather");
    w.replaceChildren(el("b", null, temp.replace(/\s+/g, "")), el("span", "cond", " " + cond));
    w.hidden = false;
  } else if (tries < 3) setTimeout(() => loadInfo(tries + 1), 4000);
}
function clock() {
  const c = $("#clock"), d = new Date();
  setText(c, hhmm(d));
  c.dateTime = d.toISOString();
}

// ---- start ---------------------------------------------------------------------
function init() {
  let mode = null, saved = null, listen = null;
  try { mode = localStorage.getItem(MODE); saved = localStorage.getItem(VIEW_KEY); listen = localStorage.getItem(LISTEN); } catch { /* private mode */ }
  setMode(mode);
  setView(saved, true);
  setListen(listen);
  renderRecent();
  clock();
  setInterval(clock, 15000);
  loadInfo();
  setInterval(loadInfo, 15 * 60000);
  readPower();
  askPower();
  setInterval(askPower, 60000);
  $("#retry").addEventListener("click", () => { pollNow(); loadView(true); connectWs(); });
  const shared = new URLSearchParams(location.search).get("send");    // ?send=<link>
  if (shared) {
    history.replaceState(null, "", location.pathname + "#send");
    showTab("send");
    sendUrl(shared);
  } else showTab(location.hash.slice(1) || (wide.matches ? "home" : "remote"));   // phones open on the remote
  applyFull();
  connectWs();
  pollLoop();
  setInterval(tick, 1000);
  let resizeTimer;
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => { $$(".row").forEach((r) => r.ends && r.ends()); checkPlot(); }, 150);
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    pollNow();
    askPower();
    connectWs();
    const tab = shell.dataset.tab;
    if (tab !== "chat" && (tab !== "send" || wide.matches)) loadView(true);
  });
}
init();
