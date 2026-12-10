"""The web player's page server, inside the container, on 127.0.0.1:8763.

    /play     the game, framed: at the size it's made for (GAME_SIZE), scaled
              to fill the TV, centred on black, with no mouse pointer. The
              frame is the game's itch.io player (GAME_URL), or a game we own,
              downloaded (GAME_LOCAL, a path under /games).
    /games/…  downloaded games, with what their engines expect: the right
              types (.wasm, .data, .pck), Unity's .br/.gz files as compressed
              content, and cross-origin isolation for Godot 4's threads.
    /tester   a gamepad tester: what the browser sees of each pad.
"""
import html
import os
import posixpath
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import quote, unquote, urlsplit

PORT = 8763
GAMES = os.environ.get("GAMES_DIR", "/games")    # where webplay.py mounts them
TYPES = {
    ".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8",
    ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css",
    ".json": "application/json", ".wasm": "application/wasm", ".txt": "text/plain",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
    ".webp": "image/webp", ".svg": "image/svg+xml", ".ico": "image/x-icon",
    ".ogg": "audio/ogg", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4",
    ".mp4": "video/mp4", ".webm": "video/webm",
    ".woff": "font/woff", ".woff2": "font/woff2", ".ttf": "font/ttf", ".otf": "font/otf",
    ".data": "application/octet-stream", ".pck": "application/octet-stream",
    ".mem": "application/octet-stream", ".unityweb": "application/octet-stream",
    ".symbols": "application/octet-stream", ".bin": "application/octet-stream",
}
ENCODINGS = {".br": "br", ".gz": "gzip"}
# a page with these is "cross-origin isolated": SharedArrayBuffer works (Godot 4)
ISOLATED = {"Cross-Origin-Opener-Policy": "same-origin",
            "Cross-Origin-Embedder-Policy": "credentialless",
            "Cross-Origin-Resource-Policy": "cross-origin"}

FRAME = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>%(title)s</title>
<style>
  html, body { margin: 0; height: 100%%; background: #000; overflow: hidden; cursor: none; }
  iframe { position: absolute; left: 50%%; top: 50%%; border: 0; transform-origin: 0 0; background: #000; }
  #hint { position: fixed; left: 0; right: 0; bottom: 28px; text-align: center; color: #dde3f2;
          font: 600 24px/1.4 sans-serif; text-shadow: 0 2px 6px #000; transition: opacity 1.2s; }
</style></head>
<body>
<iframe id="game" src="%(src)s" allow="autoplay; fullscreen; gamepad; cross-origin-isolated"
        allowfullscreen scrolling="no"></iframe>
<div id="hint">To go back to the TV: Home on a phone pad, hold Select + Start, or Back on the TV remote</div>
<script>
  const W = %(w)d, H = %(h)d, game = document.getElementById("game");
  function fit() {
    // a game without a size of its own gets the whole screen
    const w = W || innerWidth, h = H || innerHeight, s = Math.min(innerWidth / w, innerHeight / h);
    game.style.width = w + "px";
    game.style.height = h + "px";
    game.style.transform = "scale(" + s + ") translate(-50%%, -50%%)";
  }
  addEventListener("resize", fit);
  fit();
  game.addEventListener("load", () => game.focus());
  addEventListener("gamepadconnected", () => game.focus());
  setTimeout(() => { document.getElementById("hint").style.opacity = 0; }, 7000);
</script>
</body></html>
"""

TESTER = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Gamepad tester</title>
<style>
  body { margin: 40px; background: #0b1530; color: #f3f5fb; font: 22px/1.5 sans-serif; }
  .pad { margin: 0 0 28px; padding: 16px 22px; background: #1d2a57; border-radius: 14px; }
  .b { display: inline-block; min-width: 2.2em; margin: 3px; padding: 2px 6px; text-align: center;
       border-radius: 6px; background: #121a38; }
  .on { background: #e0642e; }
  small { color: #a7b3d1; }
</style></head>
<body><h1>Gamepads</h1><p><small>Press a button on each pad to wake it. "standard" means the
browser knows its layout (button 0 is the bottom face button).</small></p><div id="out"></div>
<script>
  function draw() {
    const out = [];
    for (const p of navigator.getGamepads()) {
      if (!p) continue;
      out.push('<div class="pad"><b>' + p.index + ": " + p.id.replace(/</g, "&lt;") + "</b> <small>mapping: " +
        (p.mapping || "none") + "</small><br>" +
        p.buttons.map((b, i) => '<span class="b' + (b.pressed ? " on" : "") + '">' + i + "</span>").join("") +
        "<br><small>axes: " + p.axes.map((a) => a.toFixed(2)).join("  ") + "</small></div>");
    }
    document.getElementById("out").innerHTML = out.join("") || "<p>No pads yet.</p>";
    requestAnimationFrame(draw);
  }
  draw();
</script></body></html>
"""


def frame():
    w, _, h = (os.environ.get("GAME_SIZE") or "").partition("x")
    local = os.environ.get("GAME_LOCAL")
    src = "/games/" + quote(local) if local else os.environ.get("GAME_URL") or "/tester"
    return FRAME % {"title": html.escape(os.environ.get("GAME_TITLE") or "Game"),
                    "src": html.escape(src, quote=True),
                    "w": int(w) if w.isdigit() else 0, "h": int(h) if h.isdigit() else 0}


class Handler(BaseHTTPRequestHandler):
    server_version = "webplayer"

    def log_message(self, fmt, *args):
        pass

    def send(self, code, body, ctype, extra=None):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        local = bool(os.environ.get("GAME_LOCAL"))
        if path in ("/", "/play"):
            # isolated only around our own files: itch.io's player isn't, and would be refused
            self.send(200, frame(), "text/html; charset=utf-8", ISOLATED if local else None)
        elif path == "/tester":
            self.send(200, TESTER, "text/html; charset=utf-8")
        elif path.startswith("/games/"):
            self.file(path[len("/games/"):])
        else:
            self.send(404, "not found", "text/plain")

    def file(self, rel):
        full = os.path.realpath(os.path.join(GAMES, posixpath.normpath(rel).lstrip("/")))
        if not full.startswith(GAMES + "/"):
            self.send(403, "no", "text/plain")
            return
        if os.path.isdir(full):
            full = os.path.join(full, "index.html")
        try:
            with open(full, "rb") as f:
                data = f.read()
        except OSError:
            self.send(404, "not found", "text/plain")
            return
        name, ext = os.path.splitext(full.lower())
        headers = dict(ISOLATED)
        if ext in ENCODINGS:                       # game.wasm.br: compressed wasm
            headers["Content-Encoding"] = ENCODINGS[ext]
            ext = os.path.splitext(name)[1]
        self.send(200, data, TYPES.get(ext, "application/octet-stream"), headers)


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
