"""Keeps the chat: stores what's said and reacted, and tells everyone.

Runs in the background from Kodi's start. It never shows anything on the TV:
the chat panel only opens from the Options menu (default.py).
See chat.py for the messages it hears and sends.
"""
import json
import os

import xbmc
import xbmcaddon
import xbmcvfs

from chat import (CRITTERS, HOME, KEEP, MAX_NAME, MAX_TEXT, PROP, REACTION_IDS,
                  SENDER, clean, log, notify, now_ms)

DATA = xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo("profile"))
FILE = os.path.join(DATA, "chat.json")


class Chat(xbmc.Monitor):
    def __init__(self):
        super().__init__()
        self.msgs = self.load()
        self.next_id = max((m["id"] for m in self.msgs), default=0) + 1
        self.publish()

    # ---- keeping ----
    def load(self):
        try:
            with open(FILE, encoding="utf-8") as f:
                msgs = json.load(f)
        except (OSError, ValueError):
            return []
        return [m for m in msgs if isinstance(m, dict) and isinstance(m.get("id"), int)][-KEEP:]

    def save(self):
        try:
            os.makedirs(DATA, exist_ok=True)
            tmp = FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.msgs, f, ensure_ascii=False)
            os.replace(tmp, FILE)
        except OSError as e:
            log("couldn't save the chat: %r" % e, xbmc.LOGWARNING)

    def publish(self):
        HOME.setProperty(PROP, json.dumps(self.msgs, ensure_ascii=False, separators=(",", ":")))

    # ---- hearing ----
    def onNotification(self, sender, method, data):
        if sender != SENDER or method not in ("Other.say", "Other.react"):
            return
        try:
            d = json.loads(data)
            if not isinstance(d, dict):
                return
            if method == "Other.say":
                self.say(d)
            else:
                self.react(d)
        except Exception as e:     # a bad message must never stop the service
            log("couldn't handle %s %r: %r" % (method, data[:200], e), xbmc.LOGWARNING)

    def say(self, d):
        uid, text, cid = clean(d.get("uid"), 40, False), clean(d.get("text"), MAX_TEXT), clean(d.get("cid"), 40, False)
        if not uid or not text:
            return
        if cid:
            for m in self.msgs[-30:]:
                if m.get("uid") == uid and m.get("cid") == cid:     # sent again: it's already here
                    notify("said", m)
                    return
        m = {
            "id": self.next_id, "ts": now_ms(), "uid": uid, "cid": cid,
            "name": clean(d.get("name"), MAX_NAME, False) or "Someone",
            "critter": d.get("critter") if d.get("critter") in CRITTERS else "cat",
            "text": text, "re": {},
        }
        self.next_id += 1
        self.msgs = (self.msgs + [m])[-KEEP:]
        self.publish()
        self.save()
        notify("said", m)

    def react(self, d):
        uid, emoji = clean(d.get("uid"), 40, False), d.get("emoji")
        try:
            mid = int(d.get("id"))
        except (TypeError, ValueError):
            return
        m = next((m for m in self.msgs if m.get("id") == mid), None)
        if not uid or emoji not in REACTION_IDS or m is None:
            return
        reactions = m.setdefault("re", {})
        had = uid in reactions.get(emoji, {})
        for key in list(reactions):           # one reaction each: a new one replaces the old
            reactions[key].pop(uid, None)
            if not reactions[key]:
                del reactions[key]
        if not had:
            reactions.setdefault(emoji, {})[uid] = clean(d.get("name"), MAX_NAME, False) or "Someone"
        self.publish()
        self.save()
        notify("reacted", {"id": mid, "re": reactions})


if __name__ == "__main__":
    chat = Chat()
    log("keeping the chat: %d messages" % len(chat.msgs))
    chat.waitForAbort()
