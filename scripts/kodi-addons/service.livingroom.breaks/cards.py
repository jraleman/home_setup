"""The cards shown during ad breaks, and where they come from.

Three kinds, each kept in the add-on's data folder so a break never waits on
the network (the service refreshes them in the background):

  trivia   Open Trivia DB (opentdb.com, free, CC BY-SA 4.0): easy questions
           from family categories, refreshed weekly. A question isn't asked
           again until the whole pool has been.
  history  Wikipedia's "On this day" (the selected events), refreshed daily.
           Wars, crimes, disasters and the like are left out: young kids
           watch.
  meme     The family's meme gallery (a Gatsby site). Only the memes listed
           as kid-safe in memes-allowed.json show; a handful are downloaded
           each day.

When nothing is cached at all (first start without a network), a "pause"
card (stand up and stretch, take a breath...) fills the break.

Nothing here needs Kodi, so it runs on a computer too:

    python3 cards.py trivia|history|memes [folder]

fetches into `folder` (default ./cards-test) and prints what it got.
"""
import hashlib
import html
import json
import os
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "LivingRoomBreaks/1.0 (Kodi add-on on a home TV)"
HERE = os.path.dirname(os.path.abspath(__file__))

# Open Trivia DB categories for a mixed audience with young kids
TRIVIA_CATEGORIES = {
    9: "General knowledge", 11: "Films", 12: "Music", 15: "Video games",
    17: "Science & nature", 22: "Geography", 27: "Animals", 32: "Cartoons",
}
TRIVIA_EVERY = 7 * 86400
TRIVIA_KEEP = 800
TRIVIA_PAUSE = 6          # opentdb.com allows one request every 5 seconds

MEMES_EVERY = 86400
MEMES_PER_DAY = 12        # new pictures downloaded per refresh
MEMES_KEEP = 80           # pictures kept on the Pi

# Words that keep a question or a history event off a family TV.
NOT_FOR_KIDS = re.compile(r"\b(" + "|".join([
    r"war", r"wars", r"warfare", r"battles?", r"kill\w*", r"murder\w*", r"bomb\w*", r"attack\w*",
    r"assault\w*", r"massacre\w*", r"shoot\w*", r"shot", r"guns?", r"gunm\w*", r"terror\w*",
    r"dead", r"death\w*", r"died", r"dies", r"dying", r"execut\w*", r"genocide", r"holocaust",
    r"nazi\w*", r"hitler", r"slave\w*", r"slavery", r"rape\w*", r"sex\w*", r"abus\w*", r"riots?",
    r"invasion", r"invad\w*", r"troops", r"army", r"armies", r"military", r"soldiers?", r"navy",
    r"naval", r"weapons?", r"nuclear", r"crash\w*", r"disasters?", r"earthquakes?", r"hurricanes?",
    r"tsunamis?", r"floods?", r"explo\w*", r"hijack\w*", r"hostages?", r"kidnap\w*", r"prison\w*",
    r"jail\w*", r"arrest\w*", r"police", r"raids?", r"coup", r"assassin\w*", r"annihilat\w*",
    r"ambush\w*", r"sieges?", r"conflicts?", r"crusades?", r"persecut\w*", r"tortur\w*",
    r"immolat\w*", r"suicid\w*", r"drugs?", r"alcohol\w*", r"beer", r"wine", r"vodka", r"whisk\w*",
    r"cocaine", r"marijuana", r"cannabis", r"cigar\w*", r"smok\w*", r"drunk", r"epidemic",
    r"pandemic", r"plague", r"famine", r"sank", r"sink\w*", r"sunk", r"wreck\w*", r"victims?",
    r"injur\w*", r"wound\w*", r"casualt\w*", r"fatal\w*", r"perish\w*", r"drown\w*", r"lynch\w*",
    r"racial", r"racis\w*", r"segregat\w*", r"apartheid", r"paramilitary", r"militants?",
    r"rebel\w*", r"insurg\w*", r"revolt\w*", r"uprising", r"occup\w*", r"annex\w*", r"surrender\w*",
    r"conquer\w*", r"spill\w*", r"blood\w*", r"gore", r"horror", r"serial", r"casino\w*",
    r"gambl\w*", r"strip\w*", r"porn\w*", r"nude", r"naked", r"playboy", r"violen\w*", r"fight\w*",
    r"enslav\w*", r"captur\w*", r"hanged", r"behead\w*", r"burned", r"burnt", r"fire", r"fires",
    r"protest\w*", r"scandal\w*", r"abort\w*", r"crim\w*", r"trial", r"sentenced", r"convict\w*",
])+ r")\b", re.I)

# The cards when nothing else is there (no network yet): no data needed.
PAUSES = [
    ("Stand up and stretch", "Reach for the ceiling, then touch your toes. Do it three times."),
    ("Shoulder rolls", "Roll your shoulders backwards five times, then forwards five times."),
    ("Take a breath", "Breathe in for 4, hold for 4, breathe out for 6. Again, twice more."),
    ("Water break", "Grab a glass of water. The show will wait."),
    ("Wiggle!", "Wiggle your fingers, then your toes, then everything at once."),
    ("Look far away", "Find the farthest thing you can see and look at it for 20 seconds."),
    ("High five", "Give someone in the room a high five."),
    ("Balance", "Stand on one foot until the show comes back. Switch feet halfway."),
]


def log_print(msg, warn=False):
    print(("! " if warn else "") + msg)


def get(url, binary=False, timeout=15):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(16 * 1024 * 1024)
    return data if binary else data.decode("utf-8", "replace")


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp, path)


def tidy(text):
    """Text as the TV can show it: no HTML entities, no [ ] (Kodi formatting)."""
    s = html.unescape(str(text or "")).replace("[", "(").replace("]", ")")
    return re.sub(r"\s+", " ", s).strip()


def kid_safe(*texts):
    return not any(NOT_FOR_KIDS.search(t or "") for t in texts)


class Cards:
    """All three kinds, their cache and what has been shown, in `folder`."""

    def __init__(self, folder, log=log_print, gallery=None):
        self.dir = folder
        self.log = log
        self.state_file = os.path.join(folder, "state.json")
        self.state = load(self.state_file, {})
        for k, v in (("asked", {}), ("hidden", []), ("memes_shown", []), ("history_shown", {})):
            self.state.setdefault(k, v)
        allow = load(os.path.join(HERE, "memes-allowed.json"), {})
        self.allowed = allow.get("allowed") or {}
        self.left_out = set(allow.get("left_out") or [])
        self.gallery = (gallery or allow.get("gallery") or "").rstrip("/") + "/"
        self.pause_i = random.randrange(len(PAUSES))

    def path(self, *parts):
        return os.path.join(self.dir, *parts)

    def save_state(self):
        save(self.state_file, self.state)

    # ---------------------------------------------------------------- trivia
    def trivia_stale(self):
        pool = load(self.path("trivia.json"), {})
        fresh = [q for q in pool.get("questions", []) if q["id"] not in self.state["asked"]]
        return time.time() - pool.get("fetched", 0) > TRIVIA_EVERY or len(fresh) < 40

    def refresh_trivia(self, wait=time.sleep):
        pool = load(self.path("trivia.json"), {"questions": []})
        have = {q["id"] for q in pool["questions"]}
        added, failed = 0, []
        for i, (cat, name) in enumerate(TRIVIA_CATEGORIES.items()):
            if i and wait(TRIVIA_PAUSE):      # True: Kodi is closing
                return
            results = None
            amounts = [50, 25, 10]
            tries = 0
            while amounts and tries < 6:
                tries += 1
                try:
                    d = json.loads(get("https://opentdb.com/api.php?amount=%d&category=%d&difficulty=easy"
                                       "&encode=url3986" % (amounts[0], cat)))
                except urllib.error.HTTPError as e:
                    if e.code != 429:
                        self.log("trivia %s: %r" % (name, e), True)
                        break
                    d = {"response_code": 5}
                except Exception as e:
                    self.log("trivia %s: %r" % (name, e), True)
                    break
                code = d.get("response_code")
                if code == 0:
                    results = d["results"]
                    break
                if code == 5:                    # too many requests: wait longer, same amount
                    if wait(TRIVIA_PAUSE * 2):
                        return
                elif code == 1:                  # not that many questions: ask for fewer
                    amounts.pop(0)
                else:
                    break
            if results is None:
                failed.append(name)
            for r in results or []:
                un = urllib.parse.unquote
                q = tidy(un(r["question"]))
                right = tidy(un(r["correct_answer"]))
                wrong = [tidy(un(a)) for a in r["incorrect_answers"]]
                if not kid_safe(q, right, *wrong):
                    continue
                qid = hashlib.sha1(q.encode("utf-8")).hexdigest()[:12]
                if qid in have:
                    continue
                have.add(qid)
                pool["questions"].append({"id": qid, "cat": name, "q": q, "right": right, "wrong": wrong,
                                          "bool": r["type"] == "boolean"})
                added += 1
        pool["questions"] = pool["questions"][-TRIVIA_KEEP:]
        # a category that failed is tried again in an hour, not next week
        pool["fetched"] = time.time() - (TRIVIA_EVERY - 3600 if failed else 0)
        save(self.path("trivia.json"), pool)
        self.log("trivia: %d new questions, %d in all%s" % (
            added, len(pool["questions"]), "; failed: " + ", ".join(failed) if failed else ""))

    def trivia(self):
        pool = load(self.path("trivia.json"), {}).get("questions", [])
        if not pool:
            return None
        asked = self.state["asked"]
        fresh = [q for q in pool if q["id"] not in asked]
        if not fresh:                               # all asked: start again
            asked.clear()
            fresh = pool
        q = random.choice(fresh)
        asked[q["id"]] = int(time.time())
        if len(asked) > 3000:
            for k in sorted(asked, key=asked.get)[:1000]:
                del asked[k]
        self.save_state()
        if q["bool"]:
            answers = ["True", "False"]
        else:
            answers = q["wrong"][:3] + [q["right"]]
            random.shuffle(answers)
        return {"kind": "trivia", "cat": q["cat"], "q": q["q"], "answers": answers,
                "correct": answers.index(q["right"])}

    # --------------------------------------------------------------- history
    def history_file(self, day=None):
        return self.path("history", time.strftime("%m-%d", day or time.localtime()) + ".json")

    def history_stale(self):
        return not os.path.exists(self.history_file())

    def refresh_history(self, day=None):
        day = day or time.localtime()
        url = "https://api.wikimedia.org/feed/v1/wikipedia/en/onthisday/selected/%s" % time.strftime("%m/%d", day)
        d = json.loads(get(url))
        events, kept = d.get("selected") or [], []
        seen = set()
        for e in events:
            text = tidy(e.get("text"))
            pages = e.get("pages") or []
            if not text or text in seen or not kid_safe(text, *[p.get("description", "") for p in pages[:1]]):
                continue
            seen.add(text)
            card = {"year": e.get("year"), "text": text, "image": None, "title": ""}
            for p in pages:
                thumb = p.get("thumbnail") or {}
                if thumb.get("source"):
                    card["title"] = tidy((p.get("titles") or {}).get("normalized") or p.get("title", ""))
                    card["image"] = self.history_image(p)
                    break
            kept.append(card)
        save(self.history_file(day), {"events": kept})
        for f in os.listdir(self.path("history")):     # only today's list is kept
            if f.endswith(".json") and f != os.path.basename(self.history_file(day)):
                os.remove(self.path("history", f))
        self.log("history %s: %d of %d events kept" % (time.strftime("%m-%d", day), len(kept), len(events)))

    def history_image(self, page):
        """A picture of the event's page, about 960 wide, saved locally (path) or None."""
        thumb, orig = page.get("thumbnail") or {}, page.get("originalimage") or {}
        src = thumb.get("source", "")
        if orig.get("source") and orig.get("width", 9999) <= 1280 and not orig["source"].lower().split("?")[0].endswith(".svg"):
            src = orig["source"]
        elif "px-" in src:
            src = re.sub(r"/\d+px-", "/960px-", src)
        ext = os.path.splitext(urllib.parse.urlparse(src).path)[1].lower()
        if ext not in (".jpg", ".jpeg", ".png", ".gif", ".webp"):
            ext = ".png" if ext == ".svg" else ".jpg"     # svg thumbnails come as png
        name = hashlib.sha1(src.encode("utf-8")).hexdigest()[:16] + ext
        dest = self.path("history", "img", name)
        if not os.path.exists(dest):
            try:
                data = get(src, binary=True)
            except Exception:
                try:
                    data = get(thumb["source"], binary=True)
                except Exception as e:
                    self.log("history picture: %r" % e, True)
                    return None
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, "wb") as f:
                f.write(data)
        self.prune(self.path("history", "img"), 60)
        return dest

    def history(self):
        events = load(self.history_file(), {}).get("events", [])
        if not events:
            return None
        today = time.strftime("%m-%d")
        shown = self.state["history_shown"]
        if today not in shown:
            shown.clear()
            shown[today] = 0
        e = events[shown[today] % len(events)]
        shown[today] += 1
        self.save_state()
        return dict(e, kind="history", day=time.strftime("%B %-d"))

    # ----------------------------------------------------------------- memes
    def memes_stale(self):
        return time.time() - load(self.path("memes.json"), {}).get("fetched", 0) > MEMES_EVERY

    def refresh_memes(self):
        """Read the gallery's list of pictures, then download a few allowed ones."""
        base = self.gallery
        page = json.loads(get(base + "page-data/index/page-data.json"))
        nodes = []
        for h in page.get("staticQueryHashes", []):
            d = json.loads(get(base + "page-data/sq/d/%s.json" % h))
            nodes += (((d.get("data") or {}).get("allFile") or {}).get("nodes")) or []
        found, new = {}, 0
        for n in nodes:
            fluid = ((n.get("childImageSharp") or {}).get("fluid")) or {}
            m = re.search(r"/static/([0-9a-f]{32})/", fluid.get("src", ""))
            if not m:
                continue
            key = m.group(1)
            if key in self.allowed:
                sizes = [(int(w), u) for u, w in re.findall(r"(\S+) (\d+)w", fluid.get("srcSet", ""))]
                sizes = [s for s in sizes if s[0] <= 1000] or sizes
                url = max(sizes)[1] if sizes else fluid["src"]
                found[key] = urllib.parse.urljoin(base, url)
            elif key not in self.left_out:
                new += 1
        index = {"fetched": time.time(), "memes": found}
        save(self.path("memes.json"), index)
        if new:
            self.log("memes: %d new in the gallery, not shown until someone adds them to "
                     "memes-allowed.json" % new)
        hidden = set(self.state["hidden"])
        missing = [k for k in found if k not in hidden and not self.meme_file(k)]
        random.shuffle(missing)
        got = 0
        for key in missing[:MEMES_PER_DAY]:
            url = found[key]
            ext = os.path.splitext(urllib.parse.urlparse(url).path)[1].lower() or ".png"
            try:
                data = get(url, binary=True)
            except Exception as e:
                self.log("meme %s: %r" % (self.allowed.get(key), e), True)
                continue
            os.makedirs(self.path("memes"), exist_ok=True)
            with open(self.path("memes", key + ext), "wb") as f:
                f.write(data)
            got += 1
        self.prune(self.path("memes"), MEMES_KEEP)
        self.log("memes: %d allowed in the gallery, %d downloaded now" % (len(found), got))

    def meme_file(self, key):
        folder = self.path("memes")
        for ext in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
            p = os.path.join(folder, key + ext)
            if os.path.exists(p):
                return p
        return None

    def meme(self):
        folder = self.path("memes")
        if not os.path.isdir(folder):
            return None
        hidden, shown = set(self.state["hidden"]), self.state["memes_shown"]
        files = {os.path.splitext(f)[0]: os.path.join(folder, f) for f in os.listdir(folder)
                 if not f.endswith(".tmp")}
        keys = [k for k in files if k in self.allowed and k not in hidden]
        if not keys:
            return None
        fresh = [k for k in keys if k not in shown] or keys
        key = random.choice(fresh)
        shown.append(key)
        del shown[:-max(1, len(keys) - 1)]
        self.save_state()
        return {"kind": "meme", "key": key, "name": self.allowed.get(key, ""), "image": files[key]}

    def hide_meme(self, key):
        if key and key not in self.state["hidden"]:
            self.state["hidden"].append(key)
            self.save_state()
            p = self.meme_file(key)
            if p:
                os.remove(p)

    # ----------------------------------------------------------------- pause
    def pause(self):
        self.pause_i = (self.pause_i + 1) % len(PAUSES)
        title, text = PAUSES[self.pause_i]
        return {"kind": "pause", "title": title, "text": text}

    # ---------------------------------------------------------------- shared
    def prune(self, folder, keep):
        try:
            files = [os.path.join(folder, f) for f in os.listdir(folder)]
        except OSError:
            return
        files.sort(key=os.path.getmtime)
        for f in files[:-keep]:
            os.remove(f)

    def refresh(self, kinds, wait=time.sleep, force=False):
        """Bring the stale kinds up to date. Errors are logged, never raised."""
        for kind in kinds:
            stale = force or getattr(self, kind + "_stale")()
            if not stale:
                continue
            try:
                getattr(self, "refresh_" + kind)(**({"wait": wait} if kind == "trivia" else {}))
            except Exception as e:
                self.log("%s: couldn't refresh: %r" % (kind, e), True)


PICK = {"memes": "meme"}      # refresh_memes fills what meme() picks from

if __name__ == "__main__":
    import sys
    kind = sys.argv[1] if len(sys.argv) > 1 else "trivia"
    c = Cards(os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else "cards-test"))
    c.refresh([kind], force=True)
    for _ in range(3):
        print(json.dumps(getattr(c, PICK.get(kind, kind))(), ensure_ascii=False, indent=1))
