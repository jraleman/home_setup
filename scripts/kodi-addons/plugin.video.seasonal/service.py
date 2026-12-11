"""Keep the seasonal row up to date, from inside Kodi.

- **New titles:** Kodi only reloads a home-screen row when its path changes.
  The row's path includes $INFO[Window(Home).Property(Seasonal.Reload)],
  which is set to row.json's modification time, so the row shows the day's
  titles without a skin reload.
- **The row added or removed:** the seasonal builder (outside Kodi) changes
  the skin's menu file and leaves a "rebuild" file here. Then, in two steps:

  1. once nothing is playing, rebuild the menu without reloading the skin
     (about 20 seconds of work, nothing on screen);
  2. reload the skin (a blink) only when Kodi is on Home, with no screensaver,
     no dialog and nothing playing: usually just after someone turns the TV on.

  Why: reloading the skin under the Kaster screensaver (a Python window)
  crashed Kodi a minute later, and Kodi's restart turned the TV on (tried on
  2026-12-11). And it's done from here because every way in from outside
  Kodi (kodi-send, or JSON-RPC's Addons.ExecuteAddon, which opens
  script.skinvariables as a video plugin) ends the screensaver, which turns
  the TV on over HDMI-CEC.
"""
import os
import time

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

HOME = xbmcgui.Window(10000)
PROFILE = xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo("profile"))
ROW = os.path.join(PROFILE, "row.json")
REBUILD = os.path.join(PROFILE, "rebuild")   # from the builder: the menu file changed
RELOAD = os.path.join(PROFILE, "reload")     # rebuilt; the skin still shows the old menu
BUILD_TIME = 120                             # the rebuild runs in the background (~20 s)
IDLE_ON_HOME = ("Window.IsActive(home) + !System.ScreenSaverActive + "
                "!System.HasActiveModalDialog + !Player.HasMedia")


def log(msg):
    xbmc.log("[plugin.video.seasonal] %s" % msg, xbmc.LOGINFO)


def stamp():
    try:
        return str(int(os.path.getmtime(ROW)))
    except OSError:
        return "0"


def move(src, dst):
    try:
        os.replace(src, dst)
        return True
    except OSError:
        return False


def step(player):
    if os.path.exists(REBUILD) and not player.isPlaying() and move(REBUILD, RELOAD):
        os.utime(RELOAD)                      # when the rebuild started
        log("rebuilding the menu for the seasonal row (the skin reloads later, on Home)")
        xbmc.executebuiltin("RunScript(script.skinvariables,action=buildtemplate,force,no_reload)")
        return
    try:
        built = time.time() - os.path.getmtime(RELOAD) > BUILD_TIME
    except OSError:
        built = False
    if built and xbmc.getCondVisibility(IDLE_ON_HOME):
        xbmc.Monitor().waitForAbort(3)   # still idle a moment later (not mid-wake)
        if xbmc.getCondVisibility(IDLE_ON_HOME):
            try:
                os.remove(RELOAD)
            except OSError:
                return
            log("reloading the skin for the seasonal row")
            xbmc.executebuiltin("ReloadSkin()")


if __name__ == "__main__":
    # Kodi just started, so its skin already has the last rebuilt menu.
    try:
        os.remove(RELOAD)
    except OSError:
        pass
    monitor = xbmc.Monitor()
    player = xbmc.Player()
    last = None
    while True:
        now = stamp()
        if now != last:
            HOME.setProperty("Seasonal.Reload", now)
            last = now
        step(player)
        if monitor.waitForAbort(10):
            break
