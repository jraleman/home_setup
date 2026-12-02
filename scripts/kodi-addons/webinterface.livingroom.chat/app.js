/* Living room chat. Everything goes through Kodi on the same address:
   - sending is a Kodi announcement (JSON-RPC JSONRPC.NotifyAll, sender
     "livingroom.chat"): say, react, typing;
   - the Chat add-on on the TV (script.livingroom.chat) stores each message and
     answers with said / reacted, which every phone hears on Kodi's WebSocket
     (port 9090);
   - the last 100 messages are in the Home window property LivingRoom.Chat,
     read with XBMC.GetInfoLabels when the page opens, after the WebSocket
     reconnects, and every 3 seconds when there's no WebSocket.
   See script.livingroom.chat/chat.py for the messages themselves. */
"use strict";

const SENDER = "livingroom.chat";
const KEEPER = "script.livingroom.chat";
const PROP = "Window(Home).Property(LivingRoom.Chat)";
const WS_PORT = 9090;
const MAX_TEXT = 500;
const TYPING_EVERY = 2500, TYPING_FOR = 5000;   // ms
const NOT_SENT_AFTER = 8000;                    // ms without "said"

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

const $ = (sel, root = document) => root.querySelector(sel);
const calm = matchMedia("(prefers-reduced-motion: reduce)");
function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}
const artSrc = (code) => `art/${code}.svg`;
const critterOf = (id) => CRITTER[id] || CRITTER.cat;
function randomId() {
  // crypto.randomUUID needs https; getRandomValues works on the TV's http address
  const b = crypto.getRandomValues(new Uint8Array(12));
  return [...b].map((x) => x.toString(16).padStart(2, "0")).join("");
}
function store(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* private mode */ } }
function stored(key) { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } }

// ---- who am I -------------------------------------------------------------------
// uid stays the same when you change your name or critter, so your old
// messages stay on your side.
const uid = stored("chat.uid") || randomId();
store("chat.uid", uid);
let me = stored("chat.me");          // { name, critter } or null before the first visit
if (me && (!me.name || !CRITTER[me.critter] || me.critter === "tv")) me = null;

function paintMe() {
  const c = critterOf(me && me.critter);
  document.documentElement.style.setProperty("--me", c.color);
  $("#me-art").src = artSrc(c.art);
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

let offline = false;
function setOffline(on) {
  if (on === offline) return;
  offline = on;
  $("#offline").hidden = !on;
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
let msgs = [];                   // from the TV, oldest first: {id, ts, uid, cid, name, critter, text, re}
const pending = new Map();       // cid -> {cid, text, ts, failed}: sent, not stored yet
const typers = new Map();        // uid -> {name, critter, until}
const fresh = new Set();         // keys ("m12", "c<cid>") that pop in on the next render
let loaded = false;

async function loadHistory() {
  let r;
  try { r = await rpc("XBMC.GetInfoLabels", { labels: [PROP] }); } catch { return; }
  let list;
  try { list = JSON.parse(r[PROP] || "[]"); } catch { list = []; }
  if (!Array.isArray(list)) return;
  // a message heard on the WebSocket after the TV answered stays
  const newest = list.length ? list[list.length - 1].id : 0;
  for (const m of msgs) if (m.id > newest) list.push(m);
  const before = new Set(msgs.map((m) => m.id));
  if (loaded) for (const m of list) if (!before.has(m.id) && !isPendingOf(m)) fresh.add("m" + m.id);
  msgs = list;
  for (const m of msgs) settle(m);
  loaded = true;
  render();
}
const isPendingOf = (m) => m.uid === uid && pending.has(m.cid);
function settle(m) { if (m.uid === uid) pending.delete(m.cid); }

function onNotify(method, d) {
  if (!d || typeof d !== "object") return;
  if (method === "Other.said") {
    if (!isPendingOf(d)) fresh.add("m" + d.id);
    settle(d);
    typers.delete(d.uid);
    const i = msgs.findIndex((m) => m.id === d.id);
    if (i >= 0) msgs[i] = d; else msgs.push(d);
    msgs.sort((a, b) => a.id - b.id);
    if (msgs.length > 100) msgs = msgs.slice(-100);
    if (d.uid !== uid) say(`${d.name}: ${d.text}`);
    render();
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
async function send(text, cid = randomId()) {
  if (!me) { openWho(); return; }
  pending.set(cid, { cid, text, ts: Date.now(), failed: false });
  fresh.add("c" + cid);
  render(true);
  try {
    await announce("say", { uid, name: me.name, critter: me.critter, text, cid });
  } catch {
    const p = pending.get(cid);
    if (p) { p.failed = true; render(); }
    return;
  }
  if (!wsOk) setTimeout(loadHistory, 600);
  setTimeout(() => {
    const p = pending.get(cid);
    if (p && !p.failed) { p.failed = true; render(); }
  }, NOT_SENT_AFTER);
}
function retry(cid) {
  const p = pending.get(cid);
  if (!p) return;
  pending.delete(cid);
  send(p.text, cid);          // the same cid: if it did arrive, the TV doesn't store it twice
}
async function react(id, emoji) {
  if (!me) { openWho(); return; }
  try { await announce("react", { uid, name: me.name, id, emoji }); } catch { return; }
  if (!wsOk) setTimeout(loadHistory, 500);
}

// ---- drawing -------------------------------------------------------------------------
const log = $("#log"), list = $("#msgs");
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

function render(toBottom) {
  const nearBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 90;
  const focused = document.activeElement && document.activeElement.closest && document.activeElement.closest(".msg");
  const focusKey = focused && focused.dataset.key;

  const all = msgs.map((m) => ({ ...m, key: "m" + m.id }));
  for (const p of pending.values()) {
    all.push({ key: "c" + p.cid, cid: p.cid, ts: p.ts, uid, name: me.name, critter: me.critter, text: p.text, re: {}, pending: p });
  }

  const frag = document.createDocumentFragment();
  let group = null, prev = null;
  for (const m of all) {
    const d = new Date(m.ts);
    const gap = prev ? m.ts - prev.ts : Infinity;
    const newDay = !prev || dayOf(d) !== dayOf(new Date(prev.ts));
    if (newDay || gap > 30 * 60000) frag.append(el("li", "sep", `${dayOf(d)} ${hhmm(d)}`));
    if (!group || newDay || gap > 30 * 60000 || prev.uid !== m.uid || gap > 5 * 60000) {
      group = drawGroup(m);
      frag.append(group.li);
    }
    group.stack.append(drawMsg(m, group.count++ === 0), group.when);   // the time moves after the last one
    group.when.textContent = hhmm(new Date(m.ts));
    prev = m;
  }
  list.replaceChildren(frag);
  fresh.clear();
  $("#empty").hidden = !loaded || all.length > 0;
  renderTyping(false);

  if (focusKey) {
    const again = list.querySelector(`.msg[data-key="${focusKey}"] .bubble`);
    if (again) again.focus({ preventScroll: true });
  }
  if (toBottom || nearBottom) log.scrollTop = log.scrollHeight;
  if (!tray.hidden) placeTray();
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
  const bubble = el("div", "bubble", m.text);
  if (ONLY_EMOJI.test(m.text.trim())) bubble.classList.add("only-emoji");
  bubble.tabIndex = 0;
  bubble.setAttribute("aria-label", `${m.uid === uid ? "You" : m.name}, ${hhmm(new Date(m.ts))}: ${m.text}`);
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
  return box;
}

const typingBox = $("#typing");
function renderTyping(scroll = true) {
  const now = Date.now();
  for (const [k, t] of typers) if (t.until <= now) typers.delete(k);
  const nearBottom = log.scrollHeight - log.scrollTop - log.clientHeight < 90;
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
function openTray(id) {
  const m = msgs.find((x) => x.id === id);
  if (!m) return;
  trayFor = id;
  for (const b of tray.children) b.setAttribute("aria-checked", String(!!(m.re && m.re[b.dataset.emoji] && uid in m.re[b.dataset.emoji])));
  tray.hidden = false;
  placeTray();
  tray.firstElementChild.focus({ preventScroll: true });
}
function placeTray() {
  const bubble = list.querySelector(`.msg[data-id="${trayFor}"] .bubble`);
  if (!bubble) { closeTray(); return; }
  const r = bubble.getBoundingClientRect(), t = tray.getBoundingClientRect();
  const top0 = $(".top").getBoundingClientRect().bottom + 6;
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
  react(trayFor, b.dataset.emoji);
  closeTray(true);
});
tray.addEventListener("keydown", (e) => {
  const items = [...tray.children], i = items.indexOf(document.activeElement);
  if (e.key === "Escape") { e.preventDefault(); closeTray(true); }
  else if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
    e.preventDefault();
    items[(i + (e.key === "ArrowRight" ? 1 : items.length - 1)) % items.length].focus();
  } else if (e.key === "Tab") closeTray();
});
document.addEventListener("pointerdown", (e) => { if (!tray.hidden && !tray.contains(e.target)) closeTray(); }, true);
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
  const chip = e.target.closest(".chip");
  if (!chip) return;
  react(Number(chip.closest(".msg").dataset.id), chip.dataset.emoji);
});

// ---- composing ---------------------------------------------------------------------
const text = $("#text"), sendBtn = $("#send");
let lastTyping = 0;
function autosize() {
  text.style.height = "auto";
  text.style.height = `${Math.min(text.scrollHeight, 140)}px`;
}
text.addEventListener("input", () => {
  autosize();
  sendBtn.disabled = !text.value.trim();
  if (me && text.value.trim() && Date.now() - lastTyping > TYPING_EVERY) {
    lastTyping = Date.now();
    announce("typing", { uid, name: me.name, critter: me.critter }).catch(() => {});
  }
});
text.addEventListener("keydown", (e) => {
  // Enter sends; Shift+Enter is a new line. (While an IME is composing, Enter is its own.)
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#compose").requestSubmit(); }
});
$("#compose").addEventListener("submit", (e) => {
  e.preventDefault();
  const value = text.value.trim().slice(0, MAX_TEXT);
  if (!value) return;
  if (!me) { openWho(); return; }
  text.value = "";
  autosize();
  sendBtn.disabled = true;
  lastTyping = 0;
  send(value);
  text.focus();
});

// ---- who's chatting -------------------------------------------------------------------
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
function pickColour() {
  const picked = whoForm.elements.critter.value;
  who.style.setProperty("--pick", critterOf(picked).color);
}
grid.addEventListener("change", pickColour);
function openWho() {
  closeTray();
  const first = !me;
  nameInput.value = me ? me.name : "";
  const pick = me ? me.critter : CRITTERS[Math.floor(Math.random() * CRITTERS.length)][0];
  whoForm.elements.critter.value = pick;
  pickColour();
  $("#who-title").textContent = first ? "Who's chatting?" : "Change your name and critter";
  $("#who-save").textContent = first ? "Join the chat" : "Save";
  $("#who-cancel").hidden = first;
  who.showModal();
  if (first) nameInput.focus();
}
who.addEventListener("cancel", (e) => { if (!me) e.preventDefault(); });   // the first time, a name is needed
$("#who-cancel").addEventListener("click", () => who.close());
whoForm.addEventListener("submit", (e) => {
  const name = nameInput.value.replace(/\s+/g, " ").trim().slice(0, 20);
  if (!name) { e.preventDefault(); nameInput.focus(); return; }
  me = { name, critter: whoForm.elements.critter.value || "cat" };
  store("chat.me", me);
  paintMe();
  render();
  setTimeout(() => text.focus(), 50);
});
$("#me").addEventListener("click", openWho);

// ---- live updates ---------------------------------------------------------------------
let ws = null, wsOk = false, wsTries = 0, wsTimer;
function connectWs() {
  if (!("WebSocket" in window) || document.hidden || (ws && ws.readyState <= 1)) return;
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
setInterval(() => { if (!wsOk && !document.hidden) loadHistory(); }, 3000);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) { if (ws) ws.close(); return; }
  loadHistory();
  connectWs();
});

// The keyboard on phones: keep the composer just above it.
function fitViewport() {
  const vv = window.visualViewport;
  if (!vv) return;
  document.documentElement.style.setProperty("--app-h", `${vv.height}px`);
  if (vv.offsetTop) window.scrollTo(0, 0);
  if (!tray.hidden) placeTray();
}
if (window.visualViewport) {
  visualViewport.addEventListener("resize", fitViewport);
  visualViewport.addEventListener("scroll", fitViewport);
}

$("#retry").addEventListener("click", () => { loadHistory(); connectWs(); });

// ---- back to the remote ------------------------------------------------------------------
// Opened from the remote's chat button: show a way back (a home-screen app
// has no back button of its own). Remembered for this tab, across reloads.
try {
  const from = document.referrer && new URL(document.referrer);
  if (from && from.origin === location.origin && !from.pathname.startsWith("/addons/")) sessionStorage.setItem("chat.fromRemote", "1");
  $("#back").hidden = sessionStorage.getItem("chat.fromRemote") !== "1";
} catch { /* no referrer, or storage is off */ }

// ---- start ----------------------------------------------------------------------------
paintMe();
loadHistory();
checkKeeper();
connectWs();
if (!me) openWho();
