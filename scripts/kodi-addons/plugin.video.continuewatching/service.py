"""Keep the Continue watching row fresh.

Kodi only reloads a home-screen row when its path changes. The row's path
includes $INFO[Window(Home).Property(ContinueWatching.Reload)], which this
service bumps a few seconds after playback stops (not while the player is
still shutting down), so coming back from a video or channel shows it at the
front of the row.
"""
import time

import xbmc
import xbmcgui

HOME = xbmcgui.Window(10000)
DELAY = 3  # seconds after playback stops


class Player(xbmc.Player):
    def __init__(self):
        super().__init__()
        self.stopped_at = 0

    def onPlayBackStopped(self):
        self.stopped_at = time.time()

    def onPlayBackEnded(self):
        self.stopped_at = time.time()


def bump():
    HOME.setProperty("ContinueWatching.Reload", str(int(time.time())))


if __name__ == "__main__":
    bump()
    player = Player()
    monitor = xbmc.Monitor()
    while not monitor.waitForAbort(1):
        if player.stopped_at and time.time() - player.stopped_at >= DELAY:
            player.stopped_at = 0
            if not player.isPlaying():
                bump()
