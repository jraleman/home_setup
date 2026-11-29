"""Turn the TV on or off over HDMI-CEC, like the power button on its remote.

Kodi's JSON-RPC has no CEC call, so the web remote runs this script with
Addons.ExecuteAddon {"addonid": "script.livingroom.power", "params": ["toggle"]}.

    toggle  what the remote's power button does: off if the TV is on, on if not
    on      wake the TV and switch it to Kodi's input (CECActivateSource)
    off     put the TV in standby (CECStandby); Kodi keeps running
    status  only look

Each run asks the TV for its power state (cec-ctl, alongside Kodi's own CEC
connection) and leaves it in the Home window property LivingRoom.TVPower:
"on", "standby", "to-on", "to-standby", or "" if the TV didn't answer. The web
remote reads it with XBMC.GetInfoLabels to show whether the TV is on.
"""
import re
import subprocess
import sys
import time

import xbmc
import xbmcgui

PROP = "LivingRoom.TVPower"
DEVICES = ["/dev/cec0", "/dev/cec1"]          # the Pi 5's two HDMI ports
STATE = re.compile(r"pwr-state:\s*([a-z-]+)")


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("script.livingroom.power: " + msg, level)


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


def main():
    arg = (sys.argv[1] if len(sys.argv) > 1 else "toggle").strip().lower()
    if arg not in ("toggle", "on", "off", "status"):
        log("unknown argument %r (use toggle, on, off or status)" % arg, xbmc.LOGWARNING)
        return
    state = tv_state()
    remember(state)
    if arg == "status":
        return
    if arg == "toggle":
        if state in ("on", "to-on"):
            arg = "off"
        elif state in ("standby", "to-standby"):
            arg = "on"
    command = {"on": "CECActivateSource", "off": "CECStandby"}.get(arg, "CECToggleState")
    log("%s (TV was %s) -> %s" % (sys.argv[1:] or ["toggle"], state or "not answering", command))
    remember("to-standby" if arg == "off" else "to-on" if arg == "on" else state)
    xbmc.executebuiltin(command)
    # the TV takes a few seconds to switch; then record where it ended up
    for _ in range(6):
        time.sleep(2)
        state = tv_state()
        if state in ("on", "standby"):
            break
    remember(state)


main()
