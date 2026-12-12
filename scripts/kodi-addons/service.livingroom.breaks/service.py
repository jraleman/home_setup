"""Break Time: covers ad breaks with quiz questions, memes and "on this day".

Runs in the background from Kodi's start. It watches what the Ad Break
Badge (service.livingroom.ads) says about the break, in
Window(Home).Property(LivingRoom.Ad.Info), and while a break is on and the
video is full screen, it mutes Kodi and puts the overlay up (overlay.py).
When the break ends, or someone presses Back, the overlay goes and the
sound comes back.

The "Cover ad breaks" setting turns it all on or off for the house. The
web remote shows it as a switch: the service keeps
Window(Home).Property(LivingRoom.Breaks) = {"on": true|false}, and a
JSONRPC.NotifyAll from sender "livingroom.breaks", message "set", data
{"on": true|false} changes it (the service then announces message "state",
the same JSON). Off during a break: the cover goes and the sound comes
back straight away. On during a break: the rest of it is covered.

In the background it keeps the cards fresh (cards.py): trivia weekly,
"on this day" daily, a few memes daily (the football questions ship with
the add-on). A JSONRPC.NotifyAll from sender
"livingroom.breaks", message "refresh", refreshes them all now.
"""
import json
import os
import threading
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import overlay
from cards import Cards

ADDON = xbmcaddon.Addon()
PATH = ADDON.getAddonInfo("path")
DATA = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
HOME = xbmcgui.Window(10000)
INFO = "LivingRoom.Ad.Info"
STATE = "LivingRoom.Breaks"
SENDER = "livingroom.breaks"
MUTED = os.path.join(DATA, "muted-by-breaks")     # there while the overlay has Kodi muted
REFRESH_EVERY = 3600
# Kodi groups conditions with [ ], not ( )
FULL_SCREEN = ("[Window.IsActive(fullscreenvideo) | Window.IsActive(fullscreenlivetv)]"
               " + !System.HasActiveModalDialog")


def log(msg, warn=False):
    xbmc.log("[breaks] %s" % msg, xbmc.LOGWARNING if warn else xbmc.LOGINFO)


def setting_bool(sid, default=True):
    v = ADDON.getSetting(sid)
    return default if v == "" else v == "true"


class Service(xbmc.Monitor):
    def __init__(self):
        super().__init__()
        os.makedirs(DATA, exist_ok=True)
        self.read_settings()
        self.cards = Cards(DATA, log, gallery=self.gallery)
        self.brk = None
        self.break_at = None           # when the break on now started (its first "at"), or None
        self.skip = False              # this break: closed with Back, or too short to bother
        self.base = None               # (left, next, at) of the latest ad info
        self.paused_for = 0.0          # seconds paused since `at`
        self.last = time.time()
        self.force = threading.Event()
        if os.path.exists(MUTED):      # Kodi stopped while the overlay was up
            overlay.rpc("Application.SetMute", mute=False)
            os.remove(MUTED)
            log("unmuted Kodi: it was muted by a break when Kodi stopped")
        threading.Thread(target=self.keep_fresh, daemon=True).start()
        self.publish()

    def read_settings(self):
        self.on = setting_bool("on")
        self.on_live = setting_bool("live")
        self.on_movies = setting_bool("movies")
        self.mute = setting_bool("mute")
        try:
            self.early = float(ADDON.getSetting("early") or 3)
        except ValueError:
            self.early = 3.0
        try:
            self.least = int(float(ADDON.getSetting("min_break") or 15))
        except ValueError:
            self.least = 15
        self.kinds = [k for k in ("trivia", "football", "history", "meme") if setting_bool(k)]
        self.gallery = ADDON.getSetting("gallery") or None

    def publish(self, announce=True):
        state = {"on": self.on}
        HOME.setProperty(STATE, json.dumps(state))
        if announce:
            xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": "JSONRPC.NotifyAll",
                                            "params": {"sender": SENDER, "message": "state", "data": state}}))

    def onSettingsChanged(self):
        was = self.on
        self.read_settings()
        if self.on != was:
            log("covering ad breaks: %s" % ("on" if self.on else "off"))
            self.publish()
        self.cards.gallery = (self.gallery or self.cards.gallery).rstrip("/") + "/"

    def onNotification(self, sender, method, data):
        if sender != SENDER:
            return
        if method == "Other.refresh":
            self.force.set()
        elif method == "Other.set":
            try:
                on = json.loads(data).get("on")
            except (ValueError, AttributeError):
                return
            if isinstance(on, bool):
                if on == self.on:
                    self.publish()          # nothing to change: say so, so the phone settles
                else:
                    ADDON.setSetting("on", "true" if on else "false")
                    self.onSettingsChanged()   # Kodi may call it too: the second call changes nothing

    # ---- the cards, in the background ----
    def keep_fresh(self):
        if self.waitForAbort(40):      # let Kodi finish starting
            return
        while not self.abortRequested():
            force = self.force.is_set()
            self.force.clear()
            kinds = ["memes" if k == "meme" else k for k in self.kinds if k != "football"]
            self.cards.refresh(kinds, wait=self.waitForAbort, force=force)
            end = time.time() + REFRESH_EVERY
            while time.time() < end and not self.force.is_set():
                if self.waitForAbort(5):
                    return

    # ---- the breaks ----
    def info(self):
        try:
            d = json.loads(HOME.getProperty(INFO) or "{}")
        except ValueError:
            return {}
        return d if isinstance(d, dict) else {}

    def tick(self):
        now = time.time()
        dt, self.last = now - self.last, now
        d = self.info()
        kind = d.get("kind")
        playing = xbmc.getCondVisibility("Player.HasVideo")
        paused = xbmc.getCondVisibility("Player.Paused")

        # how long is left, or until the next break, counting only the time the video really played
        base = (d.get("left"), d.get("next"), d.get("at"))
        if base != self.base:
            self.base, self.paused_for = base, 0.0
        elif paused:
            self.paused_for += dt
        played = now - d["at"] - self.paused_for if d.get("at") else 0.0
        left = max(0.0, d["left"] - played) if d.get("left") is not None else None
        soon = d["next"] - played if d.get("next") is not None and not d.get("ad") else None

        # live channels: the badge reads the stream ahead of the picture, and its
        # estimate runs a little late, so come up a few seconds before it says
        early = kind == "live" and soon is not None and -5 < soon <= self.early
        wanted = (kind == "live" and self.on_live) or (kind == "movie" and self.on_movies)
        ad = self.on and wanted and (bool(d.get("ad")) or early)

        if not ad or not playing:
            if self.brk:
                self.brk.close()
                self.brk = None
                log("break over")
            self.break_at, self.skip = None, False
            return

        if self.break_at is None:      # a new break
            self.break_at = d.get("at") or now
            self.skip = left is not None and left < self.least
            if self.skip:
                log("break too short to cover (%ds)" % left)

        if self.brk:
            if self.brk.closed:        # Back, or a key that does something else
                self.skip = self.skip or self.brk.by_user
                self.brk = None
                log("closed from the remote: the rest of this break shows")
            else:
                self.brk.tick(left, paused)
            return
        if self.skip:
            return
        if (left is None or left >= min(self.least, 8)) and xbmc.getCondVisibility(FULL_SCREEN):
            log("break: covering it (%s, %s)" % (kind, "starts in %.1fs: early" % soon if early and not d.get("ad") else
                                                 "%ds left" % left if left is not None else "length not known"))
            self.brk = overlay.Break(self.cards, self.kinds, PATH, log, live=kind == "live",
                                     mute=self.mute, muted_marker=MUTED)
            self.brk.open(left)

    def run(self):
        log("watching for ad breaks: %s%s" % (", ".join(self.kinds) or "no cards switched on",
                                               "" if self.on else " (switched off)"))
        while not self.abortRequested():
            try:
                self.tick()
            except Exception as e:      # never leave the TV covered or muted
                log("%r" % e, True)
                if self.brk:
                    try:
                        self.brk.close()
                    except Exception:
                        pass
                    self.brk = None
                self.skip = True
            if self.waitForAbort(0.25):
                break
        if self.brk:
            self.brk.close()
        HOME.clearProperty(STATE)          # the phones hide the switch


if __name__ == "__main__":
    Service().run()
