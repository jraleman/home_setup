/* Living Room TV remote. Talks to Kodi over JSON-RPC on the same address
   (http://<tv>:8080/jsonrpc), so it needs no configuration. When Kodi also
   allows remote control from other systems, it listens on Kodi's WebSocket
   (port 9090) too: the player updates the moment something changes, and the
   phone's keyboard opens by itself when the TV asks for text. */
"use strict";

// Home rows, top to bottom: Continue watching, then Live TV channel groups
// (by their name in Kodi; the row title can differ).
const ROWS = [
  { title: "Continue watching", type: "continue" },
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
const TABS = ["home", "remote", "send"];
const scrollMemo = {};
function showTab(name) {
  if (!TABS.includes(name)) name = "home";
  const was = shell.dataset.tab;
  if (was !== name) scrollMemo[was] = window.scrollY;
  shell.dataset.tab = name;
  if (location.hash !== "#" + name) history.replaceState(history.state, "", "#" + name);
  const shown = wide.matches && name === "remote" ? "home" : name;   // the remote is always on screen when wide
  $$(".tabs button").forEach((b) => {
    if (b.dataset.tab === shown) b.setAttribute("aria-current", "page");
    else b.removeAttribute("aria-current");
  });
  if (shown === "home") loadRows();
  if (was !== name) window.scrollTo(0, scrollMemo[name] || 0);
}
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
  windowed: false, last: null, seekAt: 0,   // spotting live streams that say they aren't
  time: 0, total: 0, speed: 0, at: 0,     // seconds; at = when time was read
  epg: null,             // live TV: the programme now and next
  plot: "",
  queue: 0, prev: false, // playlist items after/before this one
  vol: { volume: 0, muted: false },
  seeking: false, volDrag: false,
};

let pollSeq = 0;
async function pollNow() {
  if (document.hidden) return;
  const seq = ++pollSeq;
  const players = await safe(() => rpc("Player.GetActivePlayers"), true);
  if (!players || seq !== pollSeq) return;
  const p = players.find((x) => x.type === "video") || players[0];
  if (!p) { renderIdle(); return; }
  const res = await safe(() => Promise.all([
    rpc("Player.GetItem", { playerid: p.playerid,
      properties: ["title", "showtitle", "channel", "art", "thumbnail", "file", "plot"] }),
    rpc("Player.GetProperties", { playerid: p.playerid,
      properties: ["time", "totaltime", "speed", "live", "canseek", "playlistid", "position",
                   "subtitleenabled", "currentsubtitle", "subtitles", "currentaudiostream", "audiostreams"] }),
  ]), true);
  if (!res || seq !== pollSeq) return;
  renderNow(p, res[0].item, res[1]);
}

function renderNow(p, item, props) {
  const channel = item.type === "channel";
  const key = [p.playerid, item.type, item.id ?? "", item.file || item.label].join("|");
  const changed = key !== np.key;
  const title = cleanLabel(channel ? item.label || item.channel : item.title || item.label);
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
  np.player = { playerid: p.playerid, channelid: channel ? item.id : null,
                playlistid: props.playlistid, position: props.position };
  if (!np.seeking) { np.time = time; np.at = performance.now(); }
  np.total = total;
  np.speed = props.speed;

  const now = $("#now");
  now.classList.remove("is-idle");
  now.classList.toggle("is-live", live);
  now.classList.toggle("is-tv", tv);
  setText("#now-title", title);
  setText("#now-sub", cleanLabel(channel ? item.title : item.showtitle || item.channel || ""));
  setPlayIcon(props.speed);
  const back = $("#ctl-back"), fwd = $("#ctl-fwd");
  useIcon(back, tv ? "chev-down" : "back10");
  useIcon(fwd, tv ? "chev-up" : "fwd30");
  back.setAttribute("aria-label", tv ? "Channel down" : "Back 10 seconds");
  fwd.setAttribute("aria-label", tv ? "Channel up" : "Forward 30 seconds");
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
  Object.assign(np, { key: "idle", player: null, live: false, tv: false, windowed: false, last: null,
                      epg: null, plot: "", total: 0, speed: 0, queue: 0, prev: false });
  const now = $("#now");
  now.classList.add("is-idle");
  now.classList.remove("is-live", "is-tv");
  setText("#now-title", "Nothing's playing");
  setText("#now-sub", "Choose a channel or send a link.");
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
    if (!e || !(e.end > e.start)) { bar.hidden = true; setMeta("", true); return; }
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
  $(".now-more").hidden = ["#pickers", "#now-next", "#now-queue", "#now-plot-wrap"].every((s) => $(s).hidden);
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
  $("#pickers").hidden = !subs.length && auds.length < 2;
  const sub = subs.find((s) => s.index === tracks.sub), aud = auds.find((a) => a.index === tracks.aud) || auds[0];
  setPick($("#pick-sub"), "Subtitles", sub ? sub.name : "Off");
  setPick($("#pick-audio"), "Audio track", aud ? aud.name : "");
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
  if (act === "mute") {
    const r = await safe(() => rpc("Application.SetMute", { mute: "toggle" }));
    if (typeof r === "boolean") setVolume({ muted: r });
    return;
  }
  if (act === "volup" || act === "voldown") { volStep(act === "volup" ? 1 : -1); return; }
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
      if (np.tv) {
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

// volume
async function pollVolume() {
  const r = await safe(() => rpc("Application.GetProperties", { properties: ["volume", "muted"] }), true);
  if (r) setVolume(r);
}
function setVolume({ volume, muted }) {
  if (volume != null) np.vol.volume = Math.round(volume);
  if (muted != null) np.vol.muted = !!muted;
  const { volume: v, muted: m } = np.vol;
  const b = $("#ctl-mute");
  useIcon(b, m || v === 0 ? "vol-off" : v > 50 ? "vol-hi" : "vol-lo");
  b.setAttribute("aria-pressed", String(m));
  b.setAttribute("aria-label", m ? "Unmute" : "Mute");
  const s = $("#vol");
  if (!np.volDrag) {
    s.value = v;
    s.style.setProperty("--p", v + "%");
    setText("#vol-num", m ? "Muted" : String(v));
  }
  s.setAttribute("aria-valuetext", m ? `Muted, ${v}%` : v + "%");
}
async function volStep(dir) {
  const r = await safe(() => rpc("Application.SetVolume", { volume: dir > 0 ? "increment" : "decrement" }));
  if (typeof r === "number") { setVolume({ volume: r }); toast(`Volume ${r}`); }
  soon(pollVolume, 500);
}
const vol = $("#vol");
let volSentAt = 0, volTimer;
vol.addEventListener("input", () => {
  np.volDrag = true;
  vol.style.setProperty("--p", vol.value + "%");
  setText("#vol-num", vol.value);
  const send = () => { volSentAt = performance.now(); safe(() => rpc("Application.SetVolume", { volume: +vol.value }), true); };
  clearTimeout(volTimer);
  if (performance.now() - volSentAt > 150) send(); else volTimer = setTimeout(send, 150);
});
vol.addEventListener("change", async () => {
  clearTimeout(volTimer);
  const r = await safe(() => rpc("Application.SetVolume", { volume: +vol.value }));
  np.volDrag = false;
  if (typeof r === "number") setVolume({ volume: r });
});

// Press and hold to repeat (arrows, volume). Fires on touch-down, so it feels
// like a real remote; Enter or Space on a focused button fires it once.
function holdRepeat(btn, fire) {
  let wait, again;
  const stop = () => { clearTimeout(wait); clearInterval(again); btn.classList.remove("is-held"); };
  btn.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    e.preventDefault();               // no focus ring, no text selection
    stop();
    fire();
    wait = setTimeout(() => { btn.classList.add("is-held"); again = setInterval(fire, 140); }, 420);
  });
  ["pointerup", "pointercancel", "pointerleave"].forEach((t) => btn.addEventListener(t, stop));
  btn.addEventListener("click", (e) => { if (e.detail === 0) fire(); });
  btn.addEventListener("contextmenu", (e) => e.preventDefault());
}
$$("#volume [data-repeat]").forEach((b) => holdRepeat(b, () => transport(b.dataset.act)));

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

// TV power, over HDMI-CEC: the power button opens a dialog (#power-dlg) whose
// first choice turns the TV off, or on if it's off; restarts come below it.
// Kodi's JSON-RPC can't do CEC, so the small script.livingroom.power add-on
// does it (Addons.ExecuteAddon). It also asks the TV whether it's on and leaves
// the answer in a Home window property, which the button shows. Kodi itself
// stays on, so this page keeps working while the TV is off.
const POWER_ADDON = "script.livingroom.power";
const POWER_PROP = "Window(Home).Property(LivingRoom.TVPower)";
let tvPower = "", powerTimers = [];
function setPower(state) {
  tvPower = state || "";
  const b = $("#power"), on = tvPower === "on" || tvPower === "to-on";
  b.dataset.state = tvPower || "unknown";
  b.setAttribute("aria-label", "TV power and restart" + (!tvPower ? "" : tvPower.startsWith("to-")
    ? (on ? ". The TV is turning on" : ". The TV is turning off")
    : (on ? ". The TV is on" : ". The TV is off")));
  b.title = b.getAttribute("aria-label");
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
async function togglePower() {
  const was = tvPower;
  try {
    await rpc("Addons.ExecuteAddon", { addonid: POWER_ADDON, params: ["toggle"] });
  } catch (e) {
    if (!(e instanceof TypeError)) {              // offline: the banner already says so
      toast(/invalid params/i.test(e.message) ? "The TV Power add-on isn't installed on the TV" : e.message);
    }
    return;
  }
  if (was === "on") { setPower("to-standby"); toast("Turning the TV off…"); }
  else if (was === "standby") { setPower("to-on"); toast("Turning the TV on…"); }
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
$("#power").addEventListener("click", () => { buzz(); powerChoice(); powerDlg.showModal(); });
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
  if (!box.children.length) ROWS.forEach((r) => box.append(rowEl(r)));
  if (!groups) {
    const g = await safe(() => rpc("PVR.GetChannelGroups", { channeltype: "tv" }), true);
    if (g) { groups = {}; (g.channelgroups || []).forEach((x) => (groups[x.label] = x.channelgroupid)); }
  }
  await Promise.all(ROWS.map((r, i) => fillRow(box.children[i], r)));
  rowsBusy = false;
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
  for (let i = 0; i < 6; i++) strip.append(el("div", "skeleton"));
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
  } else {
    if (!groups) return;                       // couldn't ask yet: keep the placeholders
    const id = groups[r.group];
    if (id == null) { row.hidden = true; return; }
    const res = await safe(() => rpc("PVR.GetChannels", { channelgroupid: id,
      properties: ["icon", "broadcastnow", "hidden"] }), true);
    if (!res) return;
    tiles = (res.channels || []).filter((c) => !c.hidden).map(channelTile);
  }
  row.hidden = false;
  const strip = $(".strip", row), sig = tiles.map((t) => t.key).join("|");
  if (tiles.length && strip.dataset.sig === sig) {
    // same tiles as before: update what's on, keep the scroll position
    tiles.forEach((t, i) => updateTile(strip.children[i], t));
  } else {
    strip.dataset.sig = sig;
    strip.replaceChildren(...(tiles.length ? tiles.map(tileEl)
      : [el("p", "empty", r.type === "continue" ? "Channels you watch and videos you start show up here." : "No channels in this group yet.")]));
    strip.scrollLeft = 0;
  }
  row.ends();
  markPlaying();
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
  const b = el("button", "tile");
  b.type = "button";
  if (t.channelid) b.dataset.channelid = t.channelid;
  const art = el("div", "art " + (t.cover ? "is-cover" : "is-logo"));
  art.dataset.initials = initials(t.name);
  if (t.art) {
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
  b.append(art, el("div", "name", t.name), el("div", "info"));
  updateTile(b, t);
  b.addEventListener("click", () => {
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
  setText($(".info", b), t.info || "");
  $(".info", b).hidden = !t.info;
  const bar = $(".bar", b);
  bar.hidden = !(t.pct > 0);
  bar.style.width = Math.min(100, t.pct || 0) + "%";
}

function markPlaying() {
  const id = np.player && np.player.channelid;
  $$(".tile[data-channelid]").forEach((t) => {
    const on = !!id && +t.dataset.channelid === id;
    t.classList.toggle("is-playing", on);
    if (on) t.setAttribute("aria-current", "true"); else t.removeAttribute("aria-current");
  });
}

async function play(item, name) {
  buzz();
  toast(`Starting ${name || "it"}…`);
  const r = await safe(() => rpc("Player.Open", { item }));
  if (r == null) return;
  setTimeout(pollNow, 1200);
  setTimeout(() => loadRows(true), 6000);
}

// ---- find a channel ------------------------------------------------------------
let all = null, allAt = 0, allLoading = null;
const fold = (s) => cleanLabel(s).normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
function loadAll() {
  if (all && Date.now() - allAt < 10 * 60000) return Promise.resolve(all);
  if (!allLoading) {
    allLoading = safe(() => rpc("PVR.GetChannels", { channelgroupid: "alltv", properties: ["icon", "hidden", "broadcastnow"] }), true)
      .then((r) => {
        allLoading = null;
        if (r) { all = (r.channels || []).filter((c) => !c.hidden).map((c) => ({ c, key: fold(c.label) })); allAt = Date.now(); }
        return all || [];
      });
  }
  return allLoading;
}
async function search() {
  const q = $("#q"), raw = q.value.trim();
  $("#q-clear").hidden = !q.value;
  $("#results").hidden = !raw;
  $("#rows").hidden = !!raw;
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
    if (score > 0) found.push([score, x]);
  }
  found.sort((a, b) => b[0] - a[0] || a[1].key.length - b[1].key.length || a[1].key.localeCompare(b[1].key));
  const shown = found.slice(0, 60);
  setText("#results-title", !found.length ? `No channel called “${raw}”`
    : (found.length === 1 ? "1 channel" : `${found.length} channels`) + (found.length > shown.length ? `, showing the first ${shown.length}` : ""));
  $("#results-hint").hidden = !!found.length;
  $("#results-grid").replaceChildren(...shown.map(([, x]) => tileEl(channelTile(x.c))));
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
$$(".keys button").forEach((b) => {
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
  $$(".seg button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.mode === mode)));
  $("#dpad").hidden = mode === "swipe";
  $("#swipe").hidden = mode !== "swipe";
  try { localStorage.setItem(MODE, mode); } catch { /* private mode */ }
}
$$(".seg button").forEach((b) => b.addEventListener("click", () => setMode(b.dataset.mode)));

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
function youtubeId(url) {
  const m = /(?:youtu\.be\/|youtube(?:-nocookie)?\.com\/(?:watch\?(?:.*&)?v=|shorts\/|live\/|embed\/|v\/))([\w-]{11})/.exec(url);
  return m && m[1];
}
// The platforms in the strip under the box. Each link goes to:
//  - YouTube: the official YouTube add-on (as before);
//  - SoundCloud: the official SoundCloud add-on, when it's installed;
//  - Spotify: nowhere, Spotify doesn't hand out playable links. It plays
//    through Spotify Connect: the TV is a speaker in the Spotify app;
//  - the rest, and any other page: plugin.video.livingroom.link (yt-dlp);
//  - a direct media file (.mp4, .m3u8…): straight to Kodi.
// Logos: Simple Icons (CC0). Dark brand colours are white here, on navy.
const PLATFORMS = [
  { id: "youtube", name: "YouTube", color: "#ff0000", hosts: ["youtube.com", "youtu.be", "youtube-nocookie.com"], hint: "Videos, live streams and Shorts." },
  { id: "twitch", name: "Twitch", color: "#a970ff", hosts: ["twitch.tv"], hint: "Live channels, past broadcasts and clips." },
  { id: "kick", name: "Kick", color: "#53fc19", hosts: ["kick.com"], hint: "Live channels, videos and clips." },
  { id: "instagram", name: "Instagram", color: "#ff0069", hosts: ["instagram.com"], hint: "Public reels and videos. Some only open when you're logged in, and won't play." },
  { id: "tiktok", name: "TikTok", color: "#ffffff", hosts: ["tiktok.com"], hint: "Public videos." },
  { id: "x", name: "X", color: "#ffffff", hosts: ["x.com", "twitter.com"], hint: "Videos in public posts." },
  { id: "facebook", name: "Facebook", color: "#4b8eff", hosts: ["facebook.com", "fb.watch"], hint: "Public videos and reels." },
  { id: "vimeo", name: "Vimeo", color: "#1ab7ea", hosts: ["vimeo.com"], hint: "Public videos." },
  { id: "dailymotion", name: "Dailymotion", color: "#ffffff", hosts: ["dailymotion.com", "dai.ly"], hint: "Videos." },
  { id: "soundcloud", name: "SoundCloud", color: "#ff5500", hosts: ["soundcloud.com"], hint: "Tracks and playlists, on the TV's speakers." },
  { id: "spotify", name: "Spotify", color: "#1ed760", hosts: ["spotify.com", "spotify.link"], connect: true,
    hint: "Spotify doesn't play links. In the Spotify app, tap the devices icon and pick Living Room TV (Premium)." },
];
const SEND_HINT = "Paste a link from any of these, or a direct video link.";
const MEDIA = /\.(mp4|m4v|mkv|webm|mov|avi|ts|m3u8|mpd|mp3|m4a|aac|flac|ogg|opus|wav)$/i;
const LINK_ADDON = "plugin.video.livingroom.link", SC_ADDON = "plugin.audio.soundcloud";
const CHAT_ADDON = "webinterface.livingroom.chat";
const addons = { [LINK_ADDON]: false, [SC_ADDON]: false, [CHAT_ADDON]: false };
// Which helpers the TV has (asked once): without them, links go straight to
// Kodi as before. The chat button in the header shows only with the chat page.
async function checkAddons() {
  await Promise.all(Object.keys(addons).map(async (addonid) => {
    const r = await safe(() => rpc("Addons.GetAddonDetails", { addonid, properties: ["enabled"] }), true);
    addons[addonid] = !!(r && r.addon && r.addon.enabled);
  }));
  $("#chat-link").hidden = !addons[CHAT_ADDON];
}
function fullUrl(raw) {
  let url = raw.trim();
  if (url && !/^[a-z][\w+.-]*:\/\//i.test(url) && /^[\w-]+(\.[\w-]+)+(\/|$)/.test(url)) url = "https://" + url;
  return url;
}
function platformOf(raw) {
  let host;
  try { host = new URL(fullUrl(raw)).hostname.toLowerCase(); } catch { return null; }
  return PLATFORMS.find((p) => p.hosts.some((h) => host === h || host.endsWith("." + h))) || null;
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
  const id = youtubeId(url);
  if (id) return { file: "plugin://plugin.video.youtube/play/?video_id=" + id, what: "the YouTube video" };
  if (p && p.connect) { showPlatform(p); toast("Play Spotify from the Spotify app"); return null; }
  if (p && p.id === "youtube") { toast("That's not a YouTube video link"); return null; }
  let path = "";
  try { path = new URL(url).pathname; } catch { /* checked below */ }
  if (MEDIA.test(path) || !addons[LINK_ADDON]) return { file: url, what: "the link" };
  if (p && p.id === "soundcloud" && addons[SC_ADDON]) {
    return { file: "plugin://plugin.audio.soundcloud/play/?url=" + encodeURIComponent(url), what: "the SoundCloud track" };
  }
  return { file: `plugin://${LINK_ADDON}/?url=` + encodeURIComponent(url), what: p ? `the ${p.name} link` : "the link" };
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
  ws.onopen = () => { wsOk = true; wsTries = 0; };
  ws.onmessage = (ev) => {
    let m;
    try { m = JSON.parse(ev.data); } catch { return; }
    if (m && m.method) onNotify(m.method, (m.params && m.params.data) || {});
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
    if (method === "Player.OnStop") setTimeout(() => loadRows(true), 4000);   // Continue watching updates ~3 s after
  } else if (method.startsWith("Playlist.")) soon(refreshQueue, 200);
  else if (method === "Application.OnVolumeChanged") setVolume(data);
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
  let mode = null;
  try { mode = localStorage.getItem(MODE); } catch { /* private mode */ }
  setMode(mode);
  renderRecent();
  clock();
  setInterval(clock, 15000);
  loadInfo();
  setInterval(loadInfo, 15 * 60000);
  readPower();
  askPower();
  setInterval(askPower, 60000);
  $("#retry").addEventListener("click", () => { pollNow(); pollVolume(); loadRows(true); connectWs(); });
  const shared = new URLSearchParams(location.search).get("send");    // ?send=<link>
  if (shared) {
    history.replaceState(null, "", location.pathname + "#send");
    showTab("send");
    sendUrl(shared);
  } else showTab(location.hash.slice(1));
  applyFull();
  connectWs();
  pollLoop();
  pollVolume();
  setInterval(tick, 1000);
  setInterval(() => { if (!document.hidden && !wsOk) pollVolume(); }, 10000);
  let resizeTimer;
  window.addEventListener("resize", () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => { $$(".row").forEach((r) => r.ends && r.ends()); checkPlot(); }, 150);
  });
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) return;
    pollNow();
    pollVolume();
    askPower();
    connectWs();
    if (shell.dataset.tab !== "send" || wide.matches) loadRows(true);
  });
}
init();
