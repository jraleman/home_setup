"""Turn the TV on or off over HDMI-CEC, like the power button on its remote.

Kodi's JSON-RPC has no CEC call, so the web remote runs this script with
Addons.ExecuteAddon {"addonid": "script.livingroom.power", "params": ["toggle"]}.

    toggle  what the remote's power button does: off if the TV is on, on if not
    on      wake the TV and switch it to Kodi's input (CECActivateSource)
    off     stop what's playing, go back to Home (first item), then put the
            TV in standby (CECStandby); Kodi keeps running
    status  only look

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

from power import OFF, ON, go_home, log, remember, tv_state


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
        if state in ON:
            arg = "off"
        elif state in OFF:
            arg = "on"
    command = {"on": "CECActivateSource", "off": "CECStandby"}.get(arg, "CECToggleState")
    log("%s (TV was %s) -> %s" % (sys.argv[1:] or ["toggle"], state or "not answering", command))
    remember("to-standby" if arg == "off" else "to-on" if arg == "on" else state)
    if arg == "off":
        go_home("web remote")
    xbmc.executebuiltin(command)
    # the TV takes a few seconds to switch; then record where it ended up
    for _ in range(6):
        time.sleep(2)
        state = tv_state()
        if state in ("on", "standby"):
            break
    remember(state)


main()
