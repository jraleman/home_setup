/* Living Room TV remote. Talks to Kodi over JSON-RPC on the same address
   (http://<tv>:8080/jsonrpc), so it needs no configuration. */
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
const POLL_MS = 2000;

const $ = (sel, el = document) => el.querySelector(sel);
const $$ = (sel, el = document) => [...el.querySelectorAll(sel)];

// ---- JSON-RPC ------------------------------------------------------------
let rpcId = 0;
async function rpc(method, params = {}) {
  const res = await fetch("jsonrpc", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: ++rpcId, method, params }),
  });
  const json = await res.json();
  if (json.error) throw new Error(json.error.message || "Kodi error");
  setOffline(false);
  return json.result;
}
async function safe(fn) {
  try { return await fn(); }
  catch (e) { if (e instanceof TypeError) setOffline(true); else toast(e.message); return null; }
}
function setOffline(on) { $("#offline").hidden = !on; }

// Kodi artwork: image://… goes through Kodi's image cache; plain URLs as is.
function imageUrl(u) {
  if (!u) return "";
  return u.startsWith("image://") ? "image/" + encodeURIComponent(u) : u;
}
function bg(el, url, cover) {
  if (url) el.style.backgroundImage = `url("${imageUrl(url)}")`;
  el.classList.toggle("cover", !!cover);
}

// ---- small UI helpers ----------------------------------------------------
let toastTimer;
function toast(msg) {
  const t = $("#toast");
  t.textContent = msg; t.hidden = false;
  clearTimeout(toastTimer); toastTimer = setTimeout(() => (t.hidden = true), 2200);
}
function buzz() { if (navigator.vibrate) navigator.vibrate(12); }
function fmt(t) {
  if (!t) return "0:00";
  const s = String(t.seconds).padStart(2, "0");
  return t.hours ? `${t.hours}:${String(t.minutes).padStart(2, "0")}:${s}` : `${t.minutes}:${s}`;
}
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

// ---- tabs ----------------------------------------------------------------
function showTab(name) {
  if (location.hash !== "#" + name) history.replaceState(null, "", "#" + name);  // bookmarkable
  $$(".tabs button").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $$(".tab").forEach((t) => (t.hidden = t.id !== "tab-" + name));
  if (name === "home") loadRows();
}
$$(".tabs button").forEach((b) => b.addEventListener("click", () => { buzz(); showTab(b.dataset.tab); }));

// ---- now playing -----------------------------------------------------------
let player = null;      // { playerid, live, file }
async function pollNow() {
  if (document.hidden) return;
  const players = await safe(() => rpc("Player.GetActivePlayers"));
  if (!players) return;
  const p = players.find((x) => x.type === "video") || players[0];
  const now = $("#now");
  if (!p) {
    player = null;
    now.classList.add("idle");
    $("#now-kicker").textContent = "Nothing playing";
    $("#now-title").textContent = "Pick something below";
    $("#now-sub").textContent = "";
    $("#now-progress").hidden = true;
    $("#now-times").textContent = "";
    $("#now-art").style.backgroundImage = "";
    return;
  }
  const [{ item }, props] = await Promise.all([
    rpc("Player.GetItem", { playerid: p.playerid,
      properties: ["title", "showtitle", "channel", "art", "thumbnail", "file"] }),
    rpc("Player.GetProperties", { playerid: p.playerid,
      properties: ["time", "totaltime", "percentage", "speed", "live"] }),
  ]);
  const live = item.type === "channel" || props.live;
  player = { playerid: p.playerid, live, file: item.file,
             channelid: item.type === "channel" ? item.id : null };
  now.classList.remove("idle");
  $("#now-kicker").innerHTML = live ? '<span class="live-badge">LIVE</span>Now playing' : "Now playing";
  $("#now-title").textContent = item.type === "channel" ? (item.label || item.channel) : (item.title || item.label);
  $("#now-sub").textContent = item.type === "channel" ? (item.title || "") : (item.showtitle || item.channel || "");
  const art = (item.art && (item.art.thumb || item.art["tvshow.fanart"] || item.art.fanart || item.art.icon)) || item.thumbnail;
  bg($("#now-art"), art, true);
  const hasTime = !live && props.totaltime && (props.totaltime.hours || props.totaltime.minutes || props.totaltime.seconds);
  $("#now-progress").hidden = !hasTime;
  $("#now-bar").style.width = (props.percentage || 0) + "%";
  $("#now-times").textContent = hasTime ? `${fmt(props.time)} / ${fmt(props.totaltime)}` : "";
  $("#ctl-pp").textContent = props.speed === 0 ? "▶" : "⏸";
  $("#ctl-back-icon").textContent = live ? "CH−" : "⏪";
  $("#ctl-fwd-icon").textContent = live ? "CH+" : "⏩";
  markPlaying();
}

async function pollVolume() {
  const r = await safe(() => rpc("Application.GetProperties", { properties: ["volume", "muted"] }));
  if (r) $("#vol").textContent = r.muted ? "🔇" : r.volume > 50 ? "🔊" : "🔉";
}

$("#now-controls").addEventListener("click", async (ev) => {
  const b = ev.target.closest("button"); if (!b) return;
  buzz();
  const act = b.dataset.act;
  await safe(async () => {
    if (act === "voldown") await rpc("Application.SetVolume", { volume: "decrement" });
    else if (act === "volup") await rpc("Application.SetVolume", { volume: "increment" });
    else if (act === "mute") await rpc("Application.SetMute", { mute: "toggle" });
    else if (!player) return;
    else if (act === "playpause") await rpc("Player.PlayPause", { playerid: player.playerid });
    else if (act === "stop") await rpc("Player.Stop", { playerid: player.playerid });
    else if (act === "back")
      player.live ? await rpc("Input.ExecuteAction", { action: "channeldown" })
                  : await rpc("Player.Seek", { playerid: player.playerid, value: { seconds: -10 } });
    else if (act === "fwd")
      player.live ? await rpc("Input.ExecuteAction", { action: "channelup" })
                  : await rpc("Player.Seek", { playerid: player.playerid, value: { seconds: 30 } });
  });
  setTimeout(() => { pollNow(); pollVolume(); }, 300);
});

// ---- home rows -----------------------------------------------------------
let groups = null;      // { name: id }
let lastRowsLoad = 0;

async function loadRows(force) {
  if (!force && Date.now() - lastRowsLoad < 30000 && $("#rows").children.length) return;
  lastRowsLoad = Date.now();
  const box = $("#rows");
  if (!box.children.length) {
    ROWS.forEach((r) => {
      const row = el("section", "row"); row.dataset.title = r.title;
      row.append(el("h2", "row-title", r.title));
      const strip = el("div", "strip");
      for (let i = 0; i < 4; i++) strip.append(el("div", "skeleton"));
      row.append(strip); box.append(row);
    });
  }
  if (!groups) {
    const g = await safe(() => rpc("PVR.GetChannelGroups", { channeltype: "tv" }));
    groups = {};
    (g ? g.channelgroups : []).forEach((x) => (groups[x.label] = x.channelgroupid));
  }
  ROWS.forEach((r, i) => fillRow(box.children[i], r));
}

async function fillRow(row, r) {
  const strip = $(".strip", row);
  let tiles = [];
  if (r.type === "continue") {
    const res = await safe(() => rpc("Files.GetDirectory", { directory: CONTINUE, media: "video",
      properties: ["art", "thumbnail", "title", "resume"] }));
    tiles = ((res && res.files) || []).map((f) => {
      const m = /[?&]action=channel&id=(\d+)/.exec(f.file);
      const pct = f.resume && f.resume.total ? (100 * f.resume.position) / f.resume.total : 0;
      const art = f.art || {};
      const thumb = art.thumb || art.landscape || f.thumbnail;
      // a channel whose picture is just its logo: fit it, don't crop it
      const logo = !!m && (!thumb || thumb === art.icon || /logo/i.test(thumb));
      return { name: f.label, art: thumb, cover: !logo, pct,
               channelid: m ? +m[1] : null, play: m ? { channelid: +m[1] } : { file: f.file } };
    });
  } else {
    const id = groups && groups[r.group];
    if (id == null) { row.hidden = true; return; }
    const res = await safe(() => rpc("PVR.GetChannels", { channelgroupid: id,
      properties: ["icon", "broadcastnow", "hidden"] }));
    tiles = ((res && res.channels) || []).filter((c) => !c.hidden).map((c) => ({
      name: c.label, info: (c.broadcastnow && c.broadcastnow.title) || "", art: c.icon,
      cover: /ytimg\.com/.test(c.icon || ""),   // YouTube channels use a video thumbnail, not a logo
      channelid: c.channelid, play: { channelid: c.channelid } }));
  }
  strip.replaceChildren();
  if (!tiles.length) {
    strip.append(el("p", "empty muted", r.type === "continue"
      ? "Channels you watch and videos you start show up here." : "No channels."));
    return;
  }
  tiles.forEach((t) => {
    const b = el("button", "tile");
    if (t.channelid) b.dataset.channelid = t.channelid;
    const art = el("div", "art"); bg(art, t.art, t.cover);
    if (t.pct) { const bar = el("div", "bar"); bar.style.width = t.pct + "%"; art.append(bar); }
    b.append(art, el("div", "name", t.name));
    if (t.info) b.append(el("div", "info", t.info));
    b.addEventListener("click", () => play(t.play, t.name));
    strip.append(b);
  });
  markPlaying();
}

function markPlaying() {
  // outline the tiles of the channel that's on
  const id = player && player.channelid;
  $$(".tile").forEach((t) => t.classList.toggle("playing", !!id && +t.dataset.channelid === id));
}

async function play(item, name) {
  buzz();
  toast("Playing " + (name || "") + " on the TV…");
  await safe(() => rpc("Player.Open", { item }));
  setTimeout(pollNow, 1500);
  setTimeout(() => loadRows(true), 6000);
}

// ---- remote --------------------------------------------------------------
$$("[data-key]").forEach((b) => b.addEventListener("click", () => { buzz(); safe(() => rpc(b.dataset.key)); }));
$$("[data-window]").forEach((b) => b.addEventListener("click", () => {
  buzz(); safe(() => rpc("GUI.ActivateWindow", { window: b.dataset.window }));
}));
// Hardware keyboard on a computer: arrows, Enter, Backspace/Escape
document.addEventListener("keydown", (e) => {
  if ($("#tab-remote").hidden || e.target.tagName === "INPUT") return;
  const map = { ArrowUp: "Input.Up", ArrowDown: "Input.Down", ArrowLeft: "Input.Left",
                ArrowRight: "Input.Right", Enter: "Input.Select", Backspace: "Input.Back",
                Escape: "Input.Back", c: "Input.ContextMenu", i: "Input.Info", h: "Input.Home" };
  if (map[e.key]) { e.preventDefault(); safe(() => rpc(map[e.key])); }
});
$("#type-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const text = $("#type-text").value;
  if (!text) return;
  const ok = await safe(() => rpc("Input.SendText", { text, done: true }));
  if (ok !== null) { toast("Sent to the TV"); $("#type-text").value = ""; }
});

// ---- send a link -----------------------------------------------------------
function youtubeId(url) {
  const m = /(?:youtu\.be\/|youtube\.com\/(?:watch\?(?:.*&)?v=|shorts\/|live\/|embed\/))([\w-]{11})/.exec(url);
  return m && m[1];
}
function loadRecent() { try { return JSON.parse(localStorage.getItem("recent") || "[]"); } catch { return []; } }
function saveRecent(url) {
  const list = [url, ...loadRecent().filter((u) => u !== url)].slice(0, 8);
  localStorage.setItem("recent", JSON.stringify(list));
  renderRecent();
}
function renderRecent() {
  const ul = $("#recent"); ul.replaceChildren();
  const list = loadRecent();
  if (!list.length) { ul.append(el("li", "muted", "Nothing yet.")); return; }
  list.forEach((u) => {
    const li = el("li"); li.append(el("span", "", u));
    const b = el("button", "", "Play again"); b.addEventListener("click", () => sendUrl(u));
    li.append(b); ul.append(li);
  });
}
async function sendUrl(raw) {
  const url = raw.trim();
  if (!url) return;
  const id = youtubeId(url);
  let file;
  if (id) file = "plugin://plugin.video.youtube/play/?video_id=" + id;
  else if (/^https?:\/\//i.test(url)) file = url;
  else { toast("That doesn't look like a link"); return; }
  saveRecent(url);
  await play({ file }, id ? "the YouTube video" : "the link");
}
$("#send-form").addEventListener("submit", (e) => { e.preventDefault(); sendUrl($("#send-url").value); $("#send-url").value = ""; });

// ---- start -------------------------------------------------------------------
async function init() {
  const info = await safe(() => rpc("XBMC.GetInfoLabels", { labels: ["System.FriendlyName"] }));
  if (info && info["System.FriendlyName"]) {
    $("#tv-name").textContent = info["System.FriendlyName"];
    document.title = info["System.FriendlyName"];
  }
  const tick = () => ($("#clock").textContent = new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }));
  tick(); setInterval(tick, 15000);
  renderRecent();
  const shared = new URLSearchParams(location.search).get("send");   // ?send=<url>
  const start = ["home", "remote", "send"].includes(location.hash.slice(1)) ? location.hash.slice(1) : "home";
  if (shared) { history.replaceState(null, "", location.pathname); showTab("send"); sendUrl(shared); }
  else showTab(start);
  pollNow(); pollVolume();
  setInterval(pollNow, POLL_MS);
  setInterval(pollVolume, 10000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) { pollNow(); loadRows(true); } });
}
init();
