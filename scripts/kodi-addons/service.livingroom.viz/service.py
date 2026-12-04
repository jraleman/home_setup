"""Pick the music visualizer, and make the visualizers look good.

Kodi shows one visualizer (Settings → Player → Music → Visualisation,
musicplayer.visualisation) whenever music plays full screen; with none set,
the screen is black. This service keeps a mode:

  "shuffle"           each radio station that starts gets the other of the
                      two richest visualizers (projectM, Shadertoy), on a
                      random look
  "<add-on ID>"       that visualizer, always

The web remote changes the mode with JSONRPC.NotifyAll, sender
"livingroom.viz", message "set", data {"viz": "shuffle" | "<add-on ID>"}.
The mode is kept in this add-on's settings and published in
Window(Home).Property(LivingRoom.Viz.Mode), so the web remote can tick it.

Kodi only loads a visualizer when its screen opens: changing the setting
while the visualizer is on screen does nothing you can see. So when the
music screen is showing, it's closed and opened again (Home flashes for a
moment).

The looks (see the README): out of the box, projectM runs through
thousands of presets, many of which come out white, blank or at 6-15 fps on
the Pi 5, and Shadertoy starts on a plain LED bar graph. So on start the
service gives:
  projectM    a folder of the presets in resources/projectm.txt, shuffled,
              each for 30 s, at the "High" quality
  Shadertoy   a preset list of the shaders in resources/shadertoy.txt
  Spectrum    the tallest bars
  Waveform    a thick rust line on the house navy
Visualizer settings are only changed while no visualizer is on screen:
projectM crashes Kodi when its settings change under it.
"""
import json
import os
import random
import re
import shutil

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

ADDON = xbmcaddon.Addon()
HERE = xbmcvfs.translatePath(ADDON.getAddonInfo("path"))
DATA = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
HOME = xbmcgui.Window(10000)
PROP = "LivingRoom.Viz.Mode"
SENDER = "livingroom.viz"
SETTING = "musicplayer.visualisation"
SHUFFLE = ["visualization.projectm", "visualization.shadertoy"]   # the rich ones


def log(msg):
    xbmc.log("[service.livingroom.viz] " + msg, xbmc.LOGINFO)


def rpc(method, **params):
    r = json.loads(xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params})))
    return r.get("result")


def installed():
    """{add-on ID: name} of the visualizers that are installed and enabled."""
    r = rpc("Addons.GetAddons", type="xbmc.player.musicviz", enabled=True, properties=["name"]) or {}
    return {a["addonid"]: a["name"] for a in r.get("addons", [])}


def current():
    return (rpc("Settings.GetSettingValue", setting=SETTING) or {}).get("value", "")


def on_radio():
    # (getPlayingFile gives the stream's own address, not the pvr:// one)
    return xbmc.getCondVisibility("Pvr.IsPlayingRadio")


def viz_open():
    return xbmc.getCondVisibility("Window.IsActive(visualisation)")


def show(viz, force=False):
    """Make viz the visualizer, and reload the music screen if it's showing.

    Visualisation.Name follows the setting, not the visualizer on screen, so
    it can't tell whether a reload is needed: a change gets one, and so does
    a choice from the web remote (force), in case the screen was opened
    before the setting last changed. Returns whether the screen is showing."""
    if current() != viz:
        rpc("Settings.SetSettingValue", setting=SETTING, value=viz)
        log("visualizer: " + viz)
    elif not force:
        return viz_open()
    # The music screen may still be opening (a station just started): give it
    # a moment. A screen that opens after the change loads the new one itself.
    for _ in range(6):
        if viz_open():
            xbmc.executebuiltin("ActivateWindow(home)")
            xbmc.sleep(400)
            xbmc.executebuiltin("ActivateWindow(visualisation)")
            return True
        xbmc.sleep(250)
    return False


def shuffle(names):
    pool = [v for v in SHUFFLE if v in names] or list(names)
    if not pool:
        return
    now = current()
    pick = random.choice([v for v in pool if v != now] or pool)
    show(pick)
    # a different look too, once it has loaded
    for _ in range(12):
        xbmc.sleep(500)
        if viz_open():
            xbmc.sleep(1500)
            # projectM ignores RandomPreset, but its NextPreset is random
            # while its own shuffle is on
            xbmc.executebuiltin("Action(%s)" % ("NextPreset" if pick == "visualization.projectm" else "RandomPreset"))
            return


# ---- the looks ----------------------------------------------------------------------
def _lines(name):
    try:
        with open(os.path.join(HERE, "resources", name), encoding="utf-8") as fh:
            return [l.strip() for l in fh if l.strip() and not l.startswith("#")]
    except OSError:
        return []


def _set(addon_id, values):
    """Set a visualizer's settings, only those that differ (a change restarts it)."""
    try:
        a = xbmcaddon.Addon(addon_id)
    except RuntimeError:            # not installed
        return
    for key, value in values.items():
        try:
            if isinstance(value, bool):
                if a.getSettingBool(key) != value:
                    a.setSettingBool(key, value)
            elif isinstance(value, int):
                if a.getSettingInt(key) != value:
                    a.setSettingInt(key, value)
            elif isinstance(value, float):
                if abs(a.getSettingNumber(key) - value) > 1e-6:
                    a.setSettingNumber(key, value)
            elif a.getSetting(key) != value:
                a.setSetting(key, value)
        except (RuntimeError, TypeError) as exc:
            log("%s %s: %s" % (addon_id, key, exc))


def setup_projectm():
    src = xbmcvfs.translatePath("special://home/addons/visualization.projectm/resources/projectM/presets")
    if not os.path.isdir(src):
        return
    folder = os.path.join(DATA, "projectm")
    wanted = {os.path.basename(p): os.path.join(src, p) for p in _lines("projectm.txt")}
    os.makedirs(folder, exist_ok=True)
    for f in os.listdir(folder):
        if f not in wanted:
            os.remove(os.path.join(folder, f))
    for name, path in wanted.items():
        if os.path.exists(path) and not os.path.exists(os.path.join(folder, name)):
            shutil.copyfile(path, os.path.join(folder, name))
    _set("visualization.projectm", {"preset_pack": "-1", "user_preset_folder": folder,
                                    "shuffle": True, "quality": "1024",
                                    "preset_duration": 30, "smooth_duration": 5})


def setup_shadertoy():
    src = xbmcvfs.translatePath("special://home/addons/visualization.shadertoy/resources/presets.json")
    try:
        with open(src, encoding="utf-8") as fh:
            presets = json.loads(re.sub(r"/\*.*?\*/", "", fh.read(), flags=re.S))["presets"]
    except (OSError, ValueError, KeyError):
        return
    keep = _lines("shadertoy.txt")
    chosen = [p for p in presets if isinstance(p[0], str) and any(p[0].startswith(k) for k in keep)]
    if not chosen:
        return
    path = os.path.join(DATA, "shadertoy.json")
    text = json.dumps({"presets": chosen}, indent=1)
    try:
        with open(path, encoding="utf-8") as fh:
            same = fh.read() == text
    except OSError:
        same = False
    if not same:
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
    _set("visualization.shadertoy", {"presetfile": path})


def setup():
    os.makedirs(DATA, exist_ok=True)
    setup_projectm()
    setup_shadertoy()
    _set("visualization.spectrum", {"bar_height": 3, "speed": 3})        # Very big, fast
    _set("visualization.waveform", {"line-thickness": 6, "points-per-line": 300,
                                    "line-red": 0.88, "line-green": 0.39, "line-blue": 0.18,   # rust
                                    "bg-red": 0.05, "bg-green": 0.08, "bg-blue": 0.18})        # navy
    log("looks set")


class Player(xbmc.Player):
    def __init__(self, service):
        super().__init__()
        self.service = service

    def onAVStarted(self):
        if self.service.mode == "shuffle" and on_radio():
            shuffle(installed())


class Service(xbmc.Monitor):
    def __init__(self):
        super().__init__()
        self.mode = ADDON.getSetting("mode") or "shuffle"
        HOME.setProperty(PROP, self.mode)
        self.player = Player(self)

    def onNotification(self, sender, method, data):
        if sender != SENDER or not method.endswith("set"):
            return
        try:
            viz = json.loads(data).get("viz", "")
        except (ValueError, AttributeError):
            return
        names = installed()
        if viz != "shuffle" and viz not in names:
            log("not an installed visualizer: %r" % viz)
            return
        self.mode = viz
        ADDON.setSetting("mode", viz)
        HOME.setProperty(PROP, viz)
        log("mode: " + viz)
        if viz == "shuffle":
            if on_radio():
                shuffle(names)          # show that it's on: a new one right away
        else:
            show(viz, force=True)


if __name__ == "__main__":
    service = Service()
    log("started, mode " + service.mode)
    pending = True
    while not service.abortRequested():
        if pending and not viz_open():
            try:
                setup()
            except OSError as exc:
                log("setting up the looks: %s" % exc)
            pending = False
        if service.waitForAbort(30 if pending else 3600):
            break
    HOME.clearProperty(PROP)
