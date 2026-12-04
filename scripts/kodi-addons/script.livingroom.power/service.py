"""The TV's volume keys for the web remote, and, when the TV goes off by its
own remote, leave Kodi as the web remote does.

Volume: the web remote sends JSONRPC.NotifyAll, sender "livingroom.power",
message "volume", data {"key": "up" | "down" | "mute"}, and this presses that
key on the TV over CEC (power.tv_key). A running service answers in ~150 ms,
quicker than starting a script for every press.

Going off:

Kodi's CEC setting "When the TV is switched off: Stop playback" stops what's
playing, but Kodi then goes back to whatever screen the video came from (the
TV guide, a channel list...). This puts it on Home, first side-menu item,
like the web remote's Turn off the TV (default.py), so the TV always comes
back on to the top of Home.

Two ways to notice, both checked with the TV over CEC (cec-ctl):
  - playback stops: is the TV off? (Kodi's CEC setting just stopped it)
  - every minute: has the TV gone from on to off? (nothing was playing)
Only the change from on to off counts, so music started while the TV is
already off keeps playing. Each check also refreshes LivingRoom.TVPower.
"""
import json
import threading

import xbmc

from power import OFF, ON, go_home, log, remember, tv_key, tv_state, went_home_lately

SENDER = "livingroom.power"

POLL = 60


class Watcher(xbmc.Player):
    def __init__(self):
        super().__init__()
        self.last = ""
        self.lock = threading.Lock()

    def check(self, why):
        with self.lock:
            state = tv_state()
            if not state:
                return                      # the TV didn't answer: leave it
            was, self.last = self.last, state
            remember(state)
            # off just now: from on (the poll), or as playback stopped (Kodi's
            # CEC setting stops it when the TV goes off)
            if state in OFF and (was in ON or why == "playback stopped") and not went_home_lately():
                go_home("TV's remote, " + why)      # (the web remote's off has just done it)

    def onPlayBackStopped(self):
        # give the TV a moment to report standby
        threading.Timer(1.5, self.check, ["playback stopped"]).start()


class Monitor(xbmc.Monitor):
    def onNotification(self, sender, method, data):
        if sender != SENDER or not method.endswith("volume"):
            return
        try:
            tv_key(json.loads(data).get("key", ""))
        except (ValueError, AttributeError):
            pass


if __name__ == "__main__":
    monitor = Monitor()
    watcher = Watcher()
    log("watching for the TV going off")
    while not monitor.abortRequested():
        watcher.check("poll")
        if monitor.waitForAbort(POLL):
            break
