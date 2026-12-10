#!/usr/bin/env python3
"""The web remote's stand-in while a browser game is on. No Kodi imports.

Kodi is stopped during a browser game (webplay.py), and with it its web
server on port 8080: the web remote, the chat and the Gamepad link. So the
launcher answers on that port meanwhile, with one page: what's on the TV, a
big "End the game" button and a link to the Gamepad (port 9095, the
livingroom-pad service, which keeps running). When the game ends, this lets
go of the port before Kodi starts, and the page waits for Kodi's web server
and opens the real remote.

    GET  /, any page            the page (also the remote's home-screen app)
    GET  /state                 {"game": title, "ending": bool}
    POST /end                   ends the game; JSON only, so another site's
                                page can't send it (it would need a CORS
                                preflight, which isn't answered)
    GET  /addons/webinterface.livingroom.pad/...   -> the Gamepad on port 9095
    *    /jsonrpc               503 with a JSON-RPC error saying why, for apps
                                (Kore, Yatse) and remote pages left open
    GET  /cover, /fonts/rubik.woff2   the game's cover, the remote's font

Every answer carries X-Livingroom-Standin: 1, so the page can tell it from
Kodi's own server when that comes back.

To try it on a computer:  python3 standin.py --port 8099 --title "Moss Moss"
"""
import argparse
import html
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = 8080
PAD_PORT = 9095
PAD_PATH = "/addons/webinterface.livingroom.pad"
FONT = "/storage/.kodi/addons/webinterface.livingroom/fonts/rubik.woff2"
HEADER = "X-Livingroom-Standin"
TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".gif": "image/gif",
         ".webp": "image/webp", ".tbn": "image/jpeg"}

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#0b1530">
<title>Living Room TV · %(title)s</title>
<style>
@font-face { font-family: "Rubik"; font-weight: 300 900; font-display: swap;
  src: url("/fonts/rubik.woff2") format("woff2"); }
:root { color-scheme: dark; --night: #0b1530; --night-deep: #060c1d; --velvet: #14224a;
  --line: rgb(84 112 176 / .26); --text: #f3f5f9; --mist: #a3b2cf;
  --rust: #e0642e; --rust-deep: #b0441b; --rust-hi: #f3874f; }
* { box-sizing: border-box; }
html { background: var(--night-deep); }
body { margin: 0; min-height: 100vh; color: var(--text);
  font: 16px/1.45 Rubik, system-ui, sans-serif;
  background: radial-gradient(130%% 70%% at 50%% 0%%, #1d2f5e 0%%, var(--night) 55%%, var(--night-deep) 100%%) fixed; }
main { max-width: 440px; margin: 0 auto; min-height: 100vh; display: flex; flex-direction: column; gap: 18px;
  padding: calc(22px + env(safe-area-inset-top)) 20px calc(26px + env(safe-area-inset-bottom)); }
.top { font-size: 13px; font-weight: 600; letter-spacing: .08em; text-transform: uppercase; color: var(--mist); }
.card { display: flex; gap: 16px; align-items: center; padding: 18px; border-radius: 22px;
  background: var(--velvet); border: 1px solid var(--line); }
.card img { width: 92px; height: 92px; flex: none; object-fit: cover; border-radius: 14px; background: var(--night-deep); }
.what { font-size: 14px; color: var(--mist); }
h1 { margin: 2px 0 0; font-size: 25px; line-height: 1.15; font-weight: 700; overflow-wrap: anywhere; }
.note { margin: 0; color: var(--mist); }
.end { width: 100%%; padding: 22px; border: 0; border-radius: 20px; cursor: pointer;
  font: 650 21px Rubik, system-ui, sans-serif; color: #fff; background: var(--rust);
  box-shadow: 0 10px 28px rgb(224 100 46 / .32); transition: background .15s, transform .1s; }
.end:active { transform: scale(.98); }
.end.armed { background: var(--rust-hi); }
.pad { display: block; padding: 17px; border-radius: 18px; text-align: center; text-decoration: none;
  color: var(--text); font-weight: 600; background: rgb(20 34 74 / .6); border: 1px solid var(--line); }
.ways { margin: 0; font-size: 14px; color: var(--mist); }
.status { display: none; align-items: center; gap: 12px; padding: 18px; border-radius: 18px;
  background: var(--velvet); border: 1px solid var(--line); }
.spin { width: 22px; height: 22px; flex: none; border-radius: 50%%; border: 3px solid var(--line);
  border-top-color: var(--rust-hi); animation: spin 1s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
body.ending .end, body.ending .pad, body.ending .ways { display: none; }
body.ending .status { display: flex; }
</style>
</head>
<body>
<main>
  <div class="top">Living Room TV</div>
  <div class="card">
    %(cover)s
    <div>
      <div class="what">A browser game is on the TV</div>
      <h1>%(title)s</h1>
    </div>
  </div>
  <p class="note">The remote, the chat and the TV's volume buttons come back when the game ends.</p>
  <button class="end" id="end" type="button">End the game</button>
  <a class="pad" id="pad" href="#">Gamepad</a>
  <p class="ways">Or: <b>Back</b> on the TV remote, <b>Home</b> on a phone pad,
    or hold <b>Select + Start</b> on a controller.</p>
  <div class="status"><div class="spin"></div><div id="status">Ending the game. Kodi is coming back&hellip;</div></div>
</main>
<script>
"use strict";
const end = document.getElementById("end");
document.getElementById("pad").href = "http://" + location.hostname + ":%(pad_port)d/";
let armed = 0;

function ending() { document.body.classList.add("ending"); }

end.addEventListener("click", async () => {
  if (!armed) {                       // a second tap ends it: a stray tap doesn't stop someone's game
    end.textContent = "Tap again to end it";
    end.classList.add("armed");
    armed = setTimeout(() => { armed = 0; end.textContent = "End the game"; end.classList.remove("armed"); }, 3000);
    return;
  }
  clearTimeout(armed);
  try {
    await fetch("/end", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  } catch (e) { /* the game may already be ending */ }
  ending();
});

async function poll() {
  let wait = document.body.classList.contains("ending") ? 1500 : 4000;
  try {
    const r = await fetch("/state", { cache: "no-store" });
    if (!r.headers.get("%(header)s")) {          // Kodi's own web server: the remote is back
      location.replace("/");
      return;
    }
    if ((await r.json()).ending) { ending(); wait = 1500; }
  } catch (e) {                                 // nothing on the port: between the game and Kodi
    ending();
    wait = 1500;
  }
  setTimeout(poll, wait);
}
setTimeout(poll, 1500);
</script>
</body>
</html>
"""


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class StandIn:
    def __init__(self, title, finish, ended, cover=None, port=PORT, log=print):
        self.title, self.finish, self.ended = title, finish, ended
        self.cover = cover if cover and os.path.isfile(cover) else None
        self.port, self.log = port, log
        self.server = None

    def page(self):
        cover = '<img src="/cover" alt="">' if self.cover else ""
        return (PAGE % {"title": html.escape(self.title), "cover": cover, "pad_port": PAD_PORT,
                        "header": HEADER}).encode("utf-8")

    def start(self, wait=15):
        """Listen on the port; Kodi may take a moment to let go of it."""
        deadline = time.monotonic() + wait
        while True:
            try:
                self.server = _Server(("", self.port), _handler(self))
                break
            except OSError as e:
                if time.monotonic() > deadline:
                    self.log("stand-in page: port %d: %s" % (self.port, e))
                    return False
                time.sleep(0.5)
        threading.Thread(target=self.server.serve_forever, name="standin", daemon=True).start()
        self.log("stand-in page on port %d" % self.port)
        return True

    def close(self):
        """Let go of the port (before Kodi starts)."""
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None


def _handler(standin):
    class Handler(BaseHTTPRequestHandler):
        server_version = "LivingRoomStandIn"

        def log_message(self, *args):
            pass

        def send(self, code, body=b"", ctype="text/html; charset=utf-8", extra=()):
            self.send_response(code)
            self.send_header(HEADER, "1")
            self.send_header("Cache-Control", "no-store")
            for k, v in extra:
                self.send_header(k, v)
            if body or code != 302:
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def send_json(self, code, obj):
            self.send(code, json.dumps(obj).encode("utf-8"), "application/json")

        def jsonrpc(self):
            self.send_json(503, {"jsonrpc": "2.0", "id": None, "error": {
                "code": -32001, "message": "A browser game is on the TV (%s). Kodi is back when it ends."
                % standin.title}})

        def path_only(self):
            return self.path.split("?", 1)[0].split("#", 1)[0]

        def do_GET(self):
            path = self.path_only()
            if path == "/state":
                self.send_json(200, {"game": standin.title, "ending": standin.ended.is_set()})
            elif path.startswith("/jsonrpc"):
                self.jsonrpc()
            elif path == PAD_PATH or path.startswith(PAD_PATH + "/"):
                host = (self.headers.get("Host") or "").rsplit(":", 1)[0] or self.server.server_address[0]
                self.send(302, extra=[("Location", "http://%s:%d/" % (host, PAD_PORT))])
            elif path == "/cover" and standin.cover:
                self.file(standin.cover, TYPES.get(os.path.splitext(standin.cover)[1].lower(), "image/jpeg"))
            elif path == "/fonts/rubik.woff2" and os.path.isfile(FONT):
                self.file(FONT, "font/woff2")
            elif os.path.splitext(path)[1].lower() not in ("", ".html", ".htm"):
                self.send(404, b"not here while a browser game is on\n", "text/plain")
            else:
                self.send(200, standin.page())

        do_HEAD = do_GET

        def do_POST(self):
            path = self.path_only()
            length = int(self.headers.get("Content-Length") or 0)
            if 0 < length <= 65536:
                self.rfile.read(length)
            if path.startswith("/jsonrpc"):
                self.jsonrpc()
            elif path == "/end":
                if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                    self.send(415, b"JSON only\n", "text/plain")
                    return
                standin.finish("End the game on the web remote")
                self.send_json(200, {"ok": True})
            else:
                self.send(405, b"", "text/plain")

        def file(self, path, ctype):
            try:
                with open(path, "rb") as f:
                    body = f.read()
            except OSError:
                self.send(404, b"", "text/plain")
                return
            self.send(200, body, ctype)

    return Handler


def main():
    ap = argparse.ArgumentParser(description="The web remote's stand-in page, on its own (to try it)")
    ap.add_argument("--port", type=int, default=8099)
    ap.add_argument("--title", default="PICOHOT")
    ap.add_argument("--cover")
    args = ap.parse_args()
    ended = threading.Event()

    def finish(reason):
        print("ending:", reason, flush=True)
        ended.set()

    s = StandIn(args.title, finish, ended, cover=args.cover, port=args.port)
    if not s.start(wait=1):
        return 1
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        s.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
