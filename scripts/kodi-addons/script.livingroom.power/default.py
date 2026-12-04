"""Turn the TV on or off over HDMI-CEC, like the power button on its remote.

Kodi's JSON-RPC has no CEC call, so the web remote runs this script with
Addons.ExecuteAddon {"addonid": "script.livingroom.power", "params": ["toggle"]}.

    toggle  what the remote's power button does: off if the TV is on, on if not
    on      wake the TV and switch it to Kodi's input (CECActivateSource)
    off     stop what's playing, go back to Home (first item), then put the
            TV in standby (CECStandby); Kodi keeps running. A "Good night"
            screen covers the TV meanwhile, until it's dark
    status  only look
    volume up | down | mute
            press that key on the TV (the service does it quicker: see
            service.py)
    preview show a Good night screen for 6 seconds, and nothing else; a second
            parameter picks the scene (tv, moon, lamp), else it's random

Turning the TV off from here leaves Kodi as the TV's own remote does (see
service.py): Kodi switching the TV off itself gets no "TV went off" news over
CEC, so it would otherwise carry on playing to a dark screen.

Each run asks the TV for its power state (cec-ctl, alongside Kodi's own CEC
connection) and leaves it in the Home window property LivingRoom.TVPower:
"on", "standby", "to-on", "to-standby", or "" if the TV didn't answer. The web
remote reads it with XBMC.GetInfoLabels to show whether the TV is on.
"""
import sys
import time

import xbmc
import xbmcgui

from power import OFF, ON, PROP, Cover, go_home, log, remember, tv_key, tv_state


def main():
    arg = (sys.argv[1] if len(sys.argv) > 1 else "toggle").strip().lower()
    if arg == "volume":
        tv_key(sys.argv[2].strip().lower() if len(sys.argv) > 2 else "")
        return
    if arg not in ("toggle", "on", "off", "status", "preview"):
        log("unknown argument %r (use toggle, on, off or status)" % arg, xbmc.LOGWARNING)
        return
    if arg == "preview":
        cover = Cover.up(sys.argv[2].strip().lower() if len(sys.argv) > 2 else None)
        xbmc.sleep(6000)
        cover.down()
        return
    state = tv_state()
    remember(state)
    if arg == "status":
        return
    if arg == "toggle":
        if state in ON:
            arg = "off"
        elif state in OFF:
            arg = "on"
    command = {"on": "CECActivateSource", "off": "CECStandby"}.get(arg, "CECToggleState")
    log("%s (TV was %s) -> %s" % (sys.argv[1:] or ["toggle"], state or "not answering", command))
    remember("to-standby" if arg == "off" else "to-on" if arg == "on" else state)
    cover = go_home("web remote", cover=True) if arg == "off" else None
    xbmc.executebuiltin(command)
    # the TV takes a few seconds to switch; then record where it ended up
    try:
        for _ in range(6):
            time.sleep(2)
            if cover and xbmcgui.Window(10000).getProperty(PROP) in ON:
                return                # turned back on meanwhile (that run records it)
            state = tv_state()
            if state in ("on", "standby"):
                break
        remember(state)
        if cover and state == "standby":
            time.sleep(1)             # the picture can linger a moment after it says so
    finally:
        if cover:
            cover.down()


main()
