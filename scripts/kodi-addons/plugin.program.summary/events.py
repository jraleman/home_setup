"""This week near Tempe: culture, art, music, LGBTQ+, tech and gaming events.

Picked for people in their 20s and 30s, creatives, without kids. No Kodi
imports here, so it runs on a computer too:

    python3 events.py            # prints the summary and the week, as on the TV

Sources (all without API keys; within 10 miles of Tempe):

- Eventbrite: its search pages (one per interest) carry the results as JSON
  (window.__SERVER_DATA__), with times, tags and the venue's coordinates.
- Meetup: its search page, limited to 10 miles, carries the results as JSON
  (__NEXT_DATA__); online-only events are skipped.
- Crescent Ballroom, Valley Bar (Phoenix) and Marquee Theatre (Tempe): their
  show listings, made by TicketWeb's WordPress plugin (tw-* classes).
- Downtown Tempe: the cards on downtowntempe.com/events; arts, music and
  culture only.
- Tempe Public Library: its calendar's JSON; programmes for adults only.

The City of Tempe's own calendar (tempe.gov) refuses automated requests (403).
"""
import html
import json
import math
import os
import re
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote, urlencode, urljoin
from urllib.request import Request, urlopen

DAYS = 7                  # "this week": today and the next six days
CACHE_HOURS = 3
TIMEOUT = 15
PER_DAY = 14              # at most this many a day in the week's list, best first
UA = "Mozilla/5.0 (X11; Linux aarch64; rv:140.0) Gecko/20100101 Firefox/140.0"
# The sites give local times. Arizona has no daylight saving, so it's always
# UTC-7, whatever time zone the Pi itself is set to.
TEMPE = timezone(timedelta(hours=-7), "MST")
CENTRE = (33.4255, -111.9400)           # Tempe: Mill Avenue and ASU
RADIUS_MILES = 10
FORMAT = 2                # of the saved week (events.json); another one is fetched again

EVENTBRITE_SEARCHES = ("lgbtq", "art", "music", "comedy", "tech", "gaming", "film")
MEETUP_SEARCHES = ("tech", "games", "lgbtq", "art", "music")
TICKETWEB_VENUES = (
    ("Crescent Ballroom", "Phoenix", "https://www.crescentphx.com/"),
    ("Valley Bar", "Phoenix", "https://www.valleybarphx.com/"),
    ("Marquee Theatre", "Tempe", "https://www.marqueetheatreaz.com/"),
)
LIBRARY = "https://tempepubliclibrary.libnet.info"
DOWNTOWN = "https://www.downtowntempe.com"

# What each interest looks like in a title, tags or description (whole words).
INTERESTS = (                            # in this order when counting: an event counts once
    ("lgbtq", r"lgbt\w*|queer|drag|pride|gay|lesbian|sapphic|trans(gender)?"),
    ("gaming", r"games?|gaming|gamers?|board ?games?|d&d|dungeons|magic the gathering|mtg|esports|igda|trivia|bingo"),
    ("tech", r"tech\w*|ai|a\.i\.|developers?|coding|code|software|data|owasp|security|startups?|hack\w*|programming|javascript|python|robot\w*|maker ?space"),
    ("comedy", r"comedy|comedians?|improv|stand-?up|open mic"),
    ("art", r"art|arts|artists?|gallery|galleries|exhibit\w*|museum|paint\w*|craft\w*|film|films|cinema|movie|theat(re|er)|poetry|dance|photography|design|zine|comics?|book club|writers?|culture|cultural|performance"),
    ("music", r"music|musical|concerts?|live|dj|djs|band|jazz|tour|orchestra|symphony|karaoke|hip-?hop|rock|punk|indie|electronic|edm|techno|house|songwriters?|vinyl"),
)
PLURAL = {"lgbtq": "LGBTQ+ events", "gaming": "game nights", "tech": "tech meetups",
          "comedy": "comedy shows", "art": "art events", "music": "concerts"}
SINGULAR = {"lgbtq": "LGBTQ+ event", "gaming": "game night", "tech": "tech meetup",
            "comedy": "comedy show", "art": "art event", "music": "concert"}
SHORT = {"lgbtq": "LGBTQ+", "gaming": "gaming", "tech": "tech", "comedy": "comedy", "art": "art", "music": "music"}
# Not for this crowd.
SKIP = re.compile(r"\b(kids?|toddlers?|bab(y|ies)|family|families|children|child|storytimes?|teens?|tweens?|"
                  r"preschool\w*|homeschool\w*|seniors?|[4-6]0s|strip(per)?s?|buffboyzz|singles mixer|"
                  r"happy hour|dining|church|worship|webinar|real estate|investors?|"
                  r"soccer|pickleball|volleyball|basketball|softball|golf|yoga|fitness|workout|bootcamp|run club|"
                  r"careers?|expo|wealth|financ\w*|food safety|exam|business network\w*|sales|mlm)\b", re.I)
SKIP_DOWNTOWN = {"specials and happy hours"}


def now_in_tempe():
    return datetime.now(TEMPE).replace(tzinfo=None)


def fetch(url, timeout=TIMEOUT):
    req = Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"})
    with urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def text(s):
    """HTML fragment -> plain text on one line."""
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    return re.sub(r"\s+", " ", s).strip()


def miles(lat, lon):
    la1, lo1, la2, lo2 = map(math.radians, (CENTRE[0], CENTRE[1], float(lat), float(lon)))
    a = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 3958.8 * 2 * math.asin(math.sqrt(a))


def clock(s):
    """'5:30pm', '8:00 PM', '20:00' -> (17, 30); None if it isn't a time."""
    m = re.search(r"(\d{1,2})(?::(\d\d))?\s*([ap])\.?m", s or "", re.I)
    if m:
        return int(m.group(1)) % 12 + (12 if m.group(3).lower() == "p" else 0), int(m.group(2) or 0)
    m = re.fullmatch(r"\s*(\d{1,2}):(\d\d)(?::\d\d)?\s*", s or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


MONTHS = {m: i for i, m in enumerate(
    ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"), 1)}


def month_day(s, today):
    """'Sun, Nov 29', 'Thu Dec 03' or 'Dec 9' -> a date this year or next."""
    for m in re.finditer(r"([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2})\b", s or ""):
        if m.group(1).lower() in MONTHS:
            d = date(today.year, MONTHS[m.group(1).lower()], int(m.group(2)))
            return d if d >= today - timedelta(days=60) else date(today.year + 1, d.month, d.day)
    return None


CITY = r"(phoenix|tempe|mesa|scottsdale|chandler|gilbert|glendale)"
WEEKDAY = r"(mon|tues?|wed(nes)?|thu(rs)?|fri|sat(ur)?|sun)(day)?"


def tidy(title):
    """(title, free?) without the promoters' extras."""
    t = text(title)
    free = bool(re.match(r"\s*free\b", t, re.I))
    t = re.sub(r"^\s*free\s*(tickets?|entry|admission|event)?\s*[:!\-–]\s*", "", t, flags=re.I)
    t = re.sub(r"\s*[\(\[]\s*%s(,\s*az)?\s*[\)\]]" % CITY, "", t, flags=re.I)          # (Phoenix, AZ)
    t = re.sub(r"\s*[-–|@]\s*%s\s*,?\s*(az|arizona)?\s*$" % CITY, "", t, flags=re.I)     # - PHOENIX,AZ
    t = re.sub(r"\s*[-–|,]?\s*%s,?\s*\d{1,2}/\d{1,2}(/\d{2,4})?\s*$" % WEEKDAY, "", t, flags=re.I)  # SUNDAY 11/29
    t = re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F]+", "", t).strip(" -–|:!")
    if t.isupper() and len(t) > 3:
        t = t.title()
    return re.sub(r"\s{2,}", " ", t), free


def event(source, title, start, venue, url, end=None, tags=(), summary="", free=None,
          organizer="", popularity=0, recurring=False):
    title, said_free = tidy(title)
    return {"source": source, "title": title, "start": start.isoformat(),
            "end": (end or start + timedelta(hours=2)).isoformat(), "venue": venue, "url": url,
            "tags": [t for t in tags if t], "summary": text(summary)[:300], "free": free or said_free or None,
            "organizer": organizer, "popularity": popularity, "recurring": recurring}


# --- Eventbrite --------------------------------------------------------------

def eventbrite(keyword, start, days):
    qs = urlencode({"start_date": start.isoformat(), "end_date": (start + timedelta(days=days - 1)).isoformat()})
    page = fetch("https://www.eventbrite.com/d/az--tempe/%s/?%s" % (quote(keyword), qs))
    m = re.search(r"window\.__SERVER_DATA__\s*=\s*(\{.*?\});\s*\n", page, re.S)
    data = json.loads(m.group(1)) if m else {}
    out = []
    for e in data.get("search_data", {}).get("events", {}).get("results", []):
        venue = e.get("primary_venue") or {}
        addr = venue.get("address") or {}
        if e.get("is_online_event") or e.get("is_cancelled") or not addr.get("latitude"):
            continue
        if miles(addr["latitude"], addr["longitude"]) > RADIUS_MILES:
            continue
        t0, t1 = clock(e.get("start_time")), clock(e.get("end_time"))
        try:
            h, mi = t0 or (0, 0)
            begin = datetime.fromisoformat(e["start_date"]).replace(hour=h, minute=mi)
            end = datetime.fromisoformat(e.get("end_date") or e["start_date"]).replace(hour=t1[0], minute=t1[1]) if t1 else None
        except (KeyError, ValueError):
            continue
        name = e.get("name", "")
        place = ", ".join(x for x in (venue.get("name"), addr.get("city")) if x)
        out.append(event("Eventbrite", name, begin, place, e.get("url", ""), end,
                         [t.get("display_name", "") for t in e.get("tags", [])],
                         e.get("summary", ""), None,
                         e.get("primary_organizer_id", ""), recurring=bool(e.get("series_id"))))
    return out


# --- Meetup ------------------------------------------------------------------

def meetup(keyword, start, days):
    qs = urlencode({"location": "us--az--Tempe", "source": "EVENTS", "keywords": keyword, "distance": "tenMiles"})
    page = fetch("https://www.meetup.com/find/?" + qs)
    m = re.search(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', page, re.S)
    state = json.loads(m.group(1))["props"]["pageProps"].get("__APOLLO_STATE__", {}) if m else {}
    out = []
    for key, e in state.items():
        if not key.startswith("Event:") or not e.get("title") or e.get("eventType") == "ONLINE":
            continue
        try:
            begin = datetime.fromisoformat(e["dateTime"]).astimezone(TEMPE).replace(tzinfo=None)
        except (KeyError, ValueError):
            continue
        group = state.get((e.get("group") or {}).get("__ref", ""), {})
        venue = e.get("venue") or {}
        place = ", ".join(x for x in (venue.get("name"), venue.get("city")) if x and x.lower() != "online event")
        rsvps = (e.get("rsvps") or {}).get("totalCount") or 0
        out.append(event("Meetup", e["title"], begin, place or group.get("name", ""), e.get("eventUrl", ""),
                         tags=[group.get("name", "")], summary=e.get("description", ""),
                         free=e.get("feeSettings") is None, organizer=group.get("name", ""),
                         popularity=rsvps, recurring=bool(e.get("series"))))
    return out


# --- Music venues (TicketWeb's WordPress plugin) -----------------------------

def ticketweb(name, city, url, start, days):
    page = re.sub(r"(?s)<script.*?</script>|<style.*?</style>", "", fetch(url))
    cuts = [m.start() for m in re.finditer(r'<div class="(?:flexmedia flexmedia--artistevents|tw-section)\b', page)]
    out = []
    for a, b in zip(cuts, cuts[1:] + [len(page)]):
        block = page[a:b]
        title = (re.search(r'class="artisteventsname"[^>]*>(.*?)</div>', block, re.S)
                 or re.search(r'class="tw-name"[^>]*>(.*?)</div>', block, re.S))
        day = re.search(r'class="tw-event-date"[^>]*>(.*?)</span>', block, re.S)
        at = re.search(r'class="tw-event-time"[^>]*>(.*?)</span>', block, re.S)
        d = month_day(text(day.group(1)), start) if day else None
        if not (title and d):
            continue
        t = clock(text(at.group(1))) if at else None
        link = re.search(r'href="([^"]+/(?:tm-event|event)/[^"]+)"', block)
        presenter = re.search(r'class="tw-name-presenting"[^>]*>(.*?)</div>', block, re.S)
        presenter = text(presenter.group(1)) if presenter else ""
        out.append(event(name, title.group(1),
                         datetime(d.year, d.month, d.day, *(t or (20, 0))), "%s, %s" % (name, city),
                         link.group(1) if link else url, tags=["live music"],
                         free=True if "free" in presenter.lower() else None))
    return out


# --- Downtown Tempe ----------------------------------------------------------

def _card(card, field):
    m = re.search(r'class="evcard-%s">(.*?)</div>' % field, card, re.S)
    return text(m.group(1)) if m else ""


def downtown(start, days):
    page = fetch("%s/events?d=next30" % DOWNTOWN)
    out = []
    cards = re.findall(r'<a class="evcard" href="([^"]+)">(.*?)</a>', page, re.S)
    seen = Counter(_card(c, "content-headline").lower() for _, c in cards)
    for href, card in cards:
        title = _card(card, "content-headline")
        cats = [c.strip() for c in _card(card, "content-subhead").split("•") if c.strip()]
        d = month_day("%s %s" % (_card(card, "date-month"), _card(card, "date-day")), start)
        if not title or not d or SKIP_DOWNTOWN & {c.lower() for c in cats}:
            continue
        hours = [p.strip() for p in re.split(r"\s+-\s+", _card(card, "content-time"), maxsplit=1)]
        t0 = clock(hours[0]) if hours else None
        t1 = clock(hours[1]) if len(hours) > 1 else None
        begin = datetime(d.year, d.month, d.day, *(t0 or (0, 0)))
        end = datetime(d.year, d.month, d.day, *t1) if t1 else None
        if end and end <= begin:
            end += timedelta(days=1)
        venue = _card(card, "content-venue")
        out.append(event("Downtown Tempe", title, begin, "%s, Tempe" % venue if venue else "Downtown Tempe",
                         urljoin(DOWNTOWN, href), end, cats, recurring=seen[title.lower()] > 1))
    return out


# --- Tempe Public Library ----------------------------------------------------

def library(start, days):
    req = json.dumps({"private": False, "date": start.isoformat(), "days": days,
                      "locations": [], "ages": [], "types": []})
    out = []
    for e in json.loads(fetch("%s/eeventcaldata?event_type=0&req=%s" % (LIBRARY, quote(req)))):
        if "Adults" not in (e.get("ages") or "") or e.get("private_event") == "1" or e.get("event_type") == "ONLINE":
            continue
        try:
            # not strptime: in Kodi's Python it fails in threads ("'NoneType' object is not callable")
            begin = datetime.fromisoformat(e["raw_start_time"])
            end = datetime.fromisoformat(e.get("raw_end_time") or e["raw_start_time"])
        except (KeyError, ValueError):
            continue
        out.append(event("Tempe Public Library", e.get("title", ""), begin, "Tempe Public Library",
                         e.get("url", ""), end, e.get("tagsArray") or [], e.get("description", ""), True,
                         recurring=(e.get("series_starts") or "")[:10] not in ("", e["raw_start_time"][:10])))
    return out


# --- All together ------------------------------------------------------------

def hay(e):
    return " ".join([e["title"], " ".join(e["tags"])]).lower()


def interests(e):
    """The interests an event matches, in INTERESTS order (title and tags only:
    descriptions mention too much)."""
    hay_ = hay(e)
    return [name for name, words in INTERESTS if re.search(r"\b(%s)\b" % words, hay_)]


def score(e):
    """How much this crowd would want it: interests, then a few nudges."""
    s = 2 * len(e["interests"])
    s += 2 if e["source"] in {v[0] for v in TICKETWEB_VENUES} else 0      # real concerts
    s += 2 if e["source"] == "Downtown Tempe" else 0                       # community events
    s += 2 if re.search(r"\bfest(ival)?s?\b|festival or fair|parade|art walk|first friday|market", hay(e)) else 0
    s += min(e["popularity"], 60) / 20                                     # Meetup RSVPs
    s += 0.5 if e["free"] else 0
    s -= 2 if e["recurring"] else 0
    return s


def stem(title):
    """The same show posted for several cities ('… Phoenix', '… Tempe') reads the same."""
    t = re.sub(r"\b(phoenix|tempe|mesa|scottsdale|chandler|gilbert|glendale|az|arizona)\b", " ", title.lower())
    return re.sub(r"\W+", " ", t).strip()[:40]


def collect(now=None, days=DAYS):
    now = now or now_in_tempe()
    start = now.date()
    jobs = [("eventbrite " + k, eventbrite, (k, start, days)) for k in EVENTBRITE_SEARCHES]
    jobs += [("meetup " + k, meetup, (k, start, days)) for k in MEETUP_SEARCHES]
    jobs += [(v[0], ticketweb, v + (start, days)) for v in TICKETWEB_VENUES]
    jobs += [("downtown tempe", downtown, (start, days)), ("library", library, (start, days))]
    found, errors = [], []
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [(name, pool.submit(fn, *args)) for name, fn, args in jobs]
        for name, fut in futures:
            try:
                found.extend(fut.result())
            except Exception as exc:  # network down, page changed...
                errors.append("%s: %s" % (name, exc))

    last = (start + timedelta(days=days)).isoformat()
    kept, seen, per_organizer = [], {}, Counter()
    for e in sorted(found, key=lambda e: (e["start"], -len(e["tags"]))):
        if not (now.isoformat() < e["end"] and e["start"] < last):
            continue
        if SKIP.search(e["title"] + " " + " ".join(e["tags"])):
            continue
        e["interests"] = interests(e)
        if not e["interests"]:
            continue
        key = (stem(e["title"]), e["start"][:10])
        if key in seen:
            # The same event from two places (the library also posts on Meetup):
            # keep the first, with what the other one knows.
            first = seen[key]
            first["recurring"] = first["recurring"] or e["recurring"]
            first["free"] = first["free"] or e["free"]
            first["popularity"] = max(first["popularity"], e["popularity"])
            continue
        if e["organizer"] and per_organizer[e["organizer"]] >= 3:
            continue
        seen[key] = e
        if e["organizer"]:
            per_organizer[e["organizer"]] += 1
        kept.append(e)
    for e in kept:
        e["score"] = round(score(e), 2)
    return {"format": FORMAT, "fetched": time.time(), "events": kept, "errors": errors}


# --- Cache -------------------------------------------------------------------

def load(folder):
    """(data, stale): the saved week without what has ended, or (None, True)."""
    try:
        with open(os.path.join(folder, "events.json")) as f:
            data = json.load(f)
    except (OSError, ValueError):
        return None, True
    if data.get("format") != FORMAT:
        return None, True
    now = now_in_tempe().isoformat()
    stale = time.time() - data.get("fetched", 0) > CACHE_HOURS * 3600
    return dict(data, events=[e for e in data["events"] if e["end"] > now]), stale


def refresh(folder):
    """Fetch the week again and save it. One at a time (a lock file). Offline,
    the old week stays and the next try is in 15 minutes."""
    os.makedirs(folder, exist_ok=True)
    lock = os.path.join(folder, "refresh.lock")
    try:
        if time.time() - os.path.getmtime(lock) < 120:
            return None                      # another refresh is running
    except OSError:
        pass
    open(lock, "w").close()
    try:
        new = collect()
        if not new["events"]:
            old, _ = load(folder)
            if old:
                new = dict(old, errors=new["errors"], fetched=time.time() - CACHE_HOURS * 3600 + 15 * 60)
        path = os.path.join(folder, "events.json")
        with open(path + ".tmp", "w") as f:
            json.dump(new, f)
        os.replace(path + ".tmp", path)
        return new
    finally:
        try:
            os.remove(lock)
        except OSError:
            pass


# --- What the TV shows -------------------------------------------------------

def day_name(when, now):
    days = (when.date() - now.date()).days
    if days <= 0:
        return "tonight" if when.hour >= 17 else "today"
    return "tomorrow" if days == 1 else when.strftime("%a")


def hour(e):
    """'7pm', '7:30pm'; '' for all day."""
    t = datetime.fromisoformat(e["start"])
    if t.hour == 0 and t.minute == 0:
        return ""
    return "%d%s%s" % (t.hour % 12 or 12, ":%02d" % t.minute if t.minute else "", "am" if t.hour < 12 else "pm")


def _and(items):
    return items[0] if len(items) == 1 else "%s and %s" % (", ".join(items[:-1]), items[-1])


def summary(events, now=None):
    """(headline, [sentences]): the two not to miss, then what else is on.

    The sentences are separate so the tile can drop the last one when the
    paragraph doesn't fit.
    """
    now = now or now_in_tempe()
    if not events:
        return "THIS WEEK NEAR TEMPE", ["Nothing listed yet: the calendars couldn't be read."]
    today = sum(1 for e in events if e["start"][:10] <= now.date().isoformat())
    headline = "THIS WEEK NEAR TEMPE · %d EVENTS" % len(events)
    if today:
        headline += " · %d %s" % (today, "TONIGHT" if now.hour >= 15 else "TODAY")

    picks, kinds = [], set()
    for e in sorted((e for e in events if not e["recurring"]), key=lambda e: (-e["score"], e["start"])):
        if not kinds & set(e["interests"]):  # two different kinds of thing
            picks.append(e)
            kinds.update(e["interests"])
        if len(picks) == 2:
            break
    picks.sort(key=lambda e: e["start"])

    def about(e):
        when = datetime.fromisoformat(e["start"])
        bits = [day_name(when, now) + (" " + hour(e) if hour(e) else "")]
        if e["venue"]:
            bits.append(e["venue"].split(",")[0])
        return "%s (%s)" % (e["title"], ", ".join(bits))

    sentences = []
    if picks:
        sentences.append("Don't miss %s." % _and([about(e) for e in picks]))
    counts = Counter(e["interests"][0] for e in events if e not in picks)
    if counts:
        sentences.append("Plus %s." % _and(["%d %s" % (c, PLURAL[k] if c > 1 else SINGULAR[k])
                                           for k, c in counts.most_common(3)]))
    return headline, sentences


def week_text(events, now=None):
    """The whole week as text for Kodi's text viewer: a header for each day,
    then that day's best PER_DAY events by time, each with where and what."""
    now = now or now_in_tempe()
    by_day = {}
    for e in events:
        by_day.setdefault(e["start"][:10], []).append(e)
    out = []
    for day in sorted(by_day):
        d = datetime.fromisoformat(day)
        n = (d.date() - now.date()).days
        name = ("Today · " if n <= 0 else "Tomorrow · " if n == 1 else "") + d.strftime("%A, %B ") + str(d.day)
        todays = sorted(by_day[day], key=lambda e: -e["score"])[:PER_DAY]
        out.append("[B][COLOR FFE65C2E]%s[/COLOR][/B]" % name.upper())
        for e in sorted(todays, key=lambda e: e["start"]):
            what = " · ".join(x for x in (e["venue"], ", ".join(SHORT[i] for i in e["interests"][:2]),
                                          "free" if e["free"] else "") if x)
            out.append("[B]%s[/B]   %s" % (hour(e) or "All day", e["title"]))
            out.append("[COLOR FF9AA7C7]%s[/COLOR]" % what)
        if len(by_day[day]) > PER_DAY:
            out.append("[COLOR FF9AA7C7]…and %d more[/COLOR]" % (len(by_day[day]) - PER_DAY))
        out.append("")
    return "\n".join(out).strip() or "Nothing listed this week."


if __name__ == "__main__":
    result = collect()
    headline, sentences = summary(result["events"])
    print(headline)
    print(" ".join(sentences))
    print()
    print(re.sub(r"\[/?(B|COLOR[^\]]*)\]", "", week_text(result["events"])))
    print()
    print(Counter(e["source"] for e in result["events"]))
    for err in result["errors"]:
        print("error:", err)
