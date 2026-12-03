"""Keeps the chat: stores what's said and reacted, who's here and who read
what, and tells everyone.

Runs in the background from Kodi's start. It never shows anything on the TV:
the chat panel only opens from the Options menu (default.py).
See chat.py for the messages it hears and sends.
"""
import json
import os
import time

import xbmc
import xbmcaddon
import xbmcvfs

from chat import (CRITTERS, HERE_FOR, HERE_PROP, HOME, KEEP, MAX_NAME, MAX_TEXT, PROP, QUOTE,
                  REACTION_IDS, SEEN_PROP, SENDER, TV_UID, clean, log, notify, now_ms)

DATA = xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo("profile"))
FILE = os.path.join(DATA, "chat.json")
MAX_MENTIONS = 10


def person(d):
    """{uid, name, critter} from a phone's message, or None. The TV isn't a person."""
    uid = clean(d.get("uid"), 40, False)
    if not uid or uid == TV_UID:
        return None
    critter = d.get("critter")
    return {"uid": uid, "name": clean(d.get("name"), MAX_NAME, False) or "Someone",
            "critter": critter if critter in CRITTERS and critter != "tv" else "cat"}


class Chat(xbmc.Monitor):
    def __init__(self):
        super().__init__()
        self.msgs, self.next_id, self.seen = self.load()
        self.here = {}            # uid -> {uid, name, critter, until}: who has the chat open
        self.dirty = False        # who read what changed, not saved yet
        self.publish()
        self.publish_seen()
        self.publish_here(announce=False)

    # ---- keeping ----
    def load(self):
        try:
            with open(FILE, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return [], 1, {}
        if isinstance(data, list):              # chat.json from version 1.0: the messages alone
            data = {"msgs": data}
        if not isinstance(data, dict):
            return [], 1, {}
        msgs = [m for m in data.get("msgs") or [] if isinstance(m, dict) and isinstance(m.get("id"), int)][-KEEP:]
        next_id = max([data.get("next") if isinstance(data.get("next"), int) else 1] +
                      [m["id"] + 1 for m in msgs])
        seen = {u: s for u, s in (data.get("seen") or {}).items()
                if isinstance(s, dict) and isinstance(s.get("id"), int)}
        return msgs, next_id, seen

    def save(self):
        self.dirty = False
        try:
            os.makedirs(DATA, exist_ok=True)
            tmp = FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"next": self.next_id, "msgs": self.msgs, "seen": self.seen}, f, ensure_ascii=False)
            os.replace(tmp, FILE)
        except OSError as e:
            log("couldn't save the chat: %r" % e, xbmc.LOGWARNING)

    def publish(self):
        HOME.setProperty(PROP, json.dumps(self.msgs, ensure_ascii=False, separators=(",", ":")))

    def publish_seen(self):
        # only who read something still in the chat matters
        oldest = self.msgs[0]["id"] if self.msgs else self.next_id
        self.seen = {u: s for u, s in self.seen.items() if s["id"] >= oldest}
        HOME.setProperty(SEEN_PROP, json.dumps(self.seen, ensure_ascii=False, separators=(",", ":")))

    def publish_here(self, announce=True):
        people = [{k: p[k] for k in ("uid", "name", "critter")} for p in self.here.values()]
        HOME.setProperty(HERE_PROP, json.dumps(people, ensure_ascii=False, separators=(",", ":")))
        if announce:
            notify("present", {"people": people})

    # ---- hearing ----
    def onNotification(self, sender, method, data):
        if sender != SENDER:
            return
        handle = {"Other.say": self.say, "Other.react": self.react, "Other.here": self.arrive,
                  "Other.gone": self.leave, "Other.read": self.read, "Other.clear": self.clear}.get(method)
        if not handle:
            return
        try:
            d = json.loads(data)
            if isinstance(d, dict):
                handle(d)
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
        # a reply keeps what it answers as it was, so the quote survives that
        # message leaving the last 100
        try:
            rid = int(d["reply"]) if d.get("reply") is not None else None
        except (TypeError, ValueError):
            rid = None
        q = next((x for x in self.msgs if x.get("id") == rid), None) if rid else None
        if q:
            qt = q.get("text", "")
            m["reply"] = {"id": q["id"], "uid": q.get("uid"), "name": q.get("name"), "critter": q.get("critter"),
                          "text": qt if len(qt) <= QUOTE else qt[:QUOTE - 1].rstrip() + "…"}
        # @mentions: only the names that are really in the text
        at = {}
        if isinstance(d.get("at"), dict):
            for u, n in list(d["at"].items())[:MAX_MENTIONS]:
                u, n = clean(u, 40, False), clean(n, MAX_NAME, False)
                if u and n and u != TV_UID and ("@" + n).lower() in text.lower():
                    at[u] = n
        if at:
            m["at"] = at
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

    # ---- who's here ----
    def arrive(self, d):
        p = person(d)
        if not p:
            return
        old = self.here.get(p["uid"])
        self.here[p["uid"]] = dict(p, until=time.time() + HERE_FOR)
        if not old or any(old[k] != p[k] for k in p):
            self.publish_here()

    def leave(self, d):
        if self.here.pop(clean(d.get("uid"), 40, False), None):
            self.publish_here()

    def tick(self):
        """Every few seconds: forget whoever stopped saying they're here (a
        phone that went to sleep without saying goodbye), and save who read
        what."""
        now = time.time()
        gone = [u for u, p in self.here.items() if p["until"] < now]
        for u in gone:
            del self.here[u]
        if gone:
            self.publish_here()
        if self.dirty:
            self.save()

    # ---- who read what ----
    def read(self, d):
        p = person(d)
        try:
            mid = int(d.get("id"))
        except (TypeError, ValueError):
            return
        if not p or not 0 < mid < self.next_id:
            return
        old = self.seen.get(p["uid"])
        if old and old["id"] >= mid:
            return
        self.seen[p["uid"]] = {"id": mid, "name": p["name"], "critter": p["critter"]}
        self.publish_seen()
        self.dirty = True          # saved on the next tick: reads come in bursts
        notify("seen", dict(self.seen[p["uid"]], uid=p["uid"]))

    # ---- emptying ----
    def clear(self, d):
        log("chat cleared (%d messages) by %s" % (len(self.msgs), clean(d.get("uid"), 40, False) or "someone"))
        self.msgs, self.seen = [], {}
        self.publish()
        self.publish_seen()
        self.save()
        notify("cleared", {})


if __name__ == "__main__":
    chat = Chat()
    log("keeping the chat: %d messages" % len(chat.msgs))
    while not chat.waitForAbort(5):
        chat.tick()
    if chat.dirty:
        chat.save()
