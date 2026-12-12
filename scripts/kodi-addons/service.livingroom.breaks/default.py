"""Break Time by hand, for trying it out:

    RunScript(service.livingroom.breaks,preview)              a pretend 60-second break
    RunScript(service.livingroom.breaks,preview,30,football)  30 seconds of one kind only:
                                                              trivia (general), football,
                                                              quiz (both), history, meme or pause
    RunScript(service.livingroom.breaks,preview,10,meme,mute) the same, muting Kodi like a real break
    RunScript(service.livingroom.breaks,refresh)              fetch all the cards again now

A preview doesn't mute unless asked to. Opening the add-on from the Programs list runs a
preview too.
"""
import json
import sys
import time

import xbmc
import xbmcaddon
import xbmcvfs

import overlay
from cards import Cards

ADDON = xbmcaddon.Addon()


def log(msg, warn=False):
    xbmc.log("[breaks] %s" % msg, xbmc.LOGWARNING if warn else xbmc.LOGINFO)


def preview(seconds=60, kind=None, mute=False):
    cards = Cards(xbmcvfs.translatePath(ADDON.getAddonInfo("profile")), log, gallery=ADDON.getSetting("gallery") or None)
    kinds = {"quiz": ["trivia", "football"]}.get(kind, [kind]) if kind and kind != "all" else \
        ["trivia", "football", "history", "meme"]
    brk = overlay.Break(cards, [k for k in kinds if k != "pause"], ADDON.getAddonInfo("path"), log,
                        live=False, mute=mute)
    end = time.time() + seconds
    brk.open(seconds)
    monitor = xbmc.Monitor()
    while not brk.closed and time.time() < end:
        brk.tick(end - time.time())
        if monitor.waitForAbort(0.25):
            break
    brk.close()


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a]
    what = args[0] if args else "preview"
    if what == "refresh":
        xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "JSONRPC.NotifyAll",
                                        "params": {"sender": "livingroom.breaks", "message": "refresh"}}))
        log("asked the service to refresh the cards")
    else:
        try:
            secs = int(args[1]) if len(args) > 1 else 60
        except ValueError:
            secs = 60
        preview(secs, args[2] if len(args) > 2 else None, len(args) > 3 and args[3] == "mute")
