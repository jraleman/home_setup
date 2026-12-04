"""What the TV Power script and its background service share.

tv_state()  the TV's power state, asked over CEC
go_home()   what turning the TV off leaves behind: nothing playing, no
            dialogs, Kodi's Home on its first side-menu item, as a fresh start
"""
import json
import re
import subprocess
import time

import xbmc
import xbmcgui

PROP = "LivingRoom.TVPower"
DONE = "LivingRoom.TVPower.HomeAt"            # when go_home last ran (Unix time)
DEVICES = ["/dev/cec0", "/dev/cec1"]          # the Pi 5's two HDMI ports
STATE = re.compile(r"pwr-state:\s*([a-z-]+)")
OFF = ("standby", "to-standby")
ON = ("on", "to-on")
HOME_MENU = 300                               # Arctic Fuse 2's side menu on Home


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("script.livingroom.power: " + msg, level)


def rpc(method, **params):
    r = json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})))
    return r.get("result")


def tv_state():
    """The TV's power state as it reports it over CEC, or "" if it didn't."""
    for dev in DEVICES:
        try:
            out = subprocess.run(["cec-ctl", "-d", dev, "--to", "0", "--give-device-power-status"],
                                 capture_output=True, text=True, timeout=6).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        m = STATE.search(out)
        if m:
            return m.group(1)
    return ""


def remember(state):
    xbmcgui.Window(10000).setProperty(PROP, state)


def go_home(why):
    """Stop everything playing, close dialogs, and leave Kodi on Home with the
    side menu on its first item."""
    # first, so the service doesn't do it again when these stops reach it
    xbmcgui.Window(10000).setProperty(DONE, str(int(time.time())))
    players = rpc("Player.GetActivePlayers") or []
    for p in players:
        rpc("Player.Stop", playerid=p["playerid"])
    # a stopped video goes back to the screen it came from first: let it
    for _ in range(20):
        if not rpc("Player.GetActivePlayers"):
            break
        xbmc.sleep(250)
    xbmc.executebuiltin("Dialog.Close(all,true)")
    xbmc.executebuiltin("ActivateWindow(home)")
    for _ in range(20):
        if xbmc.getCondVisibility("Window.IsActive(home)"):
            break
        xbmc.sleep(250)
    xbmc.sleep(300)
    xbmc.executebuiltin("Control.SetFocus(%d,0,absolute)" % HOME_MENU)
    log("TV off (%s): stopped %d player(s), back to Home" % (why, len(players)))


def went_home_lately(seconds=20):
    try:
        return time.time() - int(xbmcgui.Window(10000).getProperty(DONE) or 0) < seconds
    except ValueError:
        return False
