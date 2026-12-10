"""The phone pads: who has which pad, and Home. No Kodi imports, so it runs
inside Kodi or on its own (padd.py, the livingroom-pad service).

Each phone opens a WebSocket to port 9095 and says who it is:
    {"t": "hello", "id": "<random id the phone keeps>"}
and gets its pad, 1-4 ({"t": "hi", "pad": 2}), or {"t": "full"}. Then it
sends its whole state whenever it changes, and once a second anyway:
    {"t": "s", "b": <bits, see uinput.BITS>, "x": .., "y": .., "rx": .., "ry": ..}
x y the left stick and rx ry the right one, each -1000..1000 (y down).
Home is {"t": "home"}, answered {"t": "home", "ok": true|false}.

Every pad is a Linux uinput device ("Phone Pad 1" ...), which Kodi (and a
browser game, while Kodi steps aside) uses like a real controller. A phone
that goes quiet lets go of every button at once; its pad waits LINGER
seconds for it to come back (a locked screen, a Wi-Fi blip) before another
phone can have it, and is unplugged after that.
"""
import json
import os
import signal
import threading
import time
from urllib.request import Request, urlopen

from uinput import Pad

PORT = 9095
SLOTS = 4
LINGER = 120
NAME = "Phone Pad %d"
KODI = "http://127.0.0.1:8080/jsonrpc"
PLAYING = "/run/livingroom-play.pid"      # a browser game is on (the itch.io add-on's webplay.py)
OSD, GAME = "Window.IsActive(gameosd)", "Window.IsActive(fullscreengame)"


def kodi(method, **params):
    req = Request(KODI, data=json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode(),
                  headers={"Content-Type": "application/json"})
    with urlopen(req, timeout=3) as r:
        out = json.loads(r.read().decode("utf-8"))
    if "error" in out:
        raise ValueError(out["error"].get("message"))
    return out.get("result")


def home(log):
    """Home on a phone: ends a browser game; in a Kodi game, its menu (save,
    load, quit), and Home again closes it; anywhere else, Kodi's Home."""
    try:
        with open(PLAYING) as f:
            os.kill(int(f.read().strip()), signal.SIGUSR1)
        log("Home: ending the browser game")
        return True
    except (OSError, ValueError):
        pass
    try:
        w = kodi("XBMC.GetInfoBooleans", booleans=[OSD, GAME])
        if w[OSD]:
            kodi("Input.Back")
        elif w[GAME]:
            kodi("Input.ShowOSD")
        else:
            kodi("Input.Home")
        return True
    except (OSError, ValueError, KeyError) as e:
        log("Home: Kodi didn't answer (%s)" % e)
        return False


class Slot:
    def __init__(self, cid, conn, pad):
        self.cid, self.conn, self.pad = cid, conn, pad
        self.left = None   # when its phone went away


class Hub:
    def __init__(self, log):
        self.log = log
        self.slots = [None] * SLOTS
        self.lock = threading.Lock()

    def opened(self, conn):
        pass

    def message(self, conn, msg):
        t = msg.get("t")
        if t == "s":
            s = self._slot_of(conn)
            if s:
                try:
                    s.pad.set(*(int(msg.get(k, 0)) for k in ("b", "x", "y", "rx", "ry")))
                except (TypeError, ValueError, OSError):
                    pass
        elif t == "hello":
            cid = str(msg.get("id", ""))[:64]
            if cid:
                self._hello(conn, cid)
        elif t == "home":
            # off the connection's own thread: Kodi can take a moment to answer
            threading.Thread(target=lambda: conn.send({"t": "home", "ok": home(self.log)}),
                             name="gamepad-home", daemon=True).start()

    def closed(self, conn):
        with self.lock:
            for s in self.slots:
                if s and s.conn is conn:
                    s.conn, s.left = None, time.monotonic()
                    s.pad.release()
                    self.log("%s went away" % s.pad.name)

    def _slot_of(self, conn):
        for s in self.slots:
            if s and s.conn is conn:
                return s
        return None

    def _hello(self, conn, cid):
        old = None
        with self.lock:
            n = next((i for i, s in enumerate(self.slots) if s and s.cid == cid), None)
            if n is not None:                      # this phone again: its own pad
                s = self.slots[n]
                if s.conn is not conn:
                    old, s.conn = s.conn, conn
                s.left = None
            elif None in self.slots:               # a free pad
                n = self.slots.index(None)
                try:
                    self.slots[n] = Slot(cid, conn, Pad(NAME % (n + 1)))
                except OSError as e:
                    self.log("can't make a pad: %s" % e)
                    conn.send({"t": "error"})
                    return
            else:                                  # all taken: the one whose phone left first
                gone = [(s.left, i) for i, s in enumerate(self.slots) if s.conn is None]
                if gone:
                    n = min(gone)[1]
                    s = self.slots[n]
                    s.pad.release()
                    s.cid, s.conn, s.left = cid, conn, None
            if n is not None:
                self.log("%s: %s" % (NAME % (n + 1), conn.addr))
        if old:
            old.close()
        conn.send({"t": "hi", "pad": n + 1} if n is not None else {"t": "full"})

    def tidy(self):
        """Unplug the pads whose phone hasn't come back."""
        now = time.monotonic()
        with self.lock:
            for i, s in enumerate(self.slots):
                if s and s.conn is None and now - s.left > LINGER:
                    s.pad.close()
                    self.slots[i] = None
                    self.log("unplugged %s" % s.pad.name)

    def close(self):
        with self.lock:
            for i, s in enumerate(self.slots):
                if s:
                    s.pad.close()
                    self.slots[i] = None
