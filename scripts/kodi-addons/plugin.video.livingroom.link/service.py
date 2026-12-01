"""Keep yt-dlp fresh: a minute after Kodi starts, then every 6 hours, refresh
it if it's more than a day old (resolve.ensure_ytdlp). Sites change often,
and an old yt-dlp is the usual reason a link stops playing.
"""
import xbmc
import xbmcaddon
import xbmcvfs

import resolve

DATA = xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo("profile"))


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("[playlink] %s" % msg, level)


if __name__ == "__main__":
    monitor = xbmc.Monitor()
    wait = 60
    while not monitor.waitForAbort(wait):
        try:
            resolve.ensure_ytdlp(DATA, log)
        except Exception as exc:
            log("couldn't get yt-dlp: %s" % exc, xbmc.LOGWARNING)
        wait = 6 * 3600
