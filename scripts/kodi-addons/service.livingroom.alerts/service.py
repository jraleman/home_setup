"""Check for emergencies every few minutes; each one pops up once, in the corner.

What counts as an emergency is in alerts.py. An alert the NWS updates (a new
message that references the old one) doesn't pop up again. What has been
shown is kept in seen.json in the add-on's data folder, so a Kodi restart
doesn't show it again either.
"""
import json
import os
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import alerts

EVERY = 5 * 60              # seconds between checks
SHOW_MS = 20000             # how long a notification stays up
KEEP = 3 * 24 * 3600        # forget shown alerts after this long

DATA = xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo("profile"))
SEEN = os.path.join(DATA, "seen.json")


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("[alerts] %s" % msg, level)


def load_seen():
    try:
        with open(SEEN) as f:
            seen = json.load(f)
    except (OSError, ValueError):
        return {}
    cutoff = time.time() - KEEP
    return {k: t for k, t in seen.items() if t > cutoff}


def save_seen(seen):
    os.makedirs(DATA, exist_ok=True)
    with open(SEEN, "w") as f:
        json.dump(seen, f)


def check(seen):
    now = time.time()
    for a in alerts.current(log=lambda m: log(m, xbmc.LOGWARNING)):
        old = a["id"] in seen or any(r in seen for r in a["refs"])
        seen[a["id"]] = now
        if old:
            continue
        log("%s - %s" % (a["heading"], a["message"]))
        xbmcgui.Dialog().notification(a["heading"], a["message"],
                                      xbmcgui.NOTIFICATION_WARNING, SHOW_MS, True)
    save_seen(seen)


if __name__ == "__main__":
    monitor = xbmc.Monitor()
    seen = load_seen()
    if not monitor.waitForAbort(30):            # let the network come up first
        while True:
            try:
                check(seen)
            except Exception as exc:
                log("check failed: %s" % exc, xbmc.LOGWARNING)
            if monitor.waitForAbort(EVERY):
                break
