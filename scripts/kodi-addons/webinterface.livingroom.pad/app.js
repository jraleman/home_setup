"use strict";
/* Gamepad: this phone as a controller for the TV's games.

   The TV's Phone Gamepad service (service.livingroom.gamepad) listens on a
   WebSocket of its own, port 9095: this page says who it is ("hello", with an
   id this phone keeps), gets its pad (1-4), then sends its whole state each
   time it changes, and once a second anyway:
       {"t":"s","b":<bits>,"x":..,"y":..,"rx":..,"ry":..}
   bits: A B X Y L R Select Start Up Down Left Right (BIT below); x y the
   left stick and rx ry the right one, each -1000..1000 (y down). Home is
   {"t":"home"}: the service ends a browser game, or opens the game's menu
   or Kodi's Home.

   The service runs outside Kodi and serves this page on its own port too
   (http://<TV>:9095/), so phones can join while Kodi steps aside for a
   browser game and its web server (8080) is off.

   Touch: every finger belongs to what it first touched. A finger on the
   D-pad, on A B X Y or on a stick can slide: the D-pad follows it (diagonals
   too), a thumb between two face buttons presses both, and a stick follows
   its thumb anywhere. A phone held upright shows the pad turned a quarter
   turn (app.css), so directions are turned back. */

const PORT = 9095;
const BIT = { a: 0, b: 1, x: 2, y: 3, l: 4, r: 5, select: 6, start: 7, up: 8, down: 9, left: 10, right: 11 };
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

function stored(key, fallback) { try { return localStorage.getItem(key) || fallback; } catch { return fallback; } }
function store(key, value) { try { localStorage.setItem(key, value); } catch { /* private mode */ } }

// who this phone is, so it gets its own pad back after a reconnect
// (crypto.randomUUID needs https; the TV is plain http)
let phoneId = stored("pad.id", "");
if (!phoneId) {
  phoneId = [...crypto.getRandomValues(new Uint8Array(12))].map((n) => n.toString(16).padStart(2, "0")).join("");
  store("pad.id", phoneId);
}

const stage = $("#stage");
const turned = matchMedia("(orientation: portrait)");   // same test as app.css

// ---- what's pressed --------------------------------------------------------------
const fingers = new Map();   // pointerId → { zone, x, y }
let keyBits = 0;             // a keyboard, for computers
let bits = 0;
const sent = { l: [0, 0], r: [0, 0] };   // the sticks as last sent, -1000..1000

function centre(el) {
  const r = el.getBoundingClientRect();
  return { x: r.left + r.width / 2, y: r.top + r.height / 2, r: r.width / 2 };
}
// a direction on the screen, in the pad's own directions
function padVector(dx, dy) { return turned.matches ? [dy, -dx] : [dx, dy]; }

function dpadBits(f) {
  const c = centre(f.zone);
  const [dx, dy] = padVector(f.x - c.x, f.y - c.y);
  if (Math.hypot(dx, dy) < c.r * .16) return 0;
  // each direction is a 135° wedge, so the diagonals press two
  const t = Math.tan(Math.PI / 8), ax = Math.abs(dx), ay = Math.abs(dy);
  let m = 0;
  if (-dy > t * ax) m |= 1 << BIT.up;
  if (dy > t * ax) m |= 1 << BIT.down;
  if (dx > t * ay) m |= 1 << BIT.right;
  if (-dx > t * ay) m |= 1 << BIT.left;
  return m;
}

const faceButtons = $$(".fb");
function faceBits(f) {
  const near = faceButtons.map((el) => {
    const c = centre(el);
    return { bit: +el.dataset.face, d: Math.hypot(f.x - c.x, f.y - c.y), r: c.r };
  }).sort((p, q) => p.d - q.d);
  const [first, second] = near;
  if (first.d > first.r * 1.7) return 0;
  let m = 1 << first.bit;
  if (second.d < first.d * 1.25 && second.d < second.r * 1.45) m |= 1 << second.bit;   // in between: both
  return m;
}

function stickAt(f) {
  const c = centre(f.zone);
  const [dx, dy] = padVector(f.x - c.x, f.y - c.y);
  const travel = c.r * .6;
  let x = dx / travel, y = dy / travel;
  const n = Math.hypot(x, y);
  if (n > 1) { x /= n; y /= n; }
  return [x, y];
}

function update() {
  let b = keyBits;
  const at = { l: null, r: null };   // where each stick is held, or null
  for (const f of fingers.values()) {
    const z = f.zone;
    if (z.dataset.bit) b |= 1 << +z.dataset.bit;
    else if (z.dataset.zone === "dpad") b |= dpadBits(f);
    else if (z.dataset.zone === "face") b |= faceBits(f);
    else if (z.dataset.zone === "stick") at[z.dataset.side] = stickAt(f);
  }
  show(b, at);
  if (b & ~bits && navigator.vibrate) navigator.vibrate(12);
  let stickChanged = false;
  for (const side of ["l", "r"]) {
    const [x, y] = at[side] || [0, 0];
    const n = [Math.round(x * 1000), Math.round(y * 1000)];
    if (n[0] !== sent[side][0] || n[1] !== sent[side][1]) { sent[side] = n; stickChanged = true; }
  }
  const buttonsChanged = b !== bits;
  bits = b;
  if (buttonsChanged) send();
  else if (stickChanged) sendSoon();
}

const bitEls = $$("[data-bit]"), arms = $$(".arm"), sticks = $$(".stick");
function show(b, at) {
  for (const el of bitEls) el.classList.toggle("is-down", !!(b & (1 << +el.dataset.bit)));
  for (const el of arms) el.classList.toggle("is-down", !!(b & (1 << BIT[el.dataset.dir])));
  for (const el of faceButtons) el.classList.toggle("is-down", !!(b & (1 << +el.dataset.face)));
  for (const el of sticks) {
    const [x, y] = at[el.dataset.side] || [0, 0];
    const knob = el.firstElementChild;
    knob.style.setProperty("--kx", x.toFixed(3));
    knob.style.setProperty("--ky", y.toFixed(3));
    el.classList.toggle("is-held", !!at[el.dataset.side]);
  }
}

stage.addEventListener("pointerdown", (e) => {
  const zone = e.target.closest("[data-bit], [data-zone]");
  if (!zone) return;
  e.preventDefault();
  fingers.set(e.pointerId, { zone, x: e.clientX, y: e.clientY });
  update();
});
addEventListener("pointermove", (e) => {
  const f = fingers.get(e.pointerId);
  if (!f) return;
  f.x = e.clientX; f.y = e.clientY;
  update();
}, { passive: true });
for (const type of ["pointerup", "pointercancel"]) {
  addEventListener(type, (e) => { if (fingers.delete(e.pointerId)) update(); });
}
// no double-tap zoom, magnifier or text selection under a thumb (iPhone)
stage.addEventListener("touchstart", (e) => {
  if (e.target.closest("[data-bit], [data-zone]")) e.preventDefault();
}, { passive: false });
stage.addEventListener("contextmenu", (e) => e.preventDefault());
addEventListener("gesturestart", (e) => e.preventDefault());

function letGo() {
  fingers.clear();
  keyBits = 0;
  update();
}
addEventListener("blur", letGo);

// a keyboard works too: arrows, X = A, Z = B, S = X, A = Y, Q = L, W = R, Enter = Start, Shift = Select
const KEYS = {
  ArrowUp: "up", ArrowDown: "down", ArrowLeft: "left", ArrowRight: "right",
  KeyX: "a", KeyZ: "b", KeyS: "x", KeyA: "y", KeyQ: "l", KeyW: "r",
  Enter: "start", ShiftLeft: "select", ShiftRight: "select",
};
addEventListener("keydown", (e) => {
  const k = KEYS[e.code];
  if (!k || e.metaKey || e.ctrlKey || e.altKey) return;
  e.preventDefault();
  if (e.repeat) return;
  keyBits |= 1 << BIT[k];
  update();
});
addEventListener("keyup", (e) => {
  const k = KEYS[e.code];
  if (!k) return;
  keyBits &= ~(1 << BIT[k]);
  update();
});

// ---- the TV ------------------------------------------------------------------------
let ws = null, pad = 0, tries = 0, retryTimer = 0, fullTimer = 0;

function connect() {
  if (document.hidden || (ws && ws.readyState <= 1)) return;
  clearTimeout(retryTimer);
  let sock;
  try { sock = new WebSocket(`ws://${location.hostname}:${PORT}/`); } catch { retry(); return; }
  ws = sock;
  sock.onopen = () => { tries = 0; hello(); };
  sock.onmessage = (e) => {
    let m;
    try { m = JSON.parse(e.data); } catch { return; }
    clearTimeout(fullTimer);
    if (m.t === "hi") { pad = m.pad; setStatus("ready"); send(); }
    else if (m.t === "home") { if (!m.ok) toast("Couldn't reach the TV"); }
    else if (m.t === "full") { pad = 0; setStatus("full"); fullTimer = setTimeout(hello, 5000); }
    else if (m.t === "error") { pad = 0; setStatus("error"); }
  };
  sock.onclose = () => {
    if (ws !== sock) return;
    ws = null; pad = 0;
    clearTimeout(fullTimer);
    retry();
  };
}
function retry() {
  if (document.hidden) return;
  tries++;
  setStatus(tries > 2 ? "offline" : "connecting");
  retryTimer = setTimeout(connect, Math.min(5000, 500 * tries));
}
function hello() {
  if (ws && ws.readyState === 1) ws.send(JSON.stringify({ t: "hello", id: phoneId }));
}
function send() {
  if (!ws || ws.readyState !== 1 || !pad) return;
  const [x, y] = sent.l, [rx, ry] = sent.r;
  ws.send(`{"t":"s","b":${bits},"x":${x},"y":${y},"rx":${rx},"ry":${ry}}`);
}
let queued = false;
function sendSoon() {   // the sticks: at most once a frame
  if (queued) return;
  queued = true;
  requestAnimationFrame(() => { queued = false; send(); });
}
// once a second anyway: the TV lets go of a pad that goes quiet
setInterval(() => {
  if (!ws || ws.readyState !== 1) return;
  if (pad) send(); else ws.send('{"t":"p"}');
}, 1000);

document.addEventListener("visibilitychange", () => {
  if (document.hidden) { letGo(); return; }
  tries = 0;
  connect();
});
addEventListener("pagehide", () => { letGo(); if (ws) ws.close(); });

const status = $("#status"), statusText = $("#status-text"), leds = $$(".leds i");
const STATUS = {
  connecting: "Connecting…",
  full: "All 4 pads are in use",
  offline: "Can't reach the TV",
  error: "The TV couldn't add a pad",
};
function setStatus(state) {
  status.dataset.state = state;
  statusText.textContent = state === "ready" ? `Pad ${pad}` : STATUS[state];
  leds.forEach((led, i) => led.classList.toggle("on", state === "ready" && i === pad - 1));
}

// ---- the game menu: Home ------------------------------------------------------------
// Over the pad's own connection: during a browser game Kodi isn't there to
// ask. Through Kodi's JSON-RPC only if that connection is down.
async function rpc(method, params = {}) {
  const res = await fetch("/jsonrpc", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }),
  });
  const json = await res.json();
  if (json.error) throw new Error(json.error.message);
  return json.result;
}
// in a game: its menu (save, load, settings, quit), and Home again closes it;
// anywhere else: Kodi's Home screen
const OSD = "Window.IsActive(gameosd)", GAME = "Window.IsActive(fullscreengame)";
$("#home").addEventListener("click", async () => {
  if (navigator.vibrate) navigator.vibrate(12);
  if (ws && ws.readyState === 1) { ws.send('{"t":"home"}'); return; }
  try {
    const w = await rpc("XBMC.GetInfoBooleans", { booleans: [OSD, GAME] });
    if (w[OSD]) await rpc("Input.Back");
    else if (w[GAME]) await rpc("Input.ShowOSD");
    else await rpc("Input.Home");
  } catch {
    toast("Couldn't reach the TV");
  }
});

// ---- full screen (Android): no browser bars, and held sideways --------------------
const full = $("#full");
if (document.fullscreenEnabled) {
  full.hidden = false;
  full.addEventListener("click", async () => {
    try {
      if (document.fullscreenElement) { await document.exitFullscreen(); return; }
      await document.documentElement.requestFullscreen({ navigationUI: "hide" });
      if (screen.orientation && screen.orientation.lock) await screen.orientation.lock("landscape").catch(() => {});
    } catch { /* not allowed here */ }
  });
  document.addEventListener("fullscreenchange", () => {
    const on = !!document.fullscreenElement;
    full.setAttribute("aria-label", on ? "Leave full screen" : "Full screen");
    full.title = full.getAttribute("aria-label");
    full.querySelector("use").setAttribute("href", on ? "#i-exit-full" : "#i-full");
  });
}

let toastTimer = 0;
function toast(text) {
  const t = $("#toast");
  t.textContent = text;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, 3000);
}

// served by the pad service itself (port 9095): the remote is on Kodi's port
if (location.port === String(PORT)) {
  const back = $(".bar a.icon-btn");
  if (back) back.href = `http://${location.hostname}:8080/`;
}

// the pad may turn: fingers keep their zones, but directions change
turned.addEventListener("change", update);

setStatus("connecting");
connect();
