"""A small WebSocket server (RFC 6455, text frames only), standard library only.

Kodi's own WebSocket (port 9090) hands messages to Python add-ons in batches
about every 100 ms, which is too slow for games, so the gamepad has its own:
each phone keeps one connection and the buttons reach the pad in a few ms.

Given a folder (files=), plain HTTP GETs on the same port are answered from
it: the pad page, so phones can open it while Kodi's web server is stopped.
"""
import base64
import hashlib
import json
import os
import posixpath
import socket
import struct
import threading
from urllib.parse import unquote, urlsplit

GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_HEADER = 8192
MAX_FRAME = 4096
MAX_CONNS = 16
IDLE = 5.0   # the page says something every second; quiet longer than this means it's gone


class Conn:
    def __init__(self, sock, addr):
        self.sock = sock
        self.addr = addr[0]
        self._wlock = threading.Lock()

    def send(self, obj):
        data = json.dumps(obj, separators=(",", ":")).encode()
        if len(data) < 126:
            head = struct.pack("!BB", 0x81, len(data))
        else:
            head = struct.pack("!BBH", 0x81, 126, len(data))
        self._frame(head + data)

    def _frame(self, raw):
        with self._wlock:
            try:
                self.sock.sendall(raw)
            except OSError:
                pass

    def close(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()


def _read_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise ConnectionError("closed")
        buf += chunk
    return buf


TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css",
         ".json": "application/json", ".png": "image/png", ".svg": "image/svg+xml",
         ".woff2": "font/woff2", ".ico": "image/x-icon", ".webmanifest": "application/manifest+json"}


def _head(sock):
    """The request line and headers."""
    data = b""
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(1024)
        if not chunk:
            raise ConnectionError("closed")
        data += chunk
        if len(data) > MAX_HEADER:
            raise ValueError("header too long")
    lines = data.split(b"\r\n\r\n", 1)[0].decode("latin-1").split("\r\n")
    headers = {}
    for line in lines[1:]:
        k, _, v = line.partition(":")
        headers[k.strip().lower()] = v.strip()
    return lines[0], headers


def _file(sock, files, request):
    """Answer a plain GET from the folder, then close."""
    method, _, rest = request.partition(" ")
    target = rest.rsplit(" ", 1)[0]
    path = unquote(urlsplit(target).path)
    if path.endswith("/"):
        path += "index.html"
    root = os.path.realpath(files)
    full = os.path.realpath(os.path.join(root, posixpath.normpath(path).lstrip("/")))
    body, status, ctype = b"not found", "404 Not Found", "text/plain"
    if method not in ("GET", "HEAD"):
        body, status = b"", "405 Method Not Allowed"
    elif full.startswith(root + os.sep) and os.path.isfile(full):
        with open(full, "rb") as f:
            body = f.read()
        status, ctype = "200 OK", TYPES.get(os.path.splitext(full)[1].lower(), "application/octet-stream")
    sock.sendall(("HTTP/1.1 %s\r\nContent-Type: %s\r\nContent-Length: %d\r\n"
                  "Cache-Control: no-cache\r\nConnection: close\r\n\r\n" % (status, ctype, len(body))).encode()
                 + (body if method == "GET" else b""))


def _handshake(sock, headers):
    key = headers.get("sec-websocket-key")
    if "websocket" not in headers.get("upgrade", "").lower() or not key:
        sock.sendall(b"HTTP/1.1 400 Bad Request\r\nContent-Length: 0\r\n\r\n")
        raise ValueError("not a websocket")
    # only pages served by the TV itself (any port), not other websites a phone has open
    origin = headers.get("origin", "")
    host = headers.get("host", "").rsplit(":", 1)[0].strip("[]")
    if origin and origin.split("//", 1)[-1].rsplit(":", 1)[0].strip("[]") != host:
        sock.sendall(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\n\r\n")
        raise ValueError("origin " + origin)
    accept = base64.b64encode(hashlib.sha1((key + GUID).encode()).digest()).decode()
    sock.sendall((
        "HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
        "Sec-WebSocket-Accept: " + accept + "\r\n\r\n").encode())


def _frames(sock):
    while True:
        b0, b1 = _read_exact(sock, 2)
        op, n = b0 & 0x0F, b1 & 0x7F
        if n == 126:
            n = struct.unpack("!H", _read_exact(sock, 2))[0]
        elif n == 127:
            n = struct.unpack("!Q", _read_exact(sock, 8))[0]
        if n > MAX_FRAME:
            raise ValueError("frame too big")
        mask = _read_exact(sock, 4) if b1 & 0x80 else b"\0\0\0\0"
        data = bytes(c ^ mask[i % 4] for i, c in enumerate(_read_exact(sock, n)))
        yield op, data


class Server(threading.Thread):
    """Calls handler.opened(conn), handler.message(conn, obj), handler.closed(conn)."""

    def __init__(self, port, handler, log, files=None):
        super().__init__(name="gamepad-ws", daemon=True)
        self.port = port
        self.handler = handler
        self.log = log
        self.files = files
        self._stop = threading.Event()
        self._conns = set()
        self._lock = threading.Lock()
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._sock.bind(("0.0.0.0", port))
        self._sock.listen(8)
        self._sock.settimeout(1.0)

    def run(self):
        while not self._stop.is_set():
            try:
                sock, addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            with self._lock:
                full = len(self._conns) >= MAX_CONNS
            if full:
                sock.close()
                continue
            threading.Thread(target=self._serve, args=(sock, addr), name="gamepad-conn", daemon=True).start()

    def _serve(self, sock, addr):
        conn = Conn(sock, addr)
        opened = False
        try:
            sock.settimeout(IDLE)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            request, headers = _head(sock)
            if self.files and "websocket" not in headers.get("upgrade", "").lower():
                _file(sock, self.files, request)
                return
            _handshake(sock, headers)
            with self._lock:
                self._conns.add(conn)
            opened = True
            self.handler.opened(conn)
            for op, data in _frames(sock):
                if op == 0x8:     # close
                    conn._frame(b"\x88\x00")
                    break
                if op == 0x9:     # ping
                    conn._frame(struct.pack("!BB", 0x8A, len(data)) + data)
                elif op == 0x1:   # text
                    try:
                        obj = json.loads(data)
                    except ValueError:
                        continue
                    if isinstance(obj, dict):
                        self.handler.message(conn, obj)
        except (OSError, ValueError, ConnectionError) as e:
            if not opened:
                self.log("refused %s: %s" % (addr[0], e))
        finally:
            if opened:
                with self._lock:
                    self._conns.discard(conn)
                self.handler.closed(conn)
            conn.close()

    def stop(self):
        self._stop.set()
        try:
            self._sock.close()
        except OSError:
            pass
        with self._lock:
            conns = list(self._conns)
        for c in conns:
            c.close()
