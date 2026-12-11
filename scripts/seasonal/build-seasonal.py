#!/usr/bin/env python3
"""The seasonal row on Home: Christmas movies at Christmas, Halloween movies at
Halloween, Christian films at Easter, Chinese films at Chinese New Year, and
Panamá's live channels in early November (the Fiestas Patrias).

Run daily (seasonal.timer, 05:00). Each run:

1. Picks today's season from <data>/seasonal.json (seasonal.example.json):
   fixed dates (Christmas, Halloween, Panamá), or days around Easter or
   Chinese New Year. Outside every season there is no row.
2. For a Pluto TV season, reads Pluto's on-demand catalogue and keeps the
   titles in that season's categories (movies, and shows with their
   episodes); at Chinese New Year it also looks for CCTV's Spring Festival
   Gala on CCTV's official YouTube channel (@CCTVGala). The titles go to
   row.json in plugin.video.seasonal's data folder, which the add-on lists.
   A Panamá-style season just points the row at a Live TV channel group.
3. Puts the row on the Home item of Arctic Fuse 2's side menu, right after
   Continue watching, or takes it off when the season is over. Only when the
   row appears, disappears or changes season is the menu rebuilt.
   plugin.video.seasonal's service does that from inside Kodi once nothing
   is playing, and reloads the skin the next time Kodi is idle on Home (see
   request_rebuild for why).

Arctic Fuse 2 shows a "No Results" card for an empty row, so the row is only
on Home while it has something in it: if Pluto can't be reached on a
season's first day, the row waits for the next run.

Only the Python standard library is used, so it runs on LibreELEC as-is.

    python3 build-seasonal.py [--data DIR] [--date YYYY-MM-DD] [--no-kodi] [--dry-run]
"""
import argparse
import datetime
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import uuid

BROWSER_UA = ("Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/120.0 Safari/537.36")
PLUTO_BOOT = "https://boot.pluto.tv/v4/start"
PLUTO_PLAY = "plugin://plugin.video.plutovod/?action=play&id="
GRAYJAY_PLAY = "plugin://plugin.video.grayjay/?"
YOUTUBE_SOURCE = "35ae969a-a7db-11ed-afa1-0242ac120002"  # Grayjay's official YouTube source
CCTV_GALA = "UCjnJ4buqbnpRVaT3IDUQPZQ"                   # youtube.com/@CCTVGala, "CCTV春晚"
MENU = ("/storage/.kodi/userdata/addon_data/script.skinvariables/nodes/"
        "skin.arctic.fuse.2/skinvariables-shortcut-sidemenu.json")
ROW_FILE = "/storage/.kodi/userdata/addon_data/plugin.video.seasonal/row.json"
GUID = "guid-seasonal"
PLUGIN_ROW = "plugin://plugin.video.seasonal/?season=%s&reload=$INFO[Window(Home).Property(Seasonal.Reload)]"

# First day of the Chinese New Year (Gregorian). Add later years in
# seasonal.json's "chinese_new_year".
CHINESE_NEW_YEAR = {
    2026: "02-17", 2027: "02-06", 2028: "01-26", 2029: "02-13", 2030: "02-03",
    2031: "01-23", 2032: "02-11", 2033: "01-31", 2034: "02-19", 2035: "02-08",
    2036: "01-28", 2037: "02-15", 2038: "02-04", 2039: "01-24", 2040: "02-12",
}

# Each season: when it is (dates), what the row is called (label), and where
# its titles come from. "pluto" lists Pluto categories (patterns on the
# category name) in the order they go in the row; "only" keeps just the
# titles whose name or description matches; "first" moves matching titles to
# the front. "fallback" is used when "pluto" finds fewer than 10 titles
# (Pluto's seasonal categories come and go). "group" puts a Live TV channel
# group in the row instead.
DEFAULTS = {
    "max": 40,
    "max_series": 12,
    "chinese_new_year": {},
    "seasons": [
        {"id": "christmas", "label": "Christmas",
         "dates": {"from": "12-01", "to": "12-26"},
         "pluto": ["holiday cheer|christmas", "holiday kids", "holiday specials",
                   "navidad", "holiday(?! ambience)"],
         "only": r"christmas|xmas|navidad|navide|santa|noel|nutcracker|scrooge|reindeer|"
                 r"holiday|yule|nativity|sleigh|mistletoe|jingle|claus|grinch|carol|"
                 r"snow|winter|december|elf\b|elves"},
        {"id": "halloween", "label": "Halloween",
         "dates": {"from": "10-01", "to": "10-31"},
         "pluto": ["halloween"],
         "fallback": ["haunted", "supernatural horror", "frightening", "creature feature"]},
        {"id": "panama", "label": "Fiestas Patrias",
         "dates": {"from": "11-01", "to": "11-10"},
         "group": {"path": "pvr://channels/tv/Panam%C3%A1@2/", "target": "tvguide"}},
        {"id": "easter", "label": "Easter",
         "dates": {"easter": [-7, 1]},
         "pluto": ["faith"],
         "first": r"jesus|christ\b|gospel|easter|resurrect|passion|crucif|apostle|"
                  r"messiah|bible|moses|last supper|apostle"},
        {"id": "chinese-new-year", "label": "Chinese New Year",
         "dates": {"chinese_new_year": [-7, 14]},
         "gala": True,
         "pluto": ["wuxia", "hong kong", "world cinema|aapi|martial arts"],
         "only_from": {"world cinema|aapi|martial arts":
                       r"cantonese|mandarin|chinese|shaolin|kung fu|peking|beijing|shanghai|"
                       r"wuxia|tai chi|three kingdoms|swordsman|wong fei|ip man"}},
    ],
}


def log(msg):
    print(msg, flush=True)


def fetch(url, headers=None, data=None, timeout=60):
    req = urllib.request.Request(url, data=data, headers={"User-Agent": BROWSER_UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def fetch_json(url, **kw):
    return json.loads(fetch(url, **kw))


def write_json(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def empty_row(path, season):
    """Leave the add-on nothing to list (once: an unchanged file keeps its
    modification time, so Kodi doesn't reload the row for nothing)."""
    if load_json(path, {}).get("items") or not os.path.exists(path):
        write_json(path, {"season": season["id"] if season else None,
                          "label": season["label"] if season else "",
                          "built": int(time.time()), "items": []})


def clean(text):
    """The skin's font has no Chinese, Japanese, Korean or emoji (they show
    as boxes): keep Latin text and punctuation only."""
    text = "".join(c for c in text or "" if ord(c) < 0x2000 or 0x2010 <= ord(c) <= 0x206F
                   or 0x20A0 <= ord(c) <= 0x20CF)
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------- dates

def easter(year):
    """Easter Sunday (Gregorian), the anonymous algorithm."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = (h + l - 7 * m + 114) % 31 + 1
    return datetime.date(year, month, day)


def month_day(year, md):
    m, d = md.split("-")
    return datetime.date(year, int(m), int(d))


def window(season, year, cny):
    """(first day, last day) of `season` around `year`, or None."""
    dates = season["dates"]
    if "easter" in dates:
        base, (before, after) = easter(year), dates["easter"]
    elif "chinese_new_year" in dates:
        if year not in cny:
            return None
        base = month_day(year, cny[year])
        before, after = dates["chinese_new_year"]
    else:
        start, end = month_day(year, dates["from"]), month_day(year, dates["to"])
        if end < start:  # e.g. 12-01 to 01-06
            end = month_day(year + 1, dates["to"])
        return start, end
    return base + datetime.timedelta(days=before), base + datetime.timedelta(days=after)


def season_for(cfg, today):
    cny = dict(CHINESE_NEW_YEAR)
    cny.update({int(y): md for y, md in cfg.get("chinese_new_year", {}).items()})
    if today.year not in cny:
        log("no Chinese New Year date for %d: add it to seasonal.json" % today.year)
    for season in cfg["seasons"]:
        for year in (today.year - 1, today.year):  # last year's window may run into this one
            w = window(season, year, cny)
            if w and w[0] <= today <= w[1]:
                return season, w, year
    return None, None, None


# ---------------------------------------------------------------- Pluto TV

def pluto_session(data_dir):
    id_file = os.path.join(data_dir, "pluto-client-id")
    try:
        with open(id_file) as fh:
            client = fh.read().strip()
    except OSError:
        client = str(uuid.uuid4())
        with open(id_file, "w") as fh:
            fh.write(client)
    boot = fetch_json(PLUTO_BOOT + "?" + urllib.parse.urlencode({
        "appName": "web", "appVersion": "9.0.0", "deviceVersion": "120.0.0",
        "deviceModel": "web", "deviceMake": "chrome", "deviceType": "web",
        "clientID": client, "clientModelNumber": "1.0.0"}))
    return boot["servers"]["vod"], {"Authorization": "Bearer " + boot["sessionToken"]}


def pluto_image(url, w, h):
    """Pluto's images resize by query string; ask for the size Kodi shows."""
    if not url or "/default/" in url:  # Pluto's grey "no picture" stand-in
        return ""
    parts = urllib.parse.urlsplit(url)
    query = dict(urllib.parse.parse_qsl(parts.query))
    query.update(w=str(w), h=str(h), fit="fill", fm="jpg", q="80")
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))


def pluto_art(it):
    poster = next((c.get("url") for c in it.get("covers") or []
                   if c.get("aspectRatio") == "347:500"), "")
    landscape = (it.get("poster16_9") or {}).get("path", "")
    fanart = (it.get("featuredImage") or {}).get("path", "") or landscape
    return {"poster": pluto_image(poster, 680, 1000),
            "landscape": pluto_image(landscape, 1280, 720) or pluto_image(fanart, 1280, 720),
            "fanart": pluto_image(fanart, 1920, 1080)}


def pluto_year(it):
    date = (it.get("clip") or {}).get("originalReleaseDate") or ""
    years = [int(y) for y in re.findall(r"(?:^|-)((?:19|20)\d\d)(?=-|$)", it.get("slug", ""))]
    if date[:4].isdigit() and not date.startswith("1970-01-01"):  # 1970-01-01: no date
        years.append(int(date[:4]))
    return min(years) if years else None


def pluto_item(it):
    minutes = round((it.get("originalContentDuration") or it.get("duration") or 0) / 60000)
    return {"type": "series" if it.get("type") == "series" else "movie",
            "id": it["_id"],
            "title": clean(re.sub(r"\s*\(\d{4}\)\s*$", "", it.get("name", ""))),
            "plot": clean(it.get("description") or it.get("summary") or ""),
            "year": pluto_year(it), "minutes": minutes,
            "genre": it.get("genre", ""),
            "mpaa": "" if it.get("rating") in (None, "Not Rated") else it["rating"],
            "art": pluto_art(it), "source": "Pluto TV"}


def pluto_episodes(vod, auth, series):
    """A show's episodes, season by season, played like movies."""
    data = fetch_json(vod + "/v4/vod/series/%s/seasons?offset=1000&page=1" % series["id"],
                      headers=auth, timeout=60)
    episodes = []
    for season in data.get("seasons") or []:
        for e in season.get("episodes") or []:
            art = pluto_art(e)
            episodes.append({
                "id": e["_id"], "title": clean(e.get("name", "")),
                "plot": clean(e.get("description") or e.get("summary") or ""),
                "season": season.get("number") or 1, "episode": e.get("number") or 0,
                "minutes": round((e.get("originalContentDuration") or e.get("duration") or 0) / 60000),
                "mpaa": "" if e.get("rating") in (None, "Not Rated") else e["rating"],
                "art": {k: art[k] or series["art"][k] for k in art}})
    return episodes


def pluto_titles(season, cfg, data_dir):
    vod, auth = pluto_session(data_dir)
    url = vod + "/v4/vod/categories?" + urllib.parse.urlencode({
        "includeItems": "true", "itemOffset": 10000, "offset": 1000, "page": 1})
    cats = fetch_json(url, headers=auth, timeout=120)["categories"]
    tomorrow = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() + 86400))

    def pick(patterns):
        """Titles from the categories matching each pattern, the patterns
        taking turns (so one big category can't fill the row)."""
        only = re.compile(season["only"], re.I) if season.get("only") else None
        only_from = {p: re.compile(rx, re.I) for p, rx in (season.get("only_from") or {}).items()}
        lists, seen, titles = [], set(), set()
        for pattern in patterns:
            found = []
            lists.append(found)
            rx = re.compile(pattern, re.I)
            for cat in cats:
                if not rx.search(cat.get("name", "")):
                    continue
                for it in cat.get("items") or []:
                    if it.get("type") not in ("movie", "series") or it["_id"] in seen:
                        continue
                    ends = (it.get("avail") or {}).get("endDate") or ""
                    if ends and ends < tomorrow:  # leaving Pluto today
                        continue
                    text = " ".join((it.get("name", ""), it.get("description") or "",
                                     it.get("summary") or ""))
                    if only and not only.search(text):
                        continue
                    if pattern in only_from and not only_from[pattern].search(text):
                        continue
                    item = pluto_item(it)
                    key = (re.sub(r"[^a-z0-9]", "", item["title"].lower()), item["type"])
                    if not item["title"] or key in titles:  # same film in two categories
                        continue
                    seen.add(it["_id"])
                    titles.add(key)
                    found.append(item)
        turns = []
        for k in range(max(map(len, lists), default=0)):
            turns += [found[k] for found in lists if k < len(found)]
        return turns

    found = pick(season.get("pluto") or [])
    if len(found) < 10 and season.get("fallback"):
        log("pluto: only %d titles in %s; adding %s" % (len(found), season["pluto"], season["fallback"]))
        have = {f["id"] for f in found}
        found += [f for f in pick(season["fallback"]) if f["id"] not in have]
    if season.get("first"):
        rx = re.compile(season["first"], re.I)
        found.sort(key=lambda f: not rx.search(f["title"] + " " + f["plot"]))  # stable
    found = found[:cfg["max"]]
    shows = 0
    for item in [f for f in found if f["type"] == "series"]:
        if shows >= cfg["max_series"]:
            found.remove(item)
            continue
        try:
            item["episodes"] = pluto_episodes(vod, auth, item)
        except Exception as exc:  # one show shouldn't stop the row
            log("pluto: %s: %s" % (item["title"], exc))
            item["episodes"] = []
        if not item["episodes"]:
            found.remove(item)
        else:
            shows += 1
    log("pluto: %d titles for %s (%d shows) from %d categories"
        % (len(found), season["id"], shows, len(cats)))
    return found


# ---------------------------------------------------------------- CCTV's Gala

def _walk(obj, key):
    if isinstance(obj, dict):
        if key in obj:
            yield obj[key]
        for v in obj.values():
            yield from _walk(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from _walk(v, key)


def gala_videos(year):
    """CCTV's Spring Festival Gala for `year` on its official YouTube channel:
    the live broadcast on New Year's Eve, then the full show (uploaded in
    parts, "《2026年春节联欢晚会》1/4") and the English highlights."""
    name = "%d年春节联欢晚会" % year
    found = {}
    for query in (name, "Highlights of the %d CMG Spring Festival Gala" % year):
        page = fetch("https://www.youtube.com/channel/%s/search?query=%s"
                     % (CCTV_GALA, urllib.parse.quote(query)),
                     headers={"Cookie": "SOCS=CAI"}, timeout=30).decode("utf-8", "replace")
        m = re.search(r"var ytInitialData\s*=\s*(\{.+?\});</script>", page)
        for v in _walk(json.loads(m.group(1)) if m else {}, "videoRenderer"):
            vid = v.get("videoId", "")
            title = "".join(r.get("text", "") for r in (v.get("title") or {}).get("runs", []))
            styles = {o.get("thumbnailOverlayTimeStatusRenderer", {}).get("style")
                      for o in v.get("thumbnailOverlays") or []}
            live = bool(styles & {"LIVE", "UPCOMING"}) or not v.get("lengthText")
            part = re.search(r"%s[^0-9]{0,3}(\d)\s*/\s*(\d)" % re.escape(name), title)
            if not vid or vid in found:
                continue
            if name in title and live and "网络" not in title:  # not the separate Web Gala
                found[vid] = (0, "Spring Festival Gala %d (live)" % year)
            elif part:
                found[vid] = (int(part.group(1)), "Spring Festival Gala %d, part %s of %s"
                              % (year, part.group(1), part.group(2)))
            elif title.startswith("Highlights of the %d CMG Spring Festival Gala" % year):
                found[vid] = (9, "Spring Festival Gala %d: highlights" % year)
    plot = ("CCTV's Spring Festival Gala (Chunwan), China's New Year's Eve show: music, dance, "
            "comedy sketches and acrobatics. In Mandarin, from CCTV's YouTube channel.")
    return [{"type": "youtube", "id": vid, "title": label, "plot": plot, "year": year,
             "url": GRAYJAY_PLAY + urllib.parse.urlencode(
                 {"action": "play", "source": YOUTUBE_SOURCE,
                  "url": "https://www.youtube.com/watch?v=" + vid}),
             "art": {"landscape": "https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid,
                     "fanart": "https://i.ytimg.com/vi/%s/maxresdefault.jpg" % vid},
             "genre": "Variety Show", "source": "CCTV"}
            for vid, (_, label) in sorted(found.items(), key=lambda kv: kv[1])]


def gala(year):
    """This year's Gala, or last year's until this year's is on YouTube."""
    for y in (year, year - 1):
        try:
            videos = gala_videos(y)
        except Exception as exc:
            log("gala: YouTube not reached (%s)" % exc)
            return []
        if videos:
            log("gala: %d videos for %d" % (len(videos), y))
            return videos
    log("gala: none found for %d or %d" % (year, year - 1))
    return []


# ---------------------------------------------------------------- the menu

def row_widget(season):
    if season.get("group"):
        path, target = season["group"]["path"], season["group"].get("target", "tvguide")
    else:
        path, target = PLUGIN_ROW % season["id"], "videos"
    return {"label": season["label"], "path": path, "widget_style": "Landscape",
            "target": target, "guid": GUID}


def is_home(item):
    return item.get("label") == "Home" or any(
        "continuewatching" in w.get("path", "") or "plugin.program.summary" in w.get("path", "")
        for w in item.get("widgets", []))


def place_row(menu_path, widget):
    """Put `widget` (or no row, for None) on Home after Continue watching.
    Returns True if the menu file changed."""
    with open(menu_path, encoding="utf-8") as fh:
        items = json.load(fh)
    home = next((m for m in items if is_home(m)), None)
    if home is None:
        raise SystemExit("no Home item in %s (part 02, Set up the home menu)" % menu_path)
    rows = home.get("widgets", [])
    old = next((w for w in rows if w.get("guid") == GUID), None)
    if old == widget:
        return False
    rows = [w for w in rows if w.get("guid") != GUID]
    if widget:
        after = next((i + 1 for i, w in enumerate(rows) if "continuewatching" in w.get("path", "")),
                     1 if rows and "summary" in rows[0].get("path", "") else 0)
        rows.insert(after, widget)
    home["widgets"] = rows
    backup = menu_path + ".bak-seasonal"
    if not os.path.exists(backup):
        with open(menu_path, encoding="utf-8") as src, open(backup, "w", encoding="utf-8") as dst:
            dst.write(src.read())
    with open(menu_path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(items, fh, indent=4, ensure_ascii=False)
    os.replace(menu_path + ".tmp", menu_path)
    return True


def request_rebuild(row_file):
    """Ask plugin.video.seasonal's service (inside Kodi) to rebuild the skin's
    menu: once nothing is playing it rebuilds without reloading, then reloads
    the skin when Kodi is idle on Home with the screensaver off. Tried on
    2026-12-11: from outside Kodi, kodi-send's actions end the screensaver,
    and JSON-RPC's Addons.ExecuteAddon opens script.skinvariables as a video
    plugin, which does too; either way the TV turns on over HDMI-CEC
    (cec_wake_screensaver). And reloading the skin under the Kaster
    screensaver (a Python window) crashed Kodi, whose restart turned the TV
    on."""
    path = os.path.join(os.path.dirname(row_file) or ".", "rebuild")
    with open(path, "w") as fh:
        fh.write(time.strftime("%Y-%m-%d %H:%M\n"))


# ---------------------------------------------------------------- main

def load_config(path):
    cfg = json.loads(json.dumps(DEFAULTS))
    user = load_json(path, {})
    for k, v in user.items():
        if not k.startswith("_"):
            cfg[k] = v
    return cfg


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", default="/storage/seasonal", help="settings and Pluto client ID folder")
    ap.add_argument("--row", default=ROW_FILE, help="where plugin.video.seasonal reads the row")
    ap.add_argument("--menu", default=MENU, help="Arctic Fuse 2's side-menu file")
    ap.add_argument("--date", help="pretend today is YYYY-MM-DD (to try a season)")
    ap.add_argument("--no-kodi", action="store_true", help="change the menu file but don't ask for a rebuild")
    ap.add_argument("--dry-run", action="store_true", help="print the row, change nothing")
    args = ap.parse_args()

    os.makedirs(args.data, exist_ok=True)
    cfg = load_config(os.path.join(args.data, "seasonal.json"))
    today = (datetime.date.fromisoformat(args.date) if args.date else datetime.date.today())
    season, when, year = season_for(cfg, today)
    if not season:
        log("%s: no season" % today)
        widget = None
    else:
        log("%s: %s (%s to %s)" % (today, season["label"], when[0], when[1]))
        widget = row_widget(season)

    if season and not season.get("group"):
        items = []
        if season.get("gala"):
            items += gala(year)
        if season.get("pluto"):
            try:
                items += pluto_titles(season, cfg, args.data)
            except Exception as exc:
                log("pluto: not reached (%s)" % exc)
        if args.dry_run:
            for it in items:
                log("  %-6s %s%s" % (it["type"], it["title"],
                                     " (%d episodes)" % len(it["episodes"]) if it.get("episodes") else ""))
            return 0
        previous = load_json(args.row, {})
        if items:
            write_json(args.row, {"season": season["id"], "label": season["label"],
                                  "built": int(time.time()), "items": items})
        elif previous.get("season") == season["id"] and previous.get("items"):
            log("nothing new found; keeping the row from %s"
                % time.strftime("%Y-%m-%d", time.localtime(previous.get("built", 0))))
        else:
            log("nothing found; no row until a run finds something")
            widget = None
            empty_row(args.row, season)
    elif args.dry_run:
        log("row: %s" % (widget or "none"))
        return 0
    else:
        # Off-season, or Panamá's live channels: nothing for the add-on to list,
        # so the phone remote (which lists it) shows no row either.
        empty_row(args.row, season)

    if not place_row(args.menu, widget):
        log("menu: unchanged")
        return 0
    log("menu: %s" % ("row %s added" % widget["label"] if widget else "row removed"))
    if args.no_kodi:
        log("kodi: not asked to rebuild; run "
            "RunScript(script.skinvariables,action=buildtemplate,force)")
        return 0
    request_rebuild(args.row)
    log("kodi: rebuild asked for; the Seasonal add-on's service does it within a minute, "
        "once nothing is playing (the skin reloads)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
