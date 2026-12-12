"""What the chat's service and TV panel share.

Messages travel as Kodi announcements (JSON-RPC `JSONRPC.NotifyAll`, sender
"livingroom.chat"), which every WebSocket client and every add-on hears:

    say     {uid, name, critter, text, cid, reply?, at?}
                                              a phone or the TV says something;
                                              reply: the id of the message it
                                              answers, at: {uid: name} of the
                                              people it @mentions
    react   {uid, name, id, emoji}            toggles a reaction on message `id`
    typing  {uid, name, critter}              someone is typing (nothing stores it)
    here    {uid, name, critter}              a phone has the chat open (and
                                              says so again every 15 seconds)
    gone    {uid}                             ... and closed or hid it
    read    {uid, name, critter, id}          a phone has read up to message `id`
    clear   {uid}                             empty the chat (the TV panel's
                                              Clear chat)

The service (service.py) is the only one that stores: it gives each `say` an
id and the time, keeps the last 100, and answers with

    said    the stored message: {id, ts, uid, cid, name, critter, text, re,
            reply?, at?}; reply = {id, uid, name, critter, text} is the message
            answered, as it was then
    reacted {id, re}                          re = {emoji: {uid: name}}
    present {people: [{uid, name, critter}]}  who has the chat open now
    seen    {uid, name, critter, id}          someone read up to message `id`
    cleared {}                                the chat is empty now

Ids keep counting up after a clear, so a phone's "read up to" stays right.
The service keeps three Home window properties, where the phones read them
(XBMC.GetInfoLabels) and the TV panel too: `LivingRoom.Chat` (the messages),
`LivingRoom.ChatHere` (who's here) and `LivingRoom.ChatSeen` ({uid: {id, name,
critter}}). Messages and who read what are also in `chat.json` in the add-on's
data folder, for restarts.

CRITTERS and REACTIONS are the same as in the phone page
(webinterface.livingroom.chat/chat.js): change both together.
"""
import json
import re
import time

import xbmc
import xbmcgui

SENDER = "livingroom.chat"
PROP = "LivingRoom.Chat"
HERE_PROP = "LivingRoom.ChatHere"
SEEN_PROP = "LivingRoom.ChatSeen"
KEEP = 100            # messages kept
MAX_TEXT = 500        # characters in a message
MAX_NAME = 20         # characters in a name
QUOTE = 140           # characters of a message kept in a reply to it
HERE_FOR = 40         # seconds someone stays "here" without saying so again
TV_UID = "tv"

# id: (Twemoji picture, pastel as Kodi's AARRGGBB)
CRITTERS = {
    "cat": ("1f431", "FFFFD9B0"),
    "dog": ("1f436", "FFEBCDA9"),
    "bunny": ("1f430", "FFF6C8EC"),
    "fox": ("1f98a", "FFFFC6A0"),
    "panda": ("1f43c", "FFE4E8F2"),
    "koala": ("1f428", "FFC9D4E6"),
    "frog": ("1f438", "FFB4EBC6"),
    "pig": ("1f437", "FFFFB8C0"),
    "chick": ("1f425", "FFFFE58F"),
    "penguin": ("1f427", "FFAED8FF"),
    "unicorn": ("1f984", "FFD3C4FF"),
    "tiger": ("1f42f", "FFFFC872"),
    "tv": ("1f4fa", "FFA5E6E2"),       # messages sent from the TV itself
}
# id, Twemoji picture, name on the TV
REACTIONS = [
    ("heart", "2764", "Love"),
    ("haha", "1f602", "Haha"),
    ("like", "1f44d", "Like"),
    ("wow", "1f62e", "Wow"),
    ("sad", "1f622", "Sad"),
    ("party", "1f389", "Party"),
]
REACTION_IDS = {r[0] for r in REACTIONS}

HOME = xbmcgui.Window(10000)
_CONTROL = re.compile(r"[\x00-\x09\x0b-\x1f\x7f]")


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("[chat] " + msg, level)


def clean(value, limit, lines=True):
    """A string from a phone, made safe to keep: no control characters, at
    most two blank lines in a row (or none at all), trimmed to `limit`."""
    s = _CONTROL.sub("", str(value or "").replace("\r\n", "\n").replace("\r", "\n"))
    s = re.sub(r"\n{3,}", "\n\n", s) if lines else s.replace("\n", " ")
    return s.strip()[:limit].strip()


def history():
    try:
        msgs = json.loads(HOME.getProperty(PROP) or "[]")
        return msgs if isinstance(msgs, list) else []
    except ValueError:
        return []


def notify(message, data):
    """Announce to every phone and add-on (JSONRPC.NotifyAll)."""
    xbmc.executeJSONRPC(json.dumps({
        "jsonrpc": "2.0", "id": 1, "method": "JSONRPC.NotifyAll",
        "params": {"sender": SENDER, "message": message, "data": data},
    }))


def now_ms():
    return int(time.time() * 1000)
