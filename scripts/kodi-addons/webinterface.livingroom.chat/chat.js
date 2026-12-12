/* Living room chat: the chat itself, one piece that two pages show.
   - The remote shows it in its Chat tab: webinterface.livingroom's app.js
     loads this file from /addons/webinterface.livingroom.chat/chat.js when
     the chat add-on is on the TV.
   - The chat's own page (index.html, here) shows it alone: guests open it
     from the QR code on the TV, and it can be a home-screen app of its own.
   LivingRoomChat.mount(host, options) draws it in host's shadow root, styled
   by chat.css, so the page's styles and the chat's stay apart. Both pages
   are on the TV's address, so they share who you are (chat.uid, chat.me) and
   the last message you read (chat.read) in localStorage.

   Everything goes through Kodi on that address:
   - sending is a Kodi announcement (JSON-RPC JSONRPC.NotifyAll, sender
     "livingroom.chat"): say, react, typing, here, gone, read;
   - the Chat add-on on the TV (script.livingroom.chat) stores each message and
     answers with said / reacted / present / seen / cleared, which every phone
     hears on Kodi's WebSocket (port 9090);
   - the last 100 messages are in the Home window property LivingRoom.Chat
     (who's here and who read what: LivingRoom.ChatHere, LivingRoom.ChatSeen),
     read with XBMC.GetInfoLabels when the chat starts, after the WebSocket
     reconnects, and every 3 seconds when there's no WebSocket.
   See script.livingroom.chat/chat.py for the messages themselves.
   "Play on TV" uses the remote's link handling, /links.js (Links).

   mount's options, all optional:
     standalone    the chat's own page: a page title, and its own offline
                   banner, toast and WebSocket
     active        on screen from the start (default: true). Only while it's
                   on screen does it say you're here, count messages as read,
                   or ask your name. setActive() changes it.
     live()        true while the page's own WebSocket to Kodi is open. The
                   page then hands over the chat's announcements (notify) and
                   calls resync() when it reconnects; the chat opens none.
     toast(text)   the page's own toast
     play(link, queue)  the page plays the chat's links itself
     onUnread(n)   messages from others not read yet, whenever that changes
     onCompose(on) the phone's keyboard is up for the message box, or not
   mount resolves to { notify(method, data), resync(), setActive(on) }. */
"use strict";

window.LivingRoomChat = (() => {
const BASE = new URL(".", document.currentScript ? document.currentScript.src : location.href).href;
const SENDER = "livingroom.chat";
const KEEPER = "script.livingroom.chat";
const PROP = "Window(Home).Property(LivingRoom.Chat)";
const HERE_PROP = "Window(Home).Property(LivingRoom.ChatHere)";
const SEEN_PROP = "Window(Home).Property(LivingRoom.ChatSeen)";
const WS_PORT = 9090;
const MAX_TEXT = 500;
const TYPING_EVERY = 2500, TYPING_FOR = 5000;   // ms
const NOT_SENT_AFTER = 8000;                    // ms without "said"
const HERE_EVERY = 15000;                       // ms: "I'm here" again (the TV forgets after 40 s)
const NEAR = 90;                                // px from the bottom that still counts as the bottom
const LINKS = typeof Links !== "undefined" ? Links : null;    // /links.js, from the remote

// The same critters and reactions as chat.py on the TV: change both together.
// [id, Twemoji picture, pastel, name]
const CRITTERS = [
  ["cat", "1f431", "#ffd9b0", "Cat"],
  ["dog", "1f436", "#ebcda9", "Dog"],
  ["bunny", "1f430", "#f6c8ec", "Bunny"],
  ["fox", "1f98a", "#ffc6a0", "Fox"],
  ["panda", "1f43c", "#e4e8f2", "Panda"],
  ["koala", "1f428", "#c9d4e6", "Koala"],
  ["frog", "1f438", "#b4ebc6", "Frog"],
  ["pig", "1f437", "#ffb8c0", "Pig"],
  ["chick", "1f425", "#ffe58f", "Chick"],
  ["penguin", "1f427", "#aed8ff", "Penguin"],
  ["unicorn", "1f984", "#d3c4ff", "Unicorn"],
  ["tiger", "1f42f", "#ffc872", "Tiger"],
];
const CRITTER = Object.fromEntries(CRITTERS.map(([id, art, color, label]) => [id, { art, color, label }]));
CRITTER.tv = { art: "1f4fa", color: "#a5e6e2", label: "TV" };      // messages from the TV itself
const REACTIONS = [
  ["heart", "2764", "Love"],
  ["haha", "1f602", "Haha"],
  ["like", "1f44d", "Like"],
  ["wow", "1f62e", "Wow"],
  ["sad", "1f622", "Sad"],
  ["party", "1f389", "Party"],
];
const REACTION = Object.fromEntries(REACTIONS.map(([id, art, label]) => [id, { art, label }]));

const calm = matchMedia("(prefers-reduced-motion: reduce)");
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
const artSrc = (code) => `${BASE}art/${code}.svg`;
const critterOf = (id) => CRITTER[id] || CRITTER.cat;
function randomId() {
  // crypto.randomUUID needs https; getRandomValues works on the TV's http address
  const b = crypto.getRandomValues(new Uint8Array(12));
  return [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
}
function store(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* private mode */ } }
function stored(key) { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } }
const validMe = (m) => (m && m.name && CRITTER[m.critter] && m.critter !== "tv" ? m : null);
function svgIcon(name) {
  const NS = "http://www.w3.org/2000/svg", s = document.createElementNS(NS, "svg"), u = document.createElementNS(NS, "use");
  s.setAttribute("aria-hidden", "true");
  u.setAttribute("href", "#i-" + name);
  s.append(u);
  return s;
}
// a little round felt patch with a critter on it
function face(critter, cls = "") {
  const c = critterOf(critter), f = el("span", ("patch " + cls).trim()), img = el("img");
  f.style.setProperty("--c", c.color);
  img.src = artSrc(c.art);
  img.alt = "";
  f.append(img);
  return f;
}
function joinNames(names) {
  return names.length < 2 ? names.join("") : names.slice(0, -1).join(", ") + " and " + names[names.length - 1];
}
const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
// "@Leo" in a text, but not "@Leonard"
const atName = (name) => "@" + escapeRe(name) + "(?![\\p{L}\\p{N}])";
const hhmm = (d) => d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
function dayOf(d) {
  const start = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const days = Math.round((start(new Date()) - start(d)) / 86400000);
  if (days === 0) return "Today";
  if (days === 1) return "Yesterday";
  if (days > 1 && days < 7) return d.toLocaleDateString([], { weekday: "long" });
  return d.toLocaleDateString([], { weekday: "short", day: "numeric", month: "short" });
}
// only emoji (up to 3, no letters): shown big, without a patch
const ONLY_EMOJI = /^(?:\p{Extended_Pictographic}(?:️|‍|\p{Emoji_Modifier}|\p{Extended_Pictographic})*\s*){1,3}$/u;
function parse(text, empty) { try { return JSON.parse(text || empty); } catch { return null; } }

// What goes in the shadow root, under chat.css.
function markup(standalone) {
  const h = standalone ? "h1" : "h2";
  return `
<svg class="sprite" aria-hidden="true" focusable="false"><defs>
  <symbol id="i-send" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 19.5V5"/><path d="m5.5 11.5 6.5-6.5 6.5 6.5"/></symbol>
  <symbol id="i-reply" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M9.5 5 4 10.5 9.5 16"/><path d="M4 10.5h9.5c3.6 0 6.5 2.9 6.5 6.5v2"/></symbol>
  <symbol id="i-x" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="m6.5 6.5 11 11M17.5 6.5l-11 11"/></symbol>
  <symbol id="i-play" viewBox="0 0 24 24" fill="currentColor"><path d="M8 5.6v12.8a1 1 0 0 0 1.53.85l10.2-6.4a1 1 0 0 0 0-1.7L9.53 4.75A1 1 0 0 0 8 5.6z"/></symbol>
  <symbol id="i-queue" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 6.5h12M4 12h12M4 17.5h7M18 14v7M14.5 17.5h7"/></symbol>
  <symbol id="i-down" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 5v13.5"/><path d="m6 12.5 6 6 6-6"/></symbol>
</defs></svg>
<div class="chat">
  <header class="bar">
    <div class="title">
      <${h} class="heading">Living room chat</${h}>
      <p id="here" class="here" hidden></p>
    </div>
    <button id="me" class="me-chip" type="button">
      <span id="me-patch" class="patch"><img id="me-art" alt=""></span><span id="me-name" class="me-name"></span>
    </button>
  </header>
  <p id="offline" class="banner" hidden>
    <span>Can't reach the TV. Check that it's on, and that this phone is on the home Wi-Fi.</span>
    <button id="retry" class="banner-btn" type="button">Try again</button>
  </p>
  <p id="nokeeper" class="banner" hidden>
    <span>The Chat add-on isn't on the TV, so messages can't be sent or kept. Install <b>script.livingroom.chat</b> on the TV.</span>
  </p>
  <div class="logwrap">
    <div id="log" class="log" role="region" aria-label="Messages">
      <div id="empty" class="empty" hidden>
        <span class="patch patch-big" style="--c: #e4e8f2"><img src="${artSrc("1f43c")}" alt=""></span>
        <p class="empty-title">No messages yet</p>
        <p>Say hi! Everyone in the house sees it here, and on the TV under Options, Chat.</p>
      </div>
      <ol id="msgs" class="msgs"></ol>
      <div id="typing" class="typing" hidden></div>
    </div>
    <button id="jump" class="jump" type="button" hidden><svg aria-hidden="true"><use href="#i-down"/></svg><span id="jump-n"></span></button>
  </div>
  <div class="dock">
    <div id="replying" class="replying" hidden>
      <div class="replying-text">
        <span class="replying-who">Replying to <b id="replying-name"></b></span>
        <span id="replying-snip" class="replying-snip"></span>
      </div>
      <button id="replying-x" class="round" type="button" aria-label="Don't reply"><svg aria-hidden="true"><use href="#i-x"/></svg></button>
    </div>
    <ul id="mention" class="mention" role="listbox" aria-label="Mention someone" hidden></ul>
    <form id="compose" class="compose" autocomplete="off">
      <label class="sr" for="text">Message</label>
      <textarea id="text" rows="1" maxlength="${MAX_TEXT}" placeholder="Say something…" enterkeyhint="send" aria-autocomplete="list" aria-controls="mention"></textarea>
      <button id="send" class="send" type="submit" aria-label="Send" disabled><svg aria-hidden="true"><use href="#i-send"/></svg></button>
    </form>
  </div>
</div>
<div id="tray" class="tray" role="menu" aria-label="React" hidden></div>
<dialog id="who" class="who" aria-labelledby="who-title">
  <form id="who-form" method="dialog">
    <h2 id="who-title">Who's chatting?</h2>
    <p class="who-hint">Everyone in the house sees your name and critter next to what you say.</p>
    <label class="field-label" for="name">Your name</label>
    <input id="name" class="field" maxlength="20" required autocomplete="nickname" autocapitalize="words" spellcheck="false">
    <fieldset class="critters">
      <legend class="field-label">Your critter</legend>
      <div id="critters" class="critter-grid"></div>
    </fieldset>
    <div class="who-actions">
      <button id="who-cancel" class="btn ghost" type="button">Cancel</button>
      <button id="who-save" class="btn cord" type="submit">Join the chat</button>
    </div>
  </form>
</dialog>
<div id="toast" class="toast" role="status" aria-live="polite"></div>
<div id="live" class="sr" aria-live="polite"></div>`;
}

// ---- mounting -------------------------------------------------------------------
let css = null, mounted = null;
async function mount(host, opts = {}) {
  if (mounted) return mounted;                   // one chat per page
  if (!css) css = fetch(BASE + "chat.css").then((r) => { if (!r.ok) throw new Error(`chat.css: ${r.status}`); return r.text(); });
  let text;
  try { text = await css; } catch (e) { css = null; throw e; }
  if (mounted) return mounted;
  const root = host.shadowRoot || host.attachShadow({ mode: "open" });
  const style = el("style");
  style.textContent = text;
  const tpl = el("template");
  tpl.innerHTML = markup(!!opts.standalone);
  root.replaceChildren(style, tpl.content);
  mounted = start(root, host, opts);
  return mounted;
}

function start(root, host, opts) {
const $ = (sel) => root.querySelector(sel);
const standalone = !!opts.standalone;
const ownSocket = typeof opts.live !== "function";
let active = opts.active !== false;
host.toggleAttribute("data-standalone", standalone);

let toastTimer;
function toast(msg) {
  if (opts.toast) { opts.toast(msg); return; }
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 2800);
}

// ---- who am I -------------------------------------------------------------------
// uid stays the same when you change your name or critter, so your old
// messages stay on your side.
const uid = stored("chat.uid") || randomId();
store("chat.uid", uid);
let me = validMe(stored("chat.me"));     // { name, critter }, or null before you join

function paintMe() {
  const c = critterOf(me && me.critter);
  host.style.setProperty("--me", c.color);
  $("#me-art").src = artSrc(c.art);
  $("#me-name").textContent = me ? me.name : "Join";
  $("#me").setAttribute("aria-label", me ? `You're ${me.name} the ${c.label.toLowerCase()}. Change your name and critter` : "Pick your name and critter");
}

// ---- Kodi ------------------------------------------------------------------------
let rpcId = 0;
class Refused extends Error {}       // Kodi answered, with an error
async function rpc(method, params = {}) {
  let res;
  try {
    res = await fetch("/jsonrpc", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", id: ++rpcId, method, params }),
    });
  } catch (e) { setOffline(true); throw e; }
  if (!res.ok) { setOffline(true); throw new Error(`The TV answered ${res.status}`); }
  const json = await res.json();
  setOffline(false);
  if (json.error) throw new Refused(json.error.message || "The TV refused");
  return json.result;
}
const announce = (message, data) => rpc("JSONRPC.NotifyAll", { sender: SENDER, message, data });

// In the remote, the remote's own banner says it can't reach the TV.
let offline = false;
function setOffline(on) {
  if (on === offline) return;
  offline = on;
  $("#offline").hidden = !(on && standalone);
  if (!on) checkKeeper();
}

// Is the Chat add-on on the TV? Without it nothing is stored or answered.
async function checkKeeper() {
  try {
    const r = await rpc("Addons.GetAddonDetails", { addonid: KEEPER, properties: ["enabled"] });
    $("#nokeeper").hidden = !!(r && r.addon && r.addon.enabled);
  } catch (e) {
    if (e instanceof Refused) $("#nokeeper").hidden = false;
  }
}

// ---- the conversation -----------------------------------------------------------
let msgs = [];                   // from the TV, oldest first: {id, ts, uid, cid, name, critter, text, re, reply?, at?}
const pending = new Map();       // cid -> {cid, text, ts, failed, extra}: sent, not stored yet
const typers = new Map();        // uid -> {name, critter, until}
const fresh = new Set();         // keys ("m12", "c<cid>") that pop in on the next render
const heard = new Map();         // message id -> when the WebSocket brought it
let here = [];                   // who has the chat open: [{uid, name, critter}]
let seen = {};                   // uid -> {id, name, critter}: read up to message id
let readId = stored("chat.read");  // the last message read on this phone
let loaded = false;
// Coming on screen: it opens at the first message from someone else that you
// haven't read, under a "New" line (which stays until you leave), or at the
// bottom when there's none.
let landing = active;
let newFrom = null;              // that message's id

async function loadHistory() {
  let r;
  try { r = await rpc("XBMC.GetInfoLabels", { labels: [PROP, HERE_PROP, SEEN_PROP] }); } catch { return; }
  const list = parse(r[PROP], "[]") || [];
  if (!Array.isArray(list)) return;
  // a message heard on the WebSocket just after the TV answered stays
  // (only just after: an older one is gone because the chat was cleared)
  const newest = list.length ? list[list.length - 1].id : 0;
  for (const m of msgs) if (m.id > newest && heard.get(m.id) > Date.now() - 5000) list.push(m);
  const before = new Set(msgs.map((m) => m.id));
  if (loaded) for (const m of list) if (!before.has(m.id) && !isPendingOf(m)) fresh.add("m" + m.id);
  msgs = list;
  for (const m of msgs) settle(m);
  const people = parse(r[HERE_PROP], "[]");
  if (Array.isArray(people)) here = people;
  const s = parse(r[SEEN_PROP], "{}");
  if (s && typeof s === "object" && !Array.isArray(s)) seen = s;
  // first time here, or the chat was emptied by hand (ids start again): read from now
  const last = msgs.length ? msgs[msgs.length - 1].id : 0;
  if (typeof readId !== "number" || readId > last) { readId = last; store("chat.read", readId); }
  if (replyTo != null && !msgs.some((m) => m.id === replyTo)) cancelReply();
  loaded = true;
  render();
  renderHere();
}
const isPendingOf = (m) => m.uid === uid && pending.has(m.cid);
function settle(m) { if (m.uid === uid) pending.delete(m.cid); }

function onNotify(method, d) {
  if (!d || typeof d !== "object") return;
  if (method === "Other.said") {
    if (!isPendingOf(d)) fresh.add("m" + d.id);
    settle(d);
    heard.set(d.id, Date.now());
    typers.delete(d.uid);
    const i = msgs.findIndex((m) => m.id === d.id);
    if (i >= 0) msgs[i] = d; else msgs.push(d);
    msgs.sort((a, b) => a.id - b.id);
    if (msgs.length > 100) msgs = msgs.slice(-100);
    if (d.uid !== uid) say(`${d.name}${d.at && uid in d.at ? " mentioned you" : ""}: ${d.text}`);
    render();
  } else if (method === "Other.cleared") {
    msgs = [];
    seen = {};
    heard.clear();
    newFrom = null;
    cancelReply();
    closeTray();
    readId = 0;
    store("chat.read", 0);
    render();
    say("The chat was cleared");
  } else if (method === "Other.present") {
    if (Array.isArray(d.people)) { here = d.people; renderHere(); }
  } else if (method === "Other.seen") {
    if (!d.uid || typeof d.id !== "number") return;
    seen[d.uid] = { id: d.id, name: d.name, critter: d.critter };
    renderSeen();
  } else if (method === "Other.reacted") {
    const m = msgs.find((x) => x.id === d.id);
    if (!m) return;
    const had = new Set(Object.keys(m.re || {}));
    m.re = d.re || {};
    for (const k of Object.keys(m.re)) if (!had.has(k)) fresh.add(`r${m.id}-${k}`);
    render();
  } else if (method === "Other.typing") {
    if (d.uid === uid) return;
    typers.set(d.uid, { name: String(d.name || "Someone").slice(0, 20), critter: d.critter, until: Date.now() + TYPING_FOR });
    renderTyping();
    setTimeout(renderTyping, TYPING_FOR + 50);
  }
}

// ---- sending ---------------------------------------------------------------------
// extra: {reply: id of the message answered, at: {uid: name} mentioned}
async function send(text, cid = randomId(), extra = {}) {
  if (!me) { openWho(); return; }
  pending.set(cid, { cid, text, ts: Date.now(), failed: false, extra });
  fresh.add("c" + cid);
  render(true);
  try {
    await announce("say", { uid, name: me.name, critter: me.critter, text, cid, ...extra });
  } catch {
    const p = pending.get(cid);
    if (p) { p.failed = true; render(); }
    return;
  }
  if (!isLive()) setTimeout(loadHistory, 600);
  setTimeout(() => {
    const p = pending.get(cid);
    if (p && !p.failed) { p.failed = true; render(); }
  }, NOT_SENT_AFTER);
}
function retry(cid) {
  const p = pending.get(cid);
  if (!p) return;
  pending.delete(cid);
  send(p.text, cid, p.extra);   // the same cid: if it did arrive, the TV doesn't store it twice
}
async function react(id, emoji) {
  if (!me) { openWho(); return; }
  try { await announce("react", { uid, name: me.name, id, emoji }); } catch { return; }
  if (!isLive()) setTimeout(loadHistory, 500);
}

// ---- drawing -------------------------------------------------------------------------
const log = $("#log"), list = $("#msgs");
const atBottom = () => log.scrollHeight - log.scrollTop - log.clientHeight < NEAR;

function render(toBottom) {
  const nearBottom = active && atBottom();
  const focused = root.activeElement && root.activeElement.closest && root.activeElement.closest(".msg");
  const focusKey = focused && focused.dataset.key;
  const landNow = active && landing && loaded;
  if (landNow) {
    const first = msgs.find((m) => m.id > readId && m.uid !== uid);
    newFrom = first ? first.id : null;
  }

  const all = msgs.map((m) => ({ ...m, key: "m" + m.id }));
  for (const p of pending.values()) {
    const q = p.extra.reply != null && msgs.find((x) => x.id === p.extra.reply);
    all.push({ key: "c" + p.cid, cid: p.cid, ts: p.ts, uid, name: me.name, critter: me.critter, text: p.text, re: {},
               reply: q ? { id: q.id, uid: q.uid, name: q.name, critter: q.critter, text: q.text } : null, at: p.extra.at, pending: p });
  }

  const frag = document.createDocumentFragment();
  let group = null, prev = null;
  for (const m of all) {
    const d = new Date(m.ts);
    const gap = prev ? m.ts - prev.ts : Infinity;
    const newDay = !prev || dayOf(d) !== dayOf(new Date(prev.ts));
    const isNew = m.id != null && m.id === newFrom;
    if (newDay || gap > 30 * 60000) frag.append(el("li", "sep", `${dayOf(d)} ${hhmm(d)}`));
    if (isNew) frag.append(el("li", "sep new", "New"));
    if (!group || isNew || newDay || gap > 30 * 60000 || prev.uid !== m.uid || gap > 5 * 60000) {
      group = drawGroup(m);
      frag.append(group.li);
    }
    group.stack.append(drawMsg(m, group.count++ === 0), group.when);   // the time moves after the last one
    group.when.textContent = hhmm(new Date(m.ts));
    prev = m;
  }
  list.replaceChildren(frag);
  fresh.clear();
  renderSeen(false);
  $("#empty").hidden = !loaded || all.length > 0;
  renderTyping(false);

  if (focusKey) {
    const again = list.querySelector(`.msg[data-key="${focusKey}"] .bubble`);
    if (again) again.focus({ preventScroll: true });
  }
  if (landNow) {
    landing = false;
    const line = list.querySelector(".sep.new");
    log.scrollTop = line ? line.offsetTop - 8 : log.scrollHeight;
  } else if (active && (toBottom || nearBottom)) log.scrollTop = log.scrollHeight;
  if (!tray.hidden) placeTray();
  markRead();
  showUnread();
}

function drawGroup(m) {
  const mine = m.uid === uid;
  const c = critterOf(m.critter);
  const li = el("li", "group" + (mine ? " mine" : ""));
  li.style.setProperty("--c", mine ? "var(--me)" : c.color);
  const stack = el("div", "stack");
  if (!mine) {
    const patch = el("span", "patch");
    const img = el("img");
    img.src = artSrc(c.art);
    img.alt = "";
    patch.append(img);
    li.append(patch);
    stack.append(el("div", "name", m.name));
  }
  const when = el("time", "when");
  li.append(stack);
  return { li, stack, when, count: 0 };
}

function drawMsg(m, first) {
  const box = el("div", "msg" + (first ? " first" : ""));
  box.dataset.key = m.key;
  if (m.id != null) box.dataset.id = m.id;
  if (fresh.has(m.key) && !calm.matches) box.classList.add("fresh");
  const q = m.reply && typeof m.reply === "object" ? m.reply : null;
  const forMe = !!(m.at && uid in m.at) && m.uid !== uid;
  if (forMe) box.classList.add("for-me");
  const bubble = el("div", "bubble");
  if (q) bubble.append(drawQuote(q));
  const body = el("span", "text");
  body.append(richText(m.text, m.at));
  bubble.append(body);
  if (!q && ONLY_EMOJI.test(m.text.trim())) bubble.classList.add("only-emoji");
  bubble.tabIndex = 0;
  bubble.setAttribute("aria-label", `${m.uid === uid ? "You" : m.name}, ${hhmm(new Date(m.ts))}` +
    `${q ? `, replying to ${q.uid === uid ? "you" : q.name}` : ""}${forMe ? ", mentions you" : ""}: ${m.text}`);
  box.append(bubble);
  if (m.pending) {
    box.classList.add(m.pending.failed ? "failed" : "sending");
    if (m.pending.failed) box.append(el("div", "oops", "Not sent. Tap to try again."));
    return box;
  }
  const re = Object.entries(m.re || {}).filter(([k, who]) => REACTION[k] && who && Object.keys(who).length);
  if (re.length) {
    const row = el("div", "reacts");
    for (const [k, who] of re) {
      const names = Object.values(who);
      const chip = el("button", "chip");
      chip.type = "button";
      chip.dataset.emoji = k;
      if (uid in who) chip.classList.add("mine");
      if (names.length === 1) chip.classList.add("solo");
      if (fresh.has(`r${m.id}-${k}`) && !calm.matches) chip.classList.add("pop");
      chip.title = `${REACTION[k].label}: ${names.join(", ")}`;
      chip.setAttribute("aria-label", `${REACTION[k].label} from ${names.join(", ")}${uid in who ? ". Tap to remove yours" : ""}`);
      const img = el("img");
      img.src = artSrc(REACTION[k].art);
      img.alt = "";
      chip.append(img);
      if (names.length > 1) chip.append(String(names.length));
      row.append(chip);
    }
    box.append(row);
  }
  const play = drawLinks(m);
  if (play) box.append(play);
  return box;
}

// The text, with links you can open and @names in bold (yours lit up).
function richText(text, at) {
  const frag = document.createDocumentFragment();
  const links = LINKS ? LINKS.find(text) : [];
  const names = Object.entries(at || {}).filter(([, n]) => n).sort((a, b) => b[1].length - a[1].length);
  const parts = [...links.map(escapeRe), ...names.map(([, n]) => atName(n))];
  if (!parts.length) { frag.append(text); return frag; }
  let last = 0;
  for (const found of text.matchAll(new RegExp(parts.join("|"), "giu"))) {
    const s = found[0];
    frag.append(text.slice(last, found.index));
    if (links.includes(s)) {
      const a = el("a", "link", s.replace(/^https?:\/\/(www\.)?/i, ""));
      a.href = LINKS.fullUrl(s);
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      frag.append(a);
    } else {
      const mine = names.some(([u, n]) => u === uid && ("@" + n).toLowerCase() === s.toLowerCase());
      frag.append(el("b", "at" + (mine ? " me" : ""), s));
    }
    last = found.index + s.length;
  }
  frag.append(text.slice(last));
  return frag;
}

// A reply's quote of what it answers: tap it to go there.
function drawQuote(q) {
  const b = el("button", "quote");
  b.type = "button";
  b.dataset.jump = q.id;
  b.setAttribute("aria-label", `Replying to ${q.uid === uid ? "you" : q.name}: ${q.text}. Show that message`);
  b.append(el("span", "quote-name", q.uid === uid ? "You" : q.name || "Someone"), el("span", "quote-text", q.text));
  return b;
}
function jumpTo(id) {
  const box = list.querySelector(`.msg[data-id="${Number(id)}"]`);
  if (!box) { toast("That message isn't in the chat anymore"); return; }
  box.scrollIntoView({ block: "center", behavior: calm.matches ? "auto" : "smooth" });
  box.classList.remove("flash");
  void box.offsetWidth;          // restart the animation
  box.classList.add("flash");
}

// Under a message with links: a card each (two at most) to play it on the TV
// or add it to the TV's queue.
function drawLinks(m) {
  if (!LINKS || m.pending) return null;
  const cards = [];
  for (const raw of LINKS.find(m.text).slice(0, 2)) {
    const t = LINKS.target(raw, linkAddons);
    if (t.error) continue;
    const p = LINKS.platformOf(t.url), vid = LINKS.youtubeId(t.url);
    const card = el("div", "play");
    card.style.setProperty("--brand", p ? p.color : "var(--mist)");
    const head = el("div", "play-head");
    if (vid) {
      const img = el("img", "play-thumb");
      img.alt = "";
      img.loading = "lazy";
      img.src = `https://i.ytimg.com/vi/${vid}/mqdefault.jpg`;
      img.addEventListener("error", () => img.remove(), { once: true });
      head.append(img);
    }
    const info = el("div", "play-info");
    let host = t.url;
    try { host = new URL(t.url).hostname.replace(/^www\./, ""); } catch { /* keep the link */ }
    info.append(el("span", "play-name", p ? p.name : host), el("span", "play-url", t.url.replace(/^https?:\/\/(www\.)?/i, "")));
    head.append(info);
    const go = el("button", "play-btn go"), queue = el("button", "play-btn");
    go.type = queue.type = "button";
    go.dataset.play = queue.dataset.queue = raw;
    go.append(svgIcon("play"), "Play on TV");
    queue.append(svgIcon("queue"), "Queue");
    go.setAttribute("aria-label", `Play ${t.what} on the TV`);
    queue.setAttribute("aria-label", `Add ${t.what} to the TV's queue`);
    const acts = el("div", "play-acts");
    acts.append(go, queue);
    card.append(head, acts);
    cards.push(card);
  }
  if (!cards.length) return null;
  const box = el("div", "plays");
  box.append(...cards);
  return box;
}

// "Seen by": under the last message, the faces of those who've read it
// (not whoever wrote it, not you, never the TV).
function drawSeen(m) {
  const who = Object.entries(seen).filter(([u, s]) => s && s.id >= m.id && u !== m.uid && u !== uid && u !== "tv")
    .map(([, s]) => s);
  if (!who.length) return null;
  const row = el("div", "seenby");
  const names = who.map((s) => s.name || "Someone");
  row.title = `Seen by ${joinNames(names)}`;
  for (const s of who.slice(0, 6)) row.append(face(s.critter));
  if (who.length > 6) row.append(el("span", "seen-more", `+${who.length - 6}`));
  row.append(el("span", "sr", `Seen by ${joinNames(names)}`));
  return row;
}
function renderSeen(scroll = true) {
  const nearBottom = active && atBottom();
  list.querySelectorAll(".seenby").forEach((x) => x.remove());
  const last = msgs[msgs.length - 1];
  const box = last && list.querySelector(`.msg[data-id="${last.id}"]`);
  const row = box && drawSeen(last);
  if (row) box.closest(".stack").append(row);      // after the time
  if (scroll && nearBottom) log.scrollTop = log.scrollHeight;
}

// ---- read up to here: the count (the remote's Chat tab, this page's title) and "Seen by"
let readTimer = null;
function markRead() {
  if (!loaded || !active || document.hidden || !atBottom()) return;
  const last = msgs[msgs.length - 1];
  if (!last || last.id <= readId) return;
  readId = last.id;
  store("chat.read", readId);
  showUnread();
  tellRead();
}
function tellRead() {
  if (readTimer || !me || !readId) return;
  readTimer = setTimeout(() => {          // one for a burst
    readTimer = null;
    if (me && readId) announce("read", { uid, name: me.name, critter: me.critter, id: readId }).catch(() => {});
  }, 700);
}
const unread = () => msgs.filter((m) => m.id > readId && m.uid !== uid).length;
let unreadWas = -1;
function showUnread() {
  const n = unread();
  if (n !== unreadWas) {
    unreadWas = n;
    if (opts.onUnread) opts.onUnread(n);
  }
  showJump();
}

// Scrolled up a long way: a button down to the newest, with how many are new.
const jump = $("#jump");
function showJump() {
  const far = active && loaded && log.scrollHeight - log.scrollTop - log.clientHeight > 240;
  const n = far ? unread() : 0;
  jump.hidden = !far;
  jump.classList.toggle("has-n", n > 0);
  $("#jump-n").textContent = n ? `${n} new` : "";
  jump.setAttribute("aria-label", n ? `${n} new. Go to the newest message` : "Go to the newest message");
}
jump.addEventListener("click", () => log.scrollTo({ top: log.scrollHeight, behavior: calm.matches ? "auto" : "smooth" }));
let scrollTimer;
log.addEventListener("scroll", () => {
  clearTimeout(scrollTimer);
  scrollTimer = setTimeout(() => { markRead(); showJump(); }, 120);
}, { passive: true });

// ---- who's here: whoever else has the chat open, under the title ------------------
function renderHere() {
  const box = $("#here"), seenUid = new Set();
  const others = here.filter((p) => p && p.uid && p.uid !== uid && p.uid !== "tv" && !seenUid.has(p.uid) && seenUid.add(p.uid));
  if (!others.length) { box.hidden = true; return; }
  const faces = el("span", "faces");
  for (const p of others.slice(0, 5)) {
    const f = face(p.critter);
    f.title = p.name;
    faces.append(f);
  }
  const names = others.map((p) => p.name || "Someone");
  const text = names.length === 1 ? `${names[0]} is here`
    : names.length <= 3 ? `${joinNames(names)} are here`
    : `${names.slice(0, 2).join(", ")} and ${names.length - 2} more are here`;
  box.replaceChildren(faces, el("span", "here-text", text));
  box.hidden = false;
}
// "here" only while the chat is on screen: in the remote, while its tab is open
function hello() {
  if (me && active && !document.hidden) announce("here", { uid, name: me.name, critter: me.critter }).catch(() => {});
}
function bye() {
  // keepalive: it still goes out while the page closes
  try {
    fetch("/jsonrpc", {
      method: "POST", keepalive: true, headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ jsonrpc: "2.0", id: ++rpcId, method: "JSONRPC.NotifyAll",
                             params: { sender: SENDER, message: "gone", data: { uid } } }),
    }).catch(() => {});
  } catch { /* closing anyway */ }
}
setInterval(hello, HERE_EVERY);
addEventListener("pagehide", () => { if (active) bye(); });

// ---- play on TV --------------------------------------------------------------------
// Which of the remote's helpers the TV has (as the remote asks): Play Link
// (yt-dlp) and SoundCloud. Without Play Link, links go straight to Kodi.
const linkAddons = {};
const linkAddonsReady = (async () => {
  if (!LINKS) return;
  await Promise.all([LINKS.LINK_ADDON, LINKS.SC_ADDON].map(async (addonid) => {
    try {
      const r = await rpc("Addons.GetAddonDetails", { addonid, properties: ["enabled"] });
      linkAddons[addonid] = !!(r && r.addon && r.addon.enabled);
    } catch { linkAddons[addonid] = false; }
  }));
  if (loaded) render();
})();
async function playLink(raw, queue, btn) {
  if (opts.play) { opts.play(raw, queue); return; }    // the remote: as from its Send tab
  await linkAddonsReady;
  const t = LINKS.target(raw, linkAddons);
  if (t.error) { toast(t.error); return; }
  btn.disabled = true;
  try {
    if (queue) {
      const players = await rpc("Player.GetActivePlayers");
      const p = players.find((x) => x.type === "video") || players[0];
      if (p) {
        const [props, item] = await Promise.all([
          rpc("Player.GetProperties", { playerid: p.playerid, properties: ["live", "playlistid"] }),
          rpc("Player.GetItem", { playerid: p.playerid, properties: ["file"] }),
        ]);
        const it = item.item || {};
        if (props.live || it.type === "channel" || /^pvr:\/\//.test(it.file || "")) {
          toast("Live TV is on, and it has no queue. Tap Play on TV to switch.");
          return;
        }
        await rpc("Playlist.Add", { playlistid: props.playlistid >= 0 ? props.playlistid : 1, item: { file: t.file } });
        toast("Added to the TV's queue");
        return;
      }
    }
    await rpc("Player.Open", { item: { file: t.file } });
    toast(queue ? `Nothing was on, so ${t.what} is starting now` : `Starting ${t.what} on the TV…`);
  } catch (e) {
    toast(e instanceof Refused ? `The TV couldn't play ${t.what}` : "Can't reach the TV");
  } finally {
    btn.disabled = false;
  }
}

const typingBox = $("#typing");
function renderTyping(scroll = true) {
  const now = Date.now();
  for (const [k, t] of typers) if (t.until <= now) typers.delete(k);
  const nearBottom = active && atBottom();
  typingBox.replaceChildren(...[...typers.values()].map((t) => {
    const c = critterOf(t.critter);
    const row = el("div", "typer");
    row.style.setProperty("--c", c.color);
    const patch = el("span", "patch");
    const img = el("img");
    img.src = artSrc(c.art);
    img.alt = "";
    patch.append(img);
    const dots = el("span", "dots");
    dots.setAttribute("aria-hidden", "true");
    dots.append(el("i"), el("i"), el("i"));
    row.append(patch, dots, el("span", "typer-name", `${t.name} is typing`));
    return row;
  }));
  typingBox.hidden = typers.size === 0;
  if (scroll && nearBottom) log.scrollTop = log.scrollHeight;
}

const live = $("#live");
function say(text) { live.textContent = ""; setTimeout(() => { live.textContent = text; }, 50); }

// ---- reacting: hold a message (or right-click it, or Enter), or double-tap for a heart --
const tray = $("#tray");
let trayFor = null;          // the message's id
for (const [k, art, label] of REACTIONS) {
  const b = el("button");
  b.type = "button";
  b.setAttribute("role", "menuitemradio");
  b.dataset.emoji = k;
  b.setAttribute("aria-label", label);
  b.title = label;
  const img = el("img");
  img.src = artSrc(art);
  img.alt = "";
  b.append(img);
  tray.append(b);
}
{
  const b = el("button", "tray-reply");
  b.type = "button";
  b.setAttribute("role", "menuitem");
  b.dataset.act = "reply";
  b.setAttribute("aria-label", "Reply");
  b.title = "Reply";
  b.append(svgIcon("reply"));
  tray.append(el("span", "tray-sep"), b);
}
function openTray(id) {
  const m = msgs.find((x) => x.id === id);
  if (!m) return;
  trayFor = id;
  for (const b of tray.querySelectorAll("[data-emoji]")) b.setAttribute("aria-checked", String(!!(m.re && m.re[b.dataset.emoji] && uid in m.re[b.dataset.emoji])));
  tray.hidden = false;
  placeTray();
  tray.firstElementChild.focus({ preventScroll: true });
}
function placeTray() {
  const bubble = list.querySelector(`.msg[data-id="${trayFor}"] .bubble`);
  if (!bubble) { closeTray(); return; }
  // the tray's own size, not its box mid-animation (it opens from 60%)
  const r = bubble.getBoundingClientRect(), t = { width: tray.offsetWidth, height: tray.offsetHeight };
  const top0 = log.getBoundingClientRect().top + 6;
  let top = r.top - t.height - 8;
  if (top < top0) top = r.bottom + 8;
  const mine = !!bubble.closest(".mine");
  let left = mine ? r.right - t.width : r.left;
  left = Math.max(8, Math.min(left, innerWidth - t.width - 8));
  tray.style.top = `${Math.round(top)}px`;
  tray.style.left = `${Math.round(left)}px`;
}
function closeTray(refocus) {
  if (tray.hidden) return;
  tray.hidden = true;
  const back = refocus && list.querySelector(`.msg[data-id="${trayFor}"] .bubble`);
  trayFor = null;
  if (back) back.focus({ preventScroll: true });
}
tray.addEventListener("click", (e) => {
  const b = e.target.closest("button");
  if (!b || trayFor == null) return;
  if (b.dataset.act === "reply") {
    const id = trayFor;
    closeTray();
    startReply(id);
    return;
  }
  react(trayFor, b.dataset.emoji);
  closeTray(true);
});
tray.addEventListener("keydown", (e) => {
  const items = [...tray.querySelectorAll("button")], i = items.indexOf(root.activeElement);
  if (e.key === "Escape") { e.preventDefault(); closeTray(true); }
  else if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
    e.preventDefault();
    items[(i + (e.key === "ArrowRight" ? 1 : items.length - 1)) % items.length].focus();
  } else if (e.key === "Tab") closeTray();
});
// a tap anywhere else closes it (the page's own taps too: they come in through the document)
document.addEventListener("pointerdown", (e) => { if (!tray.hidden && !e.composedPath().includes(tray)) closeTray(); }, true);
log.addEventListener("scroll", () => { if (!tray.hidden) placeTray(); }, { passive: true });
addEventListener("resize", () => { if (!tray.hidden) placeTray(); });

let press = null, lastTap = null;
const HOLD = 420;
list.addEventListener("pointerdown", (e) => {
  const bubble = e.target.closest(".bubble");
  if (!bubble || e.button > 0) return;
  const box = bubble.closest(".msg");
  if (!box.dataset.id) return;
  press = {
    x: e.clientX, y: e.clientY, box,
    timer: setTimeout(() => {
      press = null;
      lastTap = null;
      if (navigator.vibrate) navigator.vibrate(8);
      openTray(Number(box.dataset.id));
    }, HOLD),
  };
});
list.addEventListener("pointermove", (e) => {
  if (press && Math.hypot(e.clientX - press.x, e.clientY - press.y) > 10) { clearTimeout(press.timer); press = null; }
});
function endPress() { if (press) { clearTimeout(press.timer); press = null; return true; } return false; }
list.addEventListener("pointercancel", endPress);
list.addEventListener("pointerup", (e) => {
  const tapped = endPress();
  const box = e.target.closest(".msg");
  if (!tapped || !box) return;
  if (box.classList.contains("failed")) { retry(box.dataset.key.slice(1)); return; }
  if (!box.dataset.id || !e.target.closest(".bubble")) return;
  const now = performance.now();
  if (lastTap && lastTap.box === box && now - lastTap.t < 320) {
    lastTap = null;
    const m = msgs.find((x) => x.id === Number(box.dataset.id));
    if (m && !(m.re && m.re.heart && uid in m.re.heart)) react(m.id, "heart");   // double-tap only adds
  } else lastTap = { box, t: now };
});
list.addEventListener("contextmenu", (e) => {
  const box = e.target.closest(".msg");
  if (!box || !box.dataset.id) return;
  e.preventDefault();
  endPress();
  openTray(Number(box.dataset.id));
});
list.addEventListener("keydown", (e) => {
  if (!e.target.classList.contains("bubble") || (e.key !== "Enter" && e.key !== " ")) return;
  const box = e.target.closest(".msg");
  e.preventDefault();
  if (box.classList.contains("failed")) retry(box.dataset.key.slice(1));
  else if (box.dataset.id) openTray(Number(box.dataset.id));
});
list.addEventListener("click", (e) => {
  const chip = e.target.closest(".chip"), quote = e.target.closest(".quote"), play = e.target.closest(".play-btn");
  if (chip) react(Number(chip.closest(".msg").dataset.id), chip.dataset.emoji);
  else if (quote) jumpTo(quote.dataset.jump);
  else if (play) playLink(play.dataset.play || play.dataset.queue, !play.dataset.play, play);
});

// ---- composing ---------------------------------------------------------------------
const text = $("#text"), sendBtn = $("#send");
let lastTyping = 0;
function autosize() {
  text.style.height = "auto";
  const border = text.offsetHeight - text.clientHeight;
  text.style.height = `${Math.min(text.scrollHeight + border, 140)}px`;
}
text.addEventListener("input", () => {
  autosize();
  updateMention();
  sendBtn.disabled = !text.value.trim();
  if (me && text.value.trim() && Date.now() - lastTyping > TYPING_EVERY) {
    lastTyping = Date.now();
    announce("typing", { uid, name: me.name, critter: me.critter }).catch(() => {});
  }
});
text.addEventListener("keydown", (e) => {
  if (mention && !e.isComposing) {             // the @ list is open: arrows pick, Enter or Tab takes
    const n = mention.matches.length;
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      mention.index = (mention.index + (e.key === "ArrowDown" ? 1 : n - 1)) % n;
      drawMention();
      return;
    }
    if ((e.key === "Enter" && !e.shiftKey) || e.key === "Tab") { e.preventDefault(); pickMention(mention.matches[mention.index]); return; }
    if (e.key === "Escape") { e.preventDefault(); closeMention(); return; }
  }
  if (e.key === "Escape" && replyTo != null) { e.preventDefault(); cancelReply(); return; }
  // Enter sends; Shift+Enter is a new line. (While an IME is composing, Enter is its own.)
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#compose").requestSubmit(); }
});
text.addEventListener("click", updateMention);
// The phone's keyboard is up for the box: the remote hides its tab bar to make
// room. Up means the visible height is well short of the page's (not zoomed
// in), not just the focus: Android's Back closes the keyboard and leaves it.
let composing = false;
function keyboardUp() {
  const vv = window.visualViewport;
  if (!vv) return true;
  return Math.abs(vv.scale - 1) < .01 && document.documentElement.clientHeight - vv.height > 150;
}
function checkComposing() {
  const on = active && root.activeElement === text && keyboardUp();
  if (on === composing) return;
  composing = on;
  if (opts.onCompose) opts.onCompose(on);
}
text.addEventListener("focus", checkComposing);
text.addEventListener("blur", () => setTimeout(() => {
  if (root.activeElement === text) return;
  closeMention();
  checkComposing();
}, 150));
// Send and the reply's × keep the focus in the box, so the keyboard stays up
// and nothing moves under the finger.
for (const b of [sendBtn, $("#replying-x")]) {
  b.addEventListener("pointerdown", (e) => { if (root.activeElement === text) e.preventDefault(); });
  b.addEventListener("mousedown", (e) => { if (root.activeElement === text) e.preventDefault(); });
}
$("#compose").addEventListener("submit", (e) => {
  e.preventDefault();
  const value = text.value.trim().slice(0, MAX_TEXT);
  if (!value) return;
  if (!me) { openWho(); return; }
  const extra = {};
  if (replyTo != null && msgs.some((m) => m.id === replyTo)) extra.reply = replyTo;
  const at = mentionsIn(value);
  if (Object.keys(at).length) extra.at = at;
  text.value = "";
  autosize();
  sendBtn.disabled = true;
  lastTyping = 0;
  cancelReply();
  closeMention();
  picked.clear();
  send(value, undefined, extra);
  text.focus();
});

// Replying: the message answered shows above the box until it's sent.
let replyTo = null;          // its id
function startReply(id) {
  const m = msgs.find((x) => x.id === id);
  if (!m) return;
  if (!me) { openWho(); return; }
  const nearBottom = atBottom();
  replyTo = id;
  const bar = $("#replying");
  bar.style.setProperty("--c", m.uid === uid ? "var(--me)" : critterOf(m.critter).color);
  $("#replying-name").textContent = m.uid === uid ? "yourself" : m.name;
  $("#replying-snip").textContent = m.text;
  bar.hidden = false;
  if (nearBottom) log.scrollTop = log.scrollHeight;
  text.focus();
}
function cancelReply() {
  replyTo = null;
  $("#replying").hidden = true;
}
$("#replying-x").addEventListener("click", () => { cancelReply(); text.focus(); });

// @mentions: typing @ lists the people in the chat (who's here, and who has
// said something); picking one puts "@Name " in the text. The message carries
// {uid: name} of everyone named, so it lights up on their phone.
const mentionBox = $("#mention");
const picked = new Map();    // uid -> name picked from the list for this message
let mention = null;          // the open list: {start, end, matches, index}
function people() {
  const byUid = new Map();
  for (const m of msgs) if (m.uid !== uid && m.uid !== "tv") byUid.set(m.uid, { uid: m.uid, name: m.name, critter: m.critter });
  for (const p of here) if (p && p.uid && p.uid !== uid && p.uid !== "tv") byUid.set(p.uid, p);
  return [...byUid.values()].filter((p) => p.name);
}
function updateMention() {
  const pos = text.selectionStart;
  const found = pos === text.selectionEnd && /(^|\s)@([^\s@]{0,20})$/u.exec(text.value.slice(0, pos));
  if (!found) { closeMention(); return; }
  const q = found[2].toLowerCase();
  const matches = people()
    .filter((p) => p.name.toLowerCase().split(/\s+/).some((w) => w.startsWith(q)))
    .sort((a, b) => a.name.localeCompare(b.name))
    .slice(0, 5);
  if (!matches.length) { closeMention(); return; }
  const was = mention && mention.matches[mention.index];
  const index = Math.max(0, matches.findIndex((p) => was && p.uid === was.uid));
  mention = { start: pos - found[2].length - 1, end: pos, matches, index };
  drawMention();
}
function drawMention() {
  mentionBox.replaceChildren(...mention.matches.map((p, i) => {
    const li = el("li", "mention-item");
    li.id = "mention-" + i;
    li.setAttribute("role", "option");
    li.setAttribute("aria-selected", String(i === mention.index));
    li.append(face(p.critter), el("span", null, p.name));
    li.addEventListener("pointerdown", (e) => e.preventDefault());     // keep the keyboard up
    li.addEventListener("click", () => pickMention(p));
    return li;
  }));
  mentionBox.hidden = false;
  text.setAttribute("aria-activedescendant", "mention-" + mention.index);
}
function closeMention() {
  if (!mention) return;
  mention = null;
  mentionBox.hidden = true;
  text.removeAttribute("aria-activedescendant");
}
function pickMention(p) {
  const { start, end } = mention;
  const insert = "@" + p.name + " ";
  text.value = text.value.slice(0, start) + insert + text.value.slice(end);
  text.setSelectionRange(start + insert.length, start + insert.length);
  picked.set(p.uid, p.name);
  closeMention();
  autosize();
  sendBtn.disabled = !text.value.trim();
  text.focus();
}
// who a message names: the people picked from the list, then anyone else
// whose "@Name" is in it
function mentionsIn(value) {
  const at = {}, names = new Set();
  const has = (name) => new RegExp(atName(name), "iu").test(value);
  for (const [u, n] of picked) if (has(n)) { at[u] = n; names.add(n.toLowerCase()); }
  for (const p of people()) if (!names.has(p.name.toLowerCase()) && has(p.name)) at[p.uid] = p.name;
  return at;
}

// ---- who's chatting -------------------------------------------------------------------
// On the chat's own page a name is needed before anything else. In the remote
// it can wait ("Not now"): it asks again when you send or react.
const who = $("#who"), whoForm = $("#who-form"), nameInput = $("#name"), grid = $("#critters");
for (const [id, art, color, label] of CRITTERS) {
  const lab = el("label");
  lab.style.setProperty("--pick-c", color);
  const input = el("input");
  input.type = "radio";
  input.name = "critter";
  input.value = id;
  input.setAttribute("aria-label", label);
  const patch = el("span", "patch");
  const img = el("img");
  img.src = artSrc(art);
  img.alt = "";
  patch.append(img);
  lab.append(input, patch);
  grid.append(lab);
}
let askedWho = false;
function openWho() {
  closeTray();
  if (who.open) return;
  askedWho = true;
  const first = !me;
  nameInput.value = me ? me.name : "";
  whoForm.elements.critter.value = me ? me.critter : CRITTERS[Math.floor(Math.random() * CRITTERS.length)][0];
  $("#who-title").textContent = first ? "Who's chatting?" : "Change your name and critter";
  $("#who-save").textContent = first ? "Join the chat" : "Save";
  $("#who-cancel").textContent = first ? "Not now" : "Cancel";
  $("#who-cancel").hidden = first && standalone;
  who.showModal();
  if (first) nameInput.focus();
}
who.addEventListener("cancel", (e) => { if (!me && standalone) e.preventDefault(); });   // the chat's own page needs a name
$("#who-cancel").addEventListener("click", () => who.close());
whoForm.addEventListener("submit", (e) => {
  const name = nameInput.value.replace(/\s+/g, " ").trim().slice(0, 20);
  if (!name) { e.preventDefault(); nameInput.focus(); return; }
  me = { name, critter: whoForm.elements.critter.value || "cat" };
  store("chat.me", me);
  paintMe();
  render();
  hello();
  tellRead();
  setTimeout(() => text.focus(), 50);
});
$("#me").addEventListener("click", openWho);

// The other page on this phone (the remote, or the chat's own page in another
// tab) read something, or changed your name.
addEventListener("storage", (e) => {
  if (e.key === "chat.read") {
    const r = stored("chat.read");
    if (typeof r === "number" && r > readId) { readId = r; showUnread(); }
  } else if (e.key === "chat.me") {
    const m = validMe(stored("chat.me"));
    if (m) { me = m; paintMe(); render(); }
  }
});

// ---- live updates ---------------------------------------------------------------------
// The remote shares its own WebSocket (opts.live, notify, resync); the chat's
// own page opens one.
let ws = null, wsOk = false, wsTries = 0, wsTimer;
const isLive = () => (ownSocket ? wsOk : !!opts.live());
function connectWs() {
  if (!ownSocket || !("WebSocket" in window) || document.hidden || (ws && ws.readyState <= 1)) return;
  clearTimeout(wsTimer);
  try { ws = new WebSocket(`ws://${location.hostname}:${WS_PORT}/jsonrpc`); } catch { return; }
  ws.onopen = () => { wsOk = true; wsTries = 0; loadHistory(); };    // catch up on what was missed
  ws.onmessage = (ev) => {
    let m;
    try { m = JSON.parse(ev.data); } catch { return; }
    if (m && m.method && m.params && m.params.sender === SENDER) onNotify(m.method, m.params.data);
  };
  ws.onclose = () => {
    wsOk = false;
    ws = null;
    if (!document.hidden) wsTimer = setTimeout(connectWs, Math.min(30000, 2000 * 2 ** wsTries++));
  };
}
// Without a WebSocket, read the history every 3 seconds while the chat is on
// screen, every 15 otherwise: for the count, and on its own page for the "(2)"
// in a background tab's title (the WebSocket is closed there).
let lastPoll = 0;
setInterval(() => {
  if (isLive() || (document.hidden && !standalone)) return;
  if (Date.now() - lastPoll < (active && !document.hidden ? 2500 : 14500)) return;
  lastPoll = Date.now();
  loadHistory();
}, 3000);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { if (active) bye(); if (ws) ws.close(); return; }
  hello();
  loadHistory();
  connectWs();
});

// The keyboard on phones: the page keeps the chat's box just above it, with
// the visible height (--app-h on the page). At the bottom, the newest
// messages stay in view as the keyboard comes up.
function fitViewport() {
  const vv = window.visualViewport;
  if (!vv) return;
  const stick = active && loaded && atBottom();
  document.documentElement.style.setProperty("--app-h", `${vv.height}px`);
  if (vv.offsetTop && active) window.scrollTo(0, 0);
  checkComposing();
  if (stick) log.scrollTop = log.scrollHeight;
  if (!tray.hidden) placeTray();
}
if (window.visualViewport) {
  visualViewport.addEventListener("resize", fitViewport);
  visualViewport.addEventListener("scroll", fitViewport);
}

$("#retry").addEventListener("click", () => { loadHistory(); connectWs(); });

// ---- on screen, or not (the remote's Chat tab) ------------------------------------------
function setActive(on) {
  on = !!on;
  if (on === active) return;
  active = on;
  if (on) {
    landing = true;
    if (loaded) render();
    hello();
    if (!me && !askedWho) openWho();
  } else {
    closeTray();
    closeMention();
    if (who.open) who.close();
    if (root.activeElement) root.activeElement.blur();
    checkComposing();
    newFrom = null;
    showJump();
    bye();
  }
}

// ---- start ----------------------------------------------------------------------------
paintMe();
fitViewport();
loadHistory();
checkKeeper();
connectWs();
if (active) {
  hello();
  if (!me) openWho();
}
return { notify: onNotify, resync: loadHistory, setActive };
}

return { mount };
})();
