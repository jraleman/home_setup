"""The chat panel on the TV: Options -> Chat (RunScript(script.livingroom.chat)).

A panel on the right of the screen with the last 100 messages, newest at the
bottom, that follows the chat live while it's open. OK on a message reacts to
it; *Say something* types a message from the TV; *Join* shows QR codes for
guests (the chat, and the Wi-Fi when it's set in the add-on's settings);
*Clear chat* empties it for everyone, after asking. Back closes it. Nothing else opens it: a new message
never does (service.py only stores).
"""
import json
import os
import re
import threading
import time

import hashlib
import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import qr
from chat import CRITTERS, REACTIONS, SENDER, TV_UID, history, log, notify

ADDON = xbmcaddon.Addon()
PATH = ADDON.getAddonInfo("path")
ART = os.path.join(PATH, "resources", "skins", "default", "media", "art")
DATA = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
WEB_ADDON = "webinterface.livingroom.chat"

LIST, SAY, CLEAR, JOIN = 50, 60, 70, 80
WIFI_SECURITY = ("WPA", "WEP", "nopass")     # the settings' Security, in order
CLOSE = (9, 10, 92, 216, 247, 275)     # parent dir, previous menu, back, …: every kind of Back
TYPING_FOR = 5                         # seconds "… is typing" stays after the last keypress
REACTION_NAMES = {r[0]: r[2] for r in REACTIONS}
REACTION_ART = {r[0]: r[1] for r in REACTIONS}

# Kodi's fonts have no emoji: they'd show as empty boxes, so they come out.
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️‍⃣]")


def art(code):
    return os.path.join(ART, code + ".png")


def plain(text):
    """Text as the TV can show it: no emoji, and no [ ] (Kodi would read [B],
    [COLOR …] as formatting)."""
    s = EMOJI.sub("", str(text or "")).replace("[", "(").replace("]", ")")
    return re.sub(r"[ \t]{2,}", " ", s).strip()


def tv_text(m):
    """A message's text for the panel: @mentions in bold, and a reply starts
    with what it answers, faded."""
    s = plain(m.get("text", "")) or "[I]sent an emoji[/I]"
    for name in sorted(set((m.get("at") or {}).values()), key=len, reverse=True):
        at = "@" + plain(name)
        s = re.sub(re.escape(at) + r"(?!\w)", lambda found: "[B]%s[/B]" % found.group(0), s, flags=re.I)
    q = m.get("reply")
    if isinstance(q, dict):
        quote = re.sub(r"\s+", " ", plain(q.get("text"))) or "an emoji"
        if len(quote) > 70:
            quote = quote[:69].rstrip() + "…"
        s = "[COLOR 99141C3A][I]Replying to %s: %s[/I][/COLOR][CR]%s" % (plain(q.get("name")) or "someone", quote, s)
    return s


def when(ts):
    """'7:41 PM', 'Yesterday 7:41 PM', 'Mon 7:41 PM' or '30 Nov 7:41 PM' (the Pi's time zone)."""
    t = time.localtime(ts / 1000)
    clock = "%d:%02d %s" % ((t.tm_hour % 12) or 12, t.tm_min, "AM" if t.tm_hour < 12 else "PM")
    days = (time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1)) -
            time.mktime(t[:3] + (0, 0, 0, 0, 0, -1))) / 86400
    if days < 0.5:
        return clock
    if days < 1.5:
        return "Yesterday " + clock
    if days < 6.5:
        return ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[t.tm_wday] + " " + clock
    return "%d %s %s" % (t.tm_mday, ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug",
                                      "Sep", "Oct", "Nov", "Dec")[t.tm_mon - 1], clock)


def join_names(names):
    names = list(names)
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def tv_name():
    name = xbmc.getInfoLabel("System.FriendlyName")
    return name if name and "busy" not in name.lower() else "Living Room TV"


def join_address():
    """Where phones open the chat: <TV>:<port>/addons/webinterface.livingroom.chat"""
    ip = xbmc.getInfoLabel("Network.IPAddress")
    try:
        r = json.loads(xbmc.executeJSONRPC(json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "Settings.GetSettingValue",
            "params": {"setting": "services.webserverport"}})))
        port = r["result"]["value"]
    except (ValueError, KeyError, TypeError):
        port = 8080
    host = ip if port == 80 else "%s:%s" % (ip, port)
    return "%s/addons/%s" % (host, WEB_ADDON)


def code_png(kind, text, size):
    """A QR code in the add-on's data folder, named after what it says (a new
    name when the address or the Wi-Fi changes, so Kodi never shows an old
    picture); older ones of the same kind are removed."""
    os.makedirs(DATA, exist_ok=True)
    name = "qr-%s-%s.png" % (kind, hashlib.sha1(("%d|%s" % (size, text)).encode("utf-8")).hexdigest()[:12])
    path = os.path.join(DATA, name)
    for old in os.listdir(DATA):
        if old.startswith("qr-%s-" % kind) and old != name:
            os.remove(os.path.join(DATA, old))
    if not os.path.exists(path):
        qr.make_png(text, path, size)
    return path


class Live(xbmc.Monitor):
    """Hears the chat while the panel is open."""

    def __init__(self, panel):
        super().__init__()
        self.panel = panel

    def onNotification(self, sender, method, data):
        if sender != SENDER:
            return
        try:
            d = json.loads(data)
        except ValueError:
            return
        if method in ("Other.said", "Other.reacted", "Other.cleared"):
            self.panel.refresh(d if method == "Other.said" else None)
        elif method == "Other.typing" and isinstance(d, dict) and d.get("uid") != TV_UID:
            self.panel.typing(d)


class Panel(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        super().__init__()
        self.msgs = []
        self.typers = {}          # uid -> (name, until)
        self.open = True
        self.joining = False      # the Join view is showing
        self.live = Live(self)

    def onInit(self):
        self.setProperty("join", join_address())
        self.refresh(follow=True)
        self.setFocusId(LIST if self.msgs else SAY)
        threading.Thread(target=self.tick, daemon=True).start()

    # ---- the list ----
    def item(self, m):
        critter, colour = CRITTERS.get(m.get("critter"), CRITTERS["cat"])
        li = xbmcgui.ListItem(m.get("name", ""))
        li.setArt({"icon": art(critter)})
        props = {
            "id": str(m.get("id")),
            "name": plain(m.get("name")) or "Someone",
            "when": when(m.get("ts", 0)),
            "text": tv_text(m),
            "colour": colour,
        }
        reactions = sorted((m.get("re") or {}).items(), key=lambda kv: -len(kv[1]))
        for i, (key, who) in enumerate(reactions[:3], 1):
            props["re%d" % i] = art(REACTION_ART.get(key, "2764"))
            props["re%dcount" % i] = str(len(who)) if len(who) > 1 else ""
        props["rewho"] = "     ".join("%s: %s" % (REACTION_NAMES.get(k, k), join_names(w.values())) for k, w in reactions)
        li.setProperties(props)
        return li

    def refresh(self, said=None, follow=False):
        if said and isinstance(said, dict):
            self.typers.pop(said.get("uid"), None)
            follow = follow or said.get("uid") == TV_UID
        try:
            lst = self.getControl(LIST)
        except RuntimeError:          # closing
            return
        old_pos, old_size = lst.getSelectedPosition(), lst.size()
        at_end = old_size == 0 or old_pos >= old_size - 1
        self.msgs = history()
        lst.reset()
        lst.addItems([self.item(m) for m in self.msgs])
        self.setProperty("empty", "" if self.msgs else "true")
        if self.msgs:
            lst.selectItem(len(self.msgs) - 1 if (follow or at_end) else min(old_pos, len(self.msgs) - 1))
        elif self.getFocusId() == LIST:       # emptied: nothing left to stand on
            self.setFocusId(SAY)

    # ---- typing ----
    def typing(self, d):
        uid = str(d.get("uid", ""))
        if uid:
            self.typers[uid] = (str(d.get("name") or "Someone")[:20], time.time() + TYPING_FOR)
            self.show_typing()

    def show_typing(self):
        now = time.time()
        self.typers = {u: v for u, v in self.typers.items() if v[1] > now}
        names = [v[0] for v in self.typers.values()]
        text = ""
        if len(names) == 1:
            text = names[0] + " is typing…"
        elif len(names) > 1:
            text = join_names(names[:3]) + " are typing…"
        if text != self.getProperty("typing"):
            self.setProperty("typing", text)

    def tick(self):
        while self.open and not self.live.waitForAbort(1):
            if self.typers:
                self.show_typing()

    # ---- the remote ----
    def onAction(self, action):
        if action.getId() in CLOSE:
            if self.joining:          # Back leaves the codes first
                self.show_join(False)
                return
            self.open = False
            self.close()

    def onClick(self, control):
        if control == LIST:
            self.react()
        elif control == SAY:
            self.say()
        elif control == CLEAR:
            self.clear()
        elif control == JOIN:
            self.show_join(not self.joining)

    # ---- join: QR codes in place of the messages ----
    def show_join(self, on):
        if on and not self.make_codes():
            return
        self.joining = on
        self.setProperty("joinview", "true" if on else "")
        self.getControl(JOIN).setLabel("Messages" if on else "Join")

    def make_codes(self):
        if not qr.available():
            xbmcgui.Dialog().ok("Join from a phone", "The QR codes need the qrcode module (script.module.qrcode, "
                                "in Kodi's add-on repository). Meanwhile, open this on a phone:[CR][B]%s[/B]" % join_address())
            return False
        if not xbmc.getInfoLabel("Network.IPAddress").strip(". 0"):
            xbmcgui.Dialog().notification("Chat", "The TV isn't on the network", art("1f4ac"), 4000, False)
            return False
        ssid = ADDON.getSetting("wifi_ssid").strip()
        try:
            security = WIFI_SECURITY[int(ADDON.getSetting("wifi_security") or 0)]
        except (ValueError, IndexError):
            security = "WPA"
        try:
            url = "http://%s/" % join_address()
            if ssid:
                self.setProperty("qr_wifi", code_png("wifi", qr.wifi_text(ssid, ADDON.getSetting("wifi_password"), security), 340))
                self.setProperty("qr_chat", code_png("chat", url, 340))
            else:
                self.setProperty("qr_chat", code_png("chat", url, 560))
        except Exception as e:        # a full disk, a name too long for a code…
            log("couldn't make the QR codes: %r" % e, xbmc.LOGWARNING)
            xbmcgui.Dialog().notification("Chat", "Couldn't make the QR codes", art("1f4ac"), 4000, False)
            return False
        self.setProperty("wifi", "true" if ssid else "")
        self.setProperty("joinhint", "Point the phone's camera at each code, in turn" if ssid
                         else "Point the phone's camera at the code")
        self.setProperty("wifi_name", plain(ssid))
        return True

    def react(self):
        lst = self.getControl(LIST)
        pos = lst.getSelectedPosition()
        if not 0 <= pos < len(self.msgs):
            return
        m = self.msgs[pos]
        mine = next((k for k, who in (m.get("re") or {}).items() if TV_UID in who), None)
        items = []
        for key, code, label in REACTIONS:
            li = xbmcgui.ListItem(label, "Tap again to remove it" if key == mine else "")
            li.setArt({"icon": art(code), "thumb": art(code)})
            items.append(li)
        choice = xbmcgui.Dialog().select("React to %s" % m.get("name", "this"), items, useDetails=True,
                                         preselect=[r[0] for r in REACTIONS].index(mine) if mine else -1)
        if choice >= 0:
            notify("react", {"uid": TV_UID, "name": tv_name(), "id": m.get("id"), "emoji": REACTIONS[choice][0]})

    def clear(self):
        if not self.msgs:
            xbmcgui.Dialog().notification("Chat", "The chat is already empty", art("1f4ac"), 3000, False)
            return
        n = len(self.msgs)
        if xbmcgui.Dialog().yesno(
                "Clear the chat?",
                "This deletes %s, here and on every phone. It can't be undone." %
                ("the only message" if n == 1 else "all %d messages" % n),
                nolabel="Keep them", yeslabel="Clear chat", defaultbutton=xbmcgui.DLG_YESNO_NO_BTN):
            notify("clear", {"uid": TV_UID})

    def say(self):
        text = xbmcgui.Dialog().input("Say something to the house").strip()
        if text:
            notify("say", {"uid": TV_UID, "name": tv_name(), "critter": "tv", "text": text,
                           "cid": "tv-%d" % (time.time() * 1000)})


if __name__ == "__main__":
    if xbmcgui.Window(10000).getProperty("LivingRoom.ChatOpen") == "true":
        log("the panel is already open")
    else:
        xbmcgui.Window(10000).setProperty("LivingRoom.ChatOpen", "true")
        try:
            panel = Panel("script-livingroom-chat.xml", PATH, "default", "1080i")
            panel.doModal()
            panel.open = False
            del panel
        finally:
            xbmcgui.Window(10000).clearProperty("LivingRoom.ChatOpen")
