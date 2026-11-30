"""Free local events in Tempe, from the places that publish them.

No Kodi imports here, so it runs on a computer too:

    python3 events.py            # prints the next two weeks' events

Sources (both in Tempe, so well inside 10 miles of home):

- Tempe Public Library: its event calendar (Communico) answers JSON at
  /eeventcaldata. Library events are free.
- Downtown Tempe: the cards on downtowntempe.com/events (no feed, so the page
  is read). Bar specials and happy hours are left out, as are listings with no
  date (ongoing promotions).

The City of Tempe's own calendar (tempe.gov) refuses automated requests (403),
so it isn't used.
"""
import hashlib
import html
import json
import os
import re
import time
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote, urljoin
from urllib.request import Request, urlopen

DAYS = 14                 # how far ahead to look
MAX_ITEMS = 30            # a row longer than this is hard to scroll with a remote
# Per source, so the library's many weekly programmes don't push the big
# Downtown events (parades, festivals) off the end of the row.
MAX_PER_SOURCE = {"library": 20, "downtown": 10}
CACHE_HOURS = 3
TIMEOUT = 10
UA = "Mozilla/5.0 (X11; Linux aarch64) Kodi LocalEvents/1.0"
# The sites give Tempe's local times. Arizona has no daylight saving, so it's
# always UTC-7, whatever time zone the Pi itself is set to.
TEMPE = timezone(timedelta(hours=-7), "MST")

LIBRARY = "https://tempepubliclibrary.libnet.info"
DOWNTOWN = "https://www.downtowntempe.com"

# Downtown Tempe lists bar deals next to real events. Leave these out.
SKIP_CATEGORIES = {"specials and happy hours"}
SKIP_WORDS = ("happy hour", "dining", "upcoming shows")


def fetch(url, timeout=TIMEOUT):
    with urlopen(Request(url, headers={"User-Agent": UA}), timeout=timeout) as r:
        return r.read()


def text(s):
    """HTML fragment -> plain text."""
    s = re.sub(r"(?i)<br\s*/?>|</p>|</li>", "\n", s or "")
    s = html.unescape(re.sub(r"<[^>]+>", "", s))
    return re.sub(r"[ \t\xa0]+", " ", re.sub(r"\n\s*\n+", "\n\n", s)).strip()


# --- Tempe Public Library ----------------------------------------------------

def library_events(start, days):
    req = json.dumps({"private": False, "date": start.isoformat(), "days": days,
                      "locations": [], "ages": [], "types": []})
    url = "%s/eeventcaldata?event_type=0&req=%s" % (LIBRARY, quote(req))
    out = []
    for e in json.loads(fetch(url)):
        if e.get("private_event") == "1" or e.get("event_type") == "ONLINE":
            continue
        try:
            begin = datetime.strptime(e["raw_start_time"], "%Y-%m-%d %H:%M:%S")
            end = datetime.strptime(e.get("raw_end_time") or e["raw_start_time"], "%Y-%m-%d %H:%M:%S")
        except (KeyError, ValueError):
            continue
        place = e.get("venue_name") or e.get("location") or "Tempe Public Library"
        room = e.get("venue_room") or ""
        out.append({
            "id": "lib-%s" % e.get("id"),
            "source": "Tempe Public Library",
            "title": html.unescape(e.get("title") or "").strip(),
            "start": begin.isoformat(), "end": end.isoformat(),
            "time": re.sub(r":00(?=[ap]m)", "", e.get("time_string") or "").replace(" - ", "–"),
            "venue": "%s%s" % (place, ", %s" % room if room else ""),
            "ages": e.get("ages") or "",
            "tags": e.get("tagsArray") or [],
            "summary": text(e.get("description")),
            "details": text(e.get("long_description")) or text(e.get("description")),
            "image": "%s/images/events/tempepubliclibrary/%s" % (LIBRARY, quote(e["image"])) if e.get("image") else "",
            "url": e.get("url") or "",
            "free": True,
        })
    return out


# --- Downtown Tempe ----------------------------------------------------------

MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}


def _card_field(card, name):
    m = re.search(r'class="evcard-%s">(.*?)</div>' % name, card, re.S)
    return text(m.group(1)) if m else ""


def _clock(s):
    """'5:30pm' -> (17, 30); None if it isn't a time."""
    m = re.match(r"\s*(\d{1,2})(?::(\d\d))?\s*([ap])\.?m", s or "", re.I)
    if not m:
        return None
    h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "p" else 0)
    return h, int(m.group(2) or 0)


def downtown_events(start, days):
    page = fetch("%s/events?d=next30" % DOWNTOWN).decode("utf-8", "replace")
    out = []
    for href, card in re.findall(r'<a class="evcard" href="([^"]+)">(.*?)</a>', page, re.S):
        title = _card_field(card, "content-headline")
        cats = [c.strip() for c in _card_field(card, "content-subhead").split("•") if c.strip()]
        if not title or SKIP_CATEGORIES & {c.lower() for c in cats}:
            continue
        if any(w in title.lower() for w in SKIP_WORDS):
            continue
        month = MONTHS.get(_card_field(card, "date-month")[:3].lower())
        day = _card_field(card, "date-day")
        if not month or not day.isdigit():
            continue                                  # no date: an ongoing listing
        d = date(start.year, month, int(day))
        if d < start - timedelta(days=60):            # December -> January
            d = date(start.year + 1, month, int(day))
        hours = _card_field(card, "content-time")
        parts = [p.strip() for p in re.split(r"\s+-\s+", hours, maxsplit=1)]
        t0 = _clock(parts[0]) if parts else None
        t1 = _clock(parts[1]) if len(parts) > 1 else None
        begin = datetime(d.year, d.month, d.day, *(t0 or (0, 0)))
        if t1:
            end = datetime(d.year, d.month, d.day, *t1)
        else:                                         # no end time, or all day
            end = begin + timedelta(hours=2 if t0 else 24)
        if end <= begin:                              # past midnight
            end += timedelta(days=1)
        img = re.search(r'data-src="([^"]+)"', card)
        url = urljoin(DOWNTOWN, href)
        out.append({
            "id": "dt-%s-%s" % (href.rsplit("/", 1)[-1], d.isoformat()),
            "source": "Downtown Tempe",
            "title": title,
            "start": begin.isoformat(), "end": end.isoformat(),
            "time": hours.replace(" - ", "–") if t0 else "",
            "venue": _card_field(card, "content-venue"),
            "ages": "",
            "tags": [c for c in cats if c != "ASU"],
            "summary": "",
            "details": "",
            "image": img.group(1) if img else "",
            "url": url,
            "free": None,                             # the site doesn't say
        })
    end = start + timedelta(days=days)
    return [e for e in out if e["start"][:10] < end.isoformat()]


def downtown_details(url):
    """The description from an event's own page: its text paragraphs."""
    page = fetch(url).decode("utf-8", "replace")
    page = re.sub(r"(?s)<script.*?</script>|<style.*?</style>", "", page)
    paras = [text(p) for p in re.findall(r"(?s)<p(?:\s[^>]*)?>(.*?)</p>", page)]
    paras = [p for p in paras if len(p) > 40 and "get on the list" not in p.lower()]
    return "\n\n".join(paras[:5])


# --- All together ------------------------------------------------------------

SOURCES = (("library", library_events), ("downtown", downtown_events))


def collect(now=None, days=DAYS):
    """Upcoming events from every source, soonest first, one per title.

    Recurring events (a weekly storytime, a Sunday market) show once, at the
    next date; the later dates go in `also`. A source that fails is skipped
    and named in the result's `errors`.
    """
    now = now or datetime.now(TEMPE).replace(tzinfo=None)
    out, errors = [], []
    for name, get in SOURCES:
        try:
            found = get(now.date(), days)
        except Exception as exc:  # network down, page changed...
            errors.append("%s: %s" % (name, exc))
            continue
        found = sorted((e for e in found if e["end"] > now.isoformat()), key=lambda e: e["start"])
        by_title, mine = {}, []
        for e in found:
            key = re.sub(r"\W+", " ", e["title"].lower()).strip()
            if key in by_title:
                by_title[key]["also"].append(e["start"])
                continue
            e["also"] = []
            by_title[key] = e
            mine.append(e)
        out.extend(mine[:MAX_PER_SOURCE.get(name, MAX_ITEMS)])
    out.sort(key=lambda e: e["start"])
    return {"fetched": time.time(), "events": out[:MAX_ITEMS], "errors": errors}


def cached(folder, max_age=CACHE_HOURS * 3600):
    """collect(), at most once every few hours; the last good copy if offline."""
    path = os.path.join(folder, "events.json")
    try:
        with open(path) as f:
            old = json.load(f)
    except (OSError, ValueError):
        old = None
    if old and time.time() - old.get("fetched", 0) < max_age:
        return old
    new = collect()
    if not new["events"] and old:
        # Offline: keep showing the old list, and try again in 15 minutes
        # rather than each time Home opens (each try can take 20 seconds).
        old["errors"] = new["errors"]
        old["fetched"] = time.time() - max_age + 15 * 60
        new = old
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(new, f)
    os.replace(tmp, path)
    return new


def image_file(url, folder):
    """Download an event picture once; its local path, or '' on failure."""
    if not url:
        return ""
    ext = os.path.splitext(url.split("?")[0])[1].lower()
    path = os.path.join(folder, hashlib.md5(url.encode()).hexdigest() + (ext if ext in (".jpg", ".jpeg", ".png", ".webp") else ".img"))
    if not os.path.exists(path):
        try:
            data = fetch(url)
        except Exception:
            return ""
        os.makedirs(folder, exist_ok=True)
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.replace(path + ".tmp", path)
    return path


if __name__ == "__main__":
    result = collect()
    for e in result["events"]:
        when = datetime.fromisoformat(e["start"]).strftime("%a %b %d %H:%M")
        more = " (+%d more dates)" % len(e["also"]) if e["also"] else ""
        print("%s  %-22s %s%s" % (when, e["source"], e["title"], more))
    for err in result["errors"]:
        print("error:", err)
