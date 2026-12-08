"""Phones as gamepads: the TV half of the web remote's Gamepad page.

Each phone opens a WebSocket to port 9095 and says who it is:
    {"t": "hello", "id": "<random id the phone keeps>"}
and gets its pad, 1-4 ({"t": "hi", "pad": 2}), or {"t": "full"}. Then it
sends its whole state whenever it changes, and once a second anyway:
    {"t": "s", "b": <bits, see uinput.BITS>, "x": -1000..1000, "y": -1000..1000}

Every pad is a Linux uinput device ("Phone Pad 1" ...), which Kodi uses like
a real controller, in games and in its menus. A phone that goes quiet lets go
of every button at once; its pad waits LINGER seconds for it to come back
(a locked screen, a Wi-Fi blip) before another phone can have it, and is
unplugged after that.

So Kodi doesn't ask to map a new controller, the pads' button maps for Kodi
Default and Super Nintendo are written for peripheral.joystick on start
(never over a map someone has changed in Kodi's controller settings).
"""
import os
import threading
import time

import xbmc
import xbmcvfs

from uinput import AXIS_COUNT, BUTTON_COUNT, BUTTON_INDEX, Pad
from wsserver import Server

PORT = 9095
SLOTS = 4
LINGER = 120
NAME = "Phone Pad %d"
MAPS = "special://profile/addon_data/peripheral.joystick/resources/buttonmaps/xml/linux/"
MARK = "<!-- written by service.livingroom.gamepad -->"


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("[service.livingroom.gamepad] " + msg, level)


# ---- button maps -------------------------------------------------------------
# Matched by labels, not positions: the page's A (right) is Kodi's "a", so A
# selects and B goes back in Kodi's menus, as printed on the phone.
FEATURES = {
    "game.controller.default": [
        ("a", "a"), ("b", "b"), ("x", "x"), ("y", "y"),
        ("leftbumper", "l"), ("rightbumper", "r"), ("back", "select"), ("start", "start"),
        ("up", "up"), ("down", "down"), ("left", "left"), ("right", "right"),
    ],
    "game.controller.snes": [
        ("a", "a"), ("b", "b"), ("x", "x"), ("y", "y"),
        ("leftbumper", "l"), ("rightbumper", "r"), ("select", "select"), ("start", "start"),
        ("up", "up"), ("down", "down"), ("left", "left"), ("right", "right"),
    ],
}
STICK = ('            <feature name="leftstick">\n'
         '                <up axis="-1" />\n                <down axis="+1" />\n'
         '                <right axis="+0" />\n                <left axis="-0" />\n'
         '            </feature>\n')


def buttonmap(name):
    out = ['<?xml version="1.0" ?>', MARK, "<buttonmap>",
           '    <device name="%s" provider="linux" buttoncount="%d" axiscount="%d">'
           % (name, BUTTON_COUNT, AXIS_COUNT),
           "        <configuration>", '            <appearance id="game.controller.snes" />',
           "        </configuration>"]
    for cid, feats in FEATURES.items():
        out.append('        <controller id="%s">' % cid)
        for feature, bit in sorted(feats):
            out.append('            <feature name="%s" button="%d" />' % (feature, BUTTON_INDEX[bit]))
        if cid == "game.controller.default":
            out.append(STICK.rstrip("\n"))
        out.append("        </controller>")
    out += ["    </device>", "</buttonmap>", ""]
    return "\n".join(out)


def write_buttonmaps():
    folder = xbmcvfs.translatePath(MAPS)
    os.makedirs(folder, exist_ok=True)
    for n in range(1, SLOTS + 1):
        name = NAME % n
        path = os.path.join(folder, "%s_%db_%da.xml" % (name.replace(" ", "_"), BUTTON_COUNT, AXIS_COUNT))
        want = buttonmap(name)
        try:
            with open(path, encoding="utf-8") as f:
                have = f.read()
        except OSError:
            have = None
        if have == want or (have is not None and MARK not in have):
            continue   # up to date, or remapped by hand in Kodi: leave it
        with open(path, "w", encoding="utf-8") as f:
            f.write(want)
        log("wrote " + path)


# ---- the pads ------------------------------------------------------------------
class Slot:
    def __init__(self, cid, conn, pad):
        self.cid, self.conn, self.pad = cid, conn, pad
        self.left = None   # when its phone went away


class Hub:
    def __init__(self):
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
                    s.pad.set(int(msg.get("b", 0)), int(msg.get("x", 0)), int(msg.get("y", 0)))
                except (TypeError, ValueError, OSError):
                    pass
        elif t == "hello":
            cid = str(msg.get("id", ""))[:64]
            if cid:
                self._hello(conn, cid)

    def closed(self, conn):
        with self.lock:
            for s in self.slots:
                if s and s.conn is conn:
                    s.conn, s.left = None, time.monotonic()
                    s.pad.release()
                    log("%s went away" % s.pad.name)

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
                    log("can't make a pad: %s" % e, xbmc.LOGERROR)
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
                log("%s: %s" % (NAME % (n + 1), conn.addr))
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
                    log("unplugged %s" % s.pad.name)

    def close(self):
        with self.lock:
            for i, s in enumerate(self.slots):
                if s:
                    s.pad.close()
                    self.slots[i] = None


def main():
    try:
        write_buttonmaps()
    except OSError as e:
        log("can't write the button maps: %s" % e, xbmc.LOGWARNING)
    hub = Hub()
    try:
        server = Server(PORT, hub, log)
    except OSError as e:
        log("can't listen on port %d: %s" % (PORT, e), xbmc.LOGERROR)
        return
    server.start()
    log("listening on port %d" % PORT)
    monitor = xbmc.Monitor()
    while not monitor.waitForAbort(10):
        hub.tidy()
    server.stop()
    hub.close()


if __name__ == "__main__":
    main()
