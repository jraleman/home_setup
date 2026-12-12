"""One ad break on the TV: the full-screen window and what it shows.

Questions come in rounds of two (football and general take turns), with a
meme or "on this day" between rounds. Each break starts easy and gets
harder round by round: easy, medium, hard, then easy again. Cards are
chosen to fit the time left in the break, when it's known: a question can
be the last card so its answer comes up as the show comes back, and a card
never leaves a few seconds of nothing at the end.

The remote, while it's up:
  OK, Right     next card (on a question: show the answer first)
  Menu          on a meme: never show that meme again
  Back          back to the show for the rest of this break
  Up, Down, channel and number keys, Stop, Pause, Info
                close it and do what the key normally does (change channel...)
"""
import json
import os
import time

import xbmc
import xbmcgui

XML = "script-livingroom-breaks.xml"
BAR, BAR_WIDTH = 300, 1600            # the question's time bar (id, full width)

CYCLE = ["quiz", "quiz", "meme", "quiz", "quiz", "history"]
QUIZ = ("trivia", "football")         # the settings that make up "quiz" (cards.question)
LEVELS = ("easy", "medium", "hard")   # a round is two questions; each round one level up
LEVEL_COLOUR = {"easy": "FF35B565", "medium": "FFFFB13B", "hard": "FFFF5C7A"}
TIME = {"question": 10, "answer": 5, "history": 15, "meme": 11, "pause": 15}
LEAST = {"quiz": 12, "history": 9, "meme": 7, "pause": 7}   # no point starting with less left
TAIL = 7                             # never leave less than this at the end: stretch the card

BACK = (9, 10, 92, 216, 247, 275)    # every kind of Back
NEXT = (2, 7, 100)                   # right, select, mouse click
MENU = (117,)                        # context menu (long OK, Menu, C)
FORWARD = {3: "Up", 4: "Down", 13: "Stop", 12: "Pause", 79: "Play", 229: "PlayPause",
           184: "ChannelUp", 185: "ChannelDown", 11: "Info"}
FORWARD.update({58 + n: "Number%d" % n for n in range(10)})

TILE = "70080A22"                     # an answer, before the reveal: dark glass on the aurora
TILE_RIGHT = "FF2FB35E"
TILE_WRONG = "38080A22"
INK = "FFF3F5FB"
INK_DIM = "66F3F5FB"


def rpc(method, **params):
    out = xbmc.executeJSONRPC(json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}))
    try:
        return json.loads(out).get("result")
    except ValueError:
        return None


def clock(seconds):
    s = max(0, int(seconds + 0.5))
    return "%d:%02d" % (s // 60, s % 60)


class Window(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.on_action = None
        self.ready = False

    def onInit(self):
        self.ready = True

    def onAction(self, action):
        if self.on_action:
            self.on_action(action.getId())


class Break:
    """The overlay for one break. tick() once or twice a second; closed tells when it's over."""

    def __init__(self, cards, kinds, path, log, live=False, mute=True, muted_marker=None):
        self.cards = cards
        self.sources = [k for k in kinds if k in QUIZ]
        self.kinds = (["quiz"] if self.sources else []) + [k for k in kinds if k in ("history", "meme")]
        self.asked = 0                  # questions so far this break: sets the level
        self.log = log
        self.live = live
        self.mute = mute
        self.marker = muted_marker      # a file that says "we muted Kodi" (survives a crash)
        self.muted = False
        self.closed = False
        self.by_user = False
        self.forward = None
        self.card = None
        self.phase = None               # trivia: "question" or "answer"
        self.started = self.due = self.reveal_at = 0
        self.ci = 0
        self.left = None
        self.win = Window(XML, path, "default", "1080i")
        self.win.on_action = self.action

    # ---- opening and closing ----
    def open(self, left):
        self.left = left
        if self.mute:
            self.mute_on()
        self.win.show()
        for _ in range(40):                 # wait for the controls (onInit)
            if self.win.ready:
                break
            xbmc.sleep(25)
        self.win.setProperty("live", "true" if self.live else "")
        self.next(time.time())
        self.tick(left)

    def close(self, by_user=False):
        if self.closed:
            return
        self.closed = True
        self.by_user = by_user
        self.win.on_action = None
        self.win.close()
        self.mute_off()
        if self.forward:
            xbmc.sleep(300)                 # let the window go first, or the key lands on it
            xbmc.executebuiltin("Action(%s)" % self.forward)
        del self.win

    def is_muted(self):
        return bool((rpc("Application.GetProperties", properties=["muted"]) or {}).get("muted"))

    def mute_on(self):
        if self.is_muted():
            self.log("Kodi was muted already: leaving its sound alone")
            return
        rpc("Application.SetMute", mute=True)
        self.muted = True
        self.log("muted Kodi")
        if self.marker:
            try:
                open(self.marker, "w").close()
            except OSError:
                pass

    def mute_off(self):
        if self.muted:
            for _ in range(5):              # check it took: never leave the show silent
                if not self.is_muted():
                    break
                rpc("Application.SetMute", mute=False)
                xbmc.sleep(200)
            ok = not self.is_muted()
            self.log("unmuted Kodi" if ok else "couldn't unmute Kodi", not ok)
            self.muted = False
        if self.marker:
            try:
                os.remove(self.marker)
            except OSError:
                pass

    # ---- the remote ----
    def action(self, aid):
        if self.closed:
            return
        if aid in BACK:
            self.close(by_user=True)
        elif aid in FORWARD:
            self.forward = FORWARD[aid]
            self.close(by_user=True)
        elif aid in NEXT:
            now = time.time()
            if self.card and self.card["kind"] == "trivia" and self.phase == "question":
                self.reveal_at = now
                self.due = max(self.due, now + TIME["answer"])
                self.tick(self.left)
            else:
                self.next(now)
        elif aid in MENU and self.card and self.card["kind"] == "meme":
            self.cards.hide_meme(self.card.get("key"))
            self.log("meme hidden for good: %s" % self.card.get("name"))
            xbmcgui.Dialog().notification("Meme hidden", "It won't show on this TV again.",
                                          xbmcgui.NOTIFICATION_INFO, 3000, False)
            self.next(time.time())

    # ---- what shows ----
    def pick(self, left):
        for i in range(len(CYCLE)):
            kind = CYCLE[(self.ci + i) % len(CYCLE)]
            if kind not in self.kinds or (left is not None and left < LEAST[kind]):
                continue
            if kind == "quiz":
                card = self.cards.question(LEVELS[(self.asked // 2) % len(LEVELS)], self.sources)
                self.asked += 1 if card else 0
            else:
                card = getattr(self.cards, kind)()
            if card:
                self.ci = (self.ci + i + 1) % len(CYCLE)
                return card
        if left is not None and left < LEAST["pause"] and self.card:
            return None                    # too little left for anything new: keep this one
        return self.cards.pause()

    def next(self, now):
        left = self.left
        card = self.pick(left)
        if card is None:
            self.due = now + max(left or 0, 1) + 30   # ends with the break
            return
        self.card, self.started = card, now
        kind = card["kind"]
        if kind == "trivia":
            q = TIME["question"]
            if left is not None and left - (q + TIME["answer"]) < LEAST["quiz"]:
                # the last question of the break: the answer comes as the show does
                # (or stays up a bit longer, rather than a question that drags)
                q = min(16, max(8, left - TIME["answer"]))
            self.phase = "question"
            self.reveal_at = now + q
            self.due = self.reveal_at + TIME["answer"]
        else:
            self.phase = None
            self.due = now + TIME[kind]
        if left is not None and left - (self.due - now) < TAIL:
            self.due = now + left + 30      # the last card: stays until the break ends
        self.show(card)

    def show(self, card):
        w = self.win
        w.setProperty("card", "")          # replays the card's entrance animation
        xbmc.sleep(40)
        kind = card["kind"]
        if kind == "trivia":
            n = len(card["answers"])
            w.setProperty("n", str(n))
            w.setProperty("cat", card["cat"].upper())
            w.setProperty("level", card.get("level", "easy").upper())
            w.setProperty("levelc", LEVEL_COLOUR.get(card.get("level"), LEVEL_COLOUR["easy"]))
            w.setProperty("q", card["q"])
            for i in range(4):
                w.setProperty("a%d" % (i + 1), card["answers"][i] if i < n else "")
            self.paint_answers(False)
        elif kind == "history":
            w.setProperty("year", str(card.get("year") or ""))
            w.setProperty("day", card.get("day", ""))
            w.setProperty("text", card["text"])
            w.setProperty("tbig", "true" if len(card["text"]) <= 150 else "")
            w.setProperty("img", card.get("image") or "")
            w.setProperty("ititle", card.get("title") or "")
        elif kind == "meme":
            w.setProperty("img", card["image"])
        else:
            w.setProperty("ptitle", card["title"])
            w.setProperty("ptext", card["text"])
        w.setProperty("card", kind)
        self.hint()
        self.log("card: %s" % (card.get("name") or card.get("q") or card.get("text") or card.get("title", ""))[:80])

    def paint_answers(self, reveal):
        w, card = self.win, self.card
        letters = "ABCD" if len(card["answers"]) > 2 else "  "
        for i, a in enumerate(card["answers"]):
            right = i == card["correct"]
            if not reveal:
                colour, ink = TILE, INK
            else:
                colour, ink = (TILE_RIGHT, INK) if right else (TILE_WRONG, INK_DIM)
            w.setProperty("c%d" % (i + 1), colour)
            label = "[COLOR %s]%s[/COLOR]" % (ink, a)
            w.setProperty("a%d" % (i + 1), label)
            w.setProperty("l%d" % (i + 1), letters[i].strip())
        w.setProperty("reveal", "true" if reveal else "")

    def hint(self):
        k = self.card["kind"] if self.card else ""
        parts = []
        if k == "trivia" and self.phase == "question":
            parts.append("OK shows the answer")
        else:
            parts.append("OK: next")
        if k == "meme":
            parts.append("Menu: never show this meme again")
        parts.append("Back: to the show")
        if self.live:
            parts.append("Up/Down: change channel")
        self.win.setProperty("hint", "   ·   ".join(parts))

    def tick(self, left, paused=False):
        """Called often: the time left in the break (None: not known)."""
        if self.closed:
            return
        now = time.time()
        self.left = left
        self.win.setProperty("chip", "Paused" if paused else
                             ("Back in " + clock(left)) if left is not None else "Ad break")
        if self.card and self.card["kind"] == "trivia":
            if self.phase == "question":
                if now >= self.reveal_at:
                    self.phase = "answer"
                    self.paint_answers(True)
                    self.hint()
                    self.win.setProperty("timer", "")
                    self.bar(0)
                else:
                    total = max(1.0, self.reveal_at - self.started)
                    self.bar((self.reveal_at - now) / total)
                    self.win.setProperty("timer", "Answer in %d" % int(self.reveal_at - now + 0.99))
        if now >= self.due:
            self.next(now)

    def bar(self, fraction):
        try:
            self.win.getControl(BAR).setWidth(max(1, int(BAR_WIDTH * min(1.0, fraction))))
        except (RuntimeError, TypeError):
            pass
