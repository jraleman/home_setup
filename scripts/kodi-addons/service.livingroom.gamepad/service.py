"""Phones as gamepads: the TV half of the web remote's Gamepad page.

The pads themselves (hub.py: a Linux uinput gamepad per phone, up to 4, on
WebSocket port 9095) run outside Kodi, in the livingroom-pad systemd service
(padd.py), so they keep working while Kodi steps aside for a browser game
(the itch.io add-on). This add-on, inside Kodi:

- writes the unit file and keeps the service running, restarting it when
  this add-on is updated (the unit names the version). Kodi stopping leaves
  it running: that's the point. Where there's no systemd, the pads run here
  in Kodi instead, as before version 1.2;
- writes the pads' button maps for Kodi Default (both sticks too) and Super
  Nintendo for peripheral.joystick on start (never over a map someone has
  changed in Kodi's controller settings), so Kodi doesn't ask to map a new
  controller. Kodi tells pads apart by their button and axis counts, so maps
  we wrote for other counts (version 1.0 had one stick) are removed.
"""
import glob
import os
import shutil
import subprocess

import xbmc
import xbmcaddon
import xbmcvfs

from hub import PORT, SLOTS, NAME, Hub
from uinput import AXIS_COUNT, BUTTON_COUNT, BUTTON_INDEX
from wsserver import Server

ADDON = xbmcaddon.Addon()
MAPS = "special://profile/addon_data/peripheral.joystick/resources/buttonmaps/xml/linux/"
MARK = "<!-- written by service.livingroom.gamepad -->"
UNIT = "livingroom-pad.service"
UNIT_DIR = "/storage/.config/system.d"
PAGE = "special://home/addons/webinterface.livingroom.pad"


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
# the sticks' axes (uinput.AXES): left 0 and 1, right 2 and 3; down and right are +
STICKS = [("leftstick", 0, 1), ("rightstick", 2, 3)]


def stick(feature, across, down):
    return ('            <feature name="%s">\n'
            '                <up axis="-%d" />\n                <down axis="+%d" />\n'
            '                <right axis="+%d" />\n                <left axis="-%d" />\n'
            '            </feature>' % (feature, down, down, across, across))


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
            out += [stick(*s) for s in STICKS]
        out.append("        </controller>")
    out += ["    </device>", "</buttonmap>", ""]
    return "\n".join(out)


def ours(path):
    try:
        with open(path, encoding="utf-8") as f:
            return MARK in f.read()
    except OSError:
        return False


def write_buttonmaps():
    folder = xbmcvfs.translatePath(MAPS)
    os.makedirs(folder, exist_ok=True)
    for n in range(1, SLOTS + 1):
        name = NAME % n
        stem = name.replace(" ", "_")
        path = os.path.join(folder, "%s_%db_%da.xml" % (stem, BUTTON_COUNT, AXIS_COUNT))
        for old in glob.glob(os.path.join(folder, glob.escape(stem) + "_*b_*a.xml")):
            if old != path and ours(old):
                os.remove(old)
                log("removed " + old)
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


# ---- the pads, outside Kodi ----------------------------------------------------------------------
def unit_text():
    here = xbmcvfs.translatePath(ADDON.getAddonInfo("path")).rstrip("/")
    page = xbmcvfs.translatePath(PAGE).rstrip("/")
    return ("# Written by service.livingroom.gamepad %s: the phone pads, kept outside Kodi.\n"
            "[Unit]\nDescription=Phone gamepads for the TV (port %d)\nAfter=network.target\n\n"
            "[Service]\nExecStart=/usr/bin/python3 -I %s/padd.py --port %d --page %s\n"
            "Restart=always\nRestartSec=2\n\n[Install]\nWantedBy=multi-user.target\n"
            % (ADDON.getAddonInfo("version"), PORT, here, PORT, page))


def systemctl(*args):
    try:
        return subprocess.run(["systemctl"] + list(args), capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError) as e:
        log("systemctl %s: %s" % (" ".join(args), e), xbmc.LOGWARNING)
        return None


def start_service():
    """Install or update the unit and make sure it runs. False if it can't."""
    if not shutil.which("systemctl") or not os.path.isdir(UNIT_DIR):
        return False
    path = os.path.join(UNIT_DIR, UNIT)
    want = unit_text()
    try:
        with open(path, encoding="utf-8") as f:
            have = f.read()
    except OSError:
        have = None
    if have != want:
        with open(path, "w", encoding="utf-8") as f:
            f.write(want)
        systemctl("daemon-reload")
        systemctl("enable", UNIT)
        systemctl("restart", UNIT)
        log("installed %s (%s)" % (UNIT, ADDON.getAddonInfo("version")))
    else:
        systemctl("start", UNIT)
    monitor = xbmc.Monitor()
    for _ in range(10):
        r = systemctl("is-active", UNIT)
        if r and r.stdout.strip() == "active":
            return True
        if monitor.waitForAbort(1):
            return False
    log("%s didn't start" % UNIT, xbmc.LOGWARNING)
    return False


def run_here(monitor):
    """No systemd: the pads live in Kodi, and stop with it."""
    hub = Hub(lambda m: log(m))
    try:
        server = Server(PORT, hub, lambda m: log(m))
    except OSError as e:
        log("can't listen on port %d: %s" % (PORT, e), xbmc.LOGERROR)
        return
    server.start()
    log("listening on port %d (inside Kodi)" % PORT)
    while not monitor.waitForAbort(10):
        hub.tidy()
    server.stop()
    hub.close()


def main():
    try:
        write_buttonmaps()
    except OSError as e:
        log("can't write the button maps: %s" % e, xbmc.LOGWARNING)
    monitor = xbmc.Monitor()
    if start_service():
        log("the pads run in %s" % UNIT)
        monitor.waitForAbort()        # nothing else to do; Kodi stopping leaves the service on
    else:
        run_here(monitor)


if __name__ == "__main__":
    main()
