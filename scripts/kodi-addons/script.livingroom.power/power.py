"""What the TV Power script and its background service share.

tv_state()  the TV's power state, asked over CEC
tv_key()    press one of the TV's own volume keys over CEC (up, down, mute)
go_home()   what turning the TV off leaves behind: nothing playing, no
            dialogs, Kodi's Home on its first side-menu item with its rows
            scrolled to the top (weather and events), as a fresh start
Cover       the "Good night" screen that hides go_home() while the TV turns off:
            one of SCENES, picked at random (never the same twice in a row)
"""
import json
import random
import re
import subprocess
import time

import xbmc
import xbmcaddon
import xbmcgui

PROP = "LivingRoom.TVPower"
DONE = "LivingRoom.TVPower.HomeAt"            # when go_home last ran (Unix time)
DEVICES = ["/dev/cec0", "/dev/cec1"]          # the Pi 5's two HDMI ports
STATE = re.compile(r"pwr-state:\s*([a-z-]+)")
OFF = ("standby", "to-standby")
ON = ("on", "to-on")
HOME_MENU = 300                               # Arctic Fuse 2's side menu on Home
SUMMARY = 100601                              # Home's first row: weather and events
# the Good night scenes: resources/skins/default/1080i/script-livingroom-power-off-<name>.xml
SCENES = ["tv", "moon", "lamp"]
LAST = "LivingRoom.TVPower.Scene"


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


KEYS = {"up": "volume-up", "down": "volume-down", "mute": "mute"}
_port = []                                    # the HDMI port the TV answered on


def tv_key(key):
    """Press the TV's own volume up, volume down or mute, as its remote does
    (the TV can't say what its volume is: CEC 1.4 only reports it for sound
    systems). One cec-ctl call sends the press and the release, ~150 ms."""
    ui = KEYS.get(key)
    if not ui:
        return False
    for dev in _port or DEVICES:
        try:
            out = subprocess.run(["cec-ctl", "-d", dev, "--to", "0", "--user-control-pressed", "ui-cmd=" + ui,
                                  "--user-control-released"], capture_output=True, text=True, timeout=4).stdout
        except (OSError, subprocess.SubprocessError):
            continue
        if "Sequence:" in out:                # sent (the unused port has no address and sends nothing)
            _port[:] = [dev]
            log("TV volume " + key)
            return True
    log("TV volume %s: no HDMI port took it" % key, xbmc.LOGWARNING)
    return False


def remember(state):
    xbmcgui.Window(10000).setProperty(PROP, state)


class Cover(xbmcgui.WindowXMLDialog):
    """Good night, over the whole screen: a sleepy TV in a nightcap, a moon
    rising among the stars, or a lamp switching itself off (SCENES)."""

    @classmethod
    def up(cls, scene=None):
        home = xbmcgui.Window(10000)
        if scene not in SCENES:
            scene = random.choice([s for s in SCENES if s != home.getProperty(LAST)] or SCENES)
        home.setProperty(LAST, scene)
        log("good night: " + scene)
        cover = cls("script-livingroom-power-off-%s.xml" % scene,
                    xbmcaddon.Addon("script.livingroom.power").getAddonInfo("path"), "default", "1080i")
        cover.show()                  # not modal: Kodi carries on underneath
        xbmc.sleep(250)               # its fade-in, before anything moves behind it
        return cover

    def down(self):
        self.close()
        xbmc.sleep(450)               # its fade-out

    def onAction(self, action):
        pass                          # keys don't close it: it goes by itself


def go_home(why, cover=False):
    """Stop everything playing, close dialogs, and leave Kodi on Home with the
    side menu on its first item. With cover, the Good night screen goes up
    first and is returned, still up, to be taken down (down()) once the TV is
    dark."""
    # first, so the service doesn't do it again when these stops reach it
    xbmcgui.Window(10000).setProperty(DONE, str(int(time.time())))
    xbmc.executebuiltin("Dialog.Close(all,true)")
    shown = Cover.up() if cover else None
    players = rpc("Player.GetActivePlayers") or []
    for p in players:
        rpc("Player.Stop", playerid=p["playerid"])
    # the TV does the volume (the web remote's buttons are the TV's): Kodi
    # stays at full, and never left muted
    rpc("Application.SetMute", mute=False)
    rpc("Application.SetVolume", volume=100)
    # a stopped video goes back to the screen it came from first: let it
    for _ in range(20):
        if not rpc("Player.GetActivePlayers"):
            break
        xbmc.sleep(250)
    xbmc.executebuiltin("ActivateWindow(home)")
    for _ in range(20):
        if xbmc.getCondVisibility("Window.IsActive(home)"):
            break
        xbmc.sleep(250)
    xbmc.sleep(300)
    xbmc.executebuiltin("Control.SetFocus(%d,0,absolute)" % HOME_MENU)
    xbmc.sleep(300)
    top_of_home()
    log("TV off (%s): stopped %d player(s), back to Home" % (why, len(players)))
    return shown


def top_of_home():
    """Scroll Home's rows back to the top, so the TV comes back on to the
    weather and events (the Summary row), on its first card."""
    # Arctic Fuse 2's own reset, as when you change side-menu items: hiding the
    # rows for a moment brings them back scrolled to the top
    xbmc.executebuiltin("SetProperty(Widgets.ResetPosition,1,home)")
    xbmc.sleep(250)
    xbmc.executebuiltin("ClearProperty(Widgets.ResetPosition,home)")
    xbmc.sleep(250)
    # a row keeps its own place: put the Summary back on its first card
    if xbmc.getInfoLabel("Container(%d).CurrentItem" % SUMMARY) not in ("", "1"):
        xbmc.executebuiltin("Control.SetFocus(%d,0,absolute)" % SUMMARY)
        xbmc.sleep(300)
        xbmc.executebuiltin("Control.SetFocus(%d,0,absolute)" % HOME_MENU)


def went_home_lately(seconds=20):
    try:
        return time.time() - int(xbmcgui.Window(10000).getProperty(DONE) or 0) < seconds
    except ValueError:
        return False
