"""Show a message in the middle of the TV until someone presses OK.

Kodi's JSON-RPC can only show the small notification in the corner
(GUI.ShowNotification), so the web remote runs this for its "Full screen"
messages:

    Addons.ExecuteAddon {"addonid": "script.livingroom.message",
                         "params": ["Dinner%27s%20ready!", "Message"]}

The first parameter is the message, the second the dialog's title (optional,
"Message" by default), both URL-encoded (encodeURIComponent): Kodi joins the
parameters with commas and splits them again, so a comma in a message would
cut it in two. "check" as the first parameter writes what arrived to Kodi's
log and shows nothing.
"""
import sys
from urllib.parse import unquote

import xbmc
import xbmcgui


def log(msg):
    xbmc.log("script.livingroom.message: " + msg, xbmc.LOGINFO)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "check":
        log("check: %r" % ([unquote(a) for a in args[1:]],))
    elif args and unquote(args[0]).strip():
        text = unquote(args[0]).strip()
        title = unquote(args[1]).strip() if len(args) > 1 and unquote(args[1]).strip() else "Message"
        log("showing %r" % text)
        xbmcgui.Dialog().ok(title, text)
