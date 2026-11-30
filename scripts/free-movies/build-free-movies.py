#!/usr/bin/env python3
"""Fill Kodi's movie library with free, legal movies from two places:

  Internet Archive  public-domain films, played straight from archive.org
                    (no ads). The list comes from Wikidata: films it marks as
                    public domain (in the US, or with no country given) that
                    have an Internet Archive copy and a TMDb ID. The most
                    watched on archive.org come first, each with its best copy
                    (the highest resolution MP4 or MKV that streams smoothly).
  Pluto TV          Pluto's free on-demand movies (with ads, US only), picked
                    from its popular and curated categories. The stream is
                    fetched when you press play, by the small add-on
                    plugin.video.plutovod, because Pluto's links expire.
                    Films the Internet Archive already has are skipped.

Genres take turns on both, so one can't fill the list. Each movie becomes a
folder with a .strm (what to play) and a .nfo (what it is) under
<library>/Internet Archive/ or <library>/Pluto TV/. Internet Archive films
get their details and artwork from Kodi's TMDb scraper (the .nfo names the
TMDb ID); Pluto TV films carry Pluto's own details and art. Then Kodi is
asked to scan the folder (and clean out removed movies) through its JSON-RPC
interface.

Run it daily: Pluto's catalogue changes every month. Movies already in the
library stay while they're still available, so watched status and resume
points survive; only the gaps are filled with new picks. If a source can't be
reached, its movies are left as they are.

Settings (how many movies, which genres, titles to leave out) are read from
<data>/free-movies.json if it exists; see free-movies.example.json.
Only the Python standard library is used, so it runs on LibreELEC as-is.

    python3 build-free-movies.py [--library DIR] [--data DIR] [--no-kodi]
"""
import argparse
import gzip
import json
import os
import re
import shutil
import sys
import time
import urllib.parse
import urllib.request
import uuid
from xml.sax.saxutils import escape

# Wikimedia asks scripts to say what they are (and throttles those that
# don't); Pluto only answers browsers, so it's sent what its web app sends.
UA = "free-movies-builder/1.0 (Kodi home movie library script)"
BROWSER_UA = ("Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/120.0 Safari/537.36")
WIKIDATA = "https://query.wikidata.org/sparql"
IA_META = "https://archive.org/metadata/"
IA_DOWNLOAD = "https://archive.org/download/"
IA_VIEWS = "https://be-api.us.archive.org/views/v1/short/"
PLUTO_BOOT = "https://boot.pluto.tv/v4/start"
PLUTO_PLUGIN = "plugin://plugin.video.plutovod/?action=play&id="

# The four genre choices: a pattern for Wikidata's genre names, and Pluto's
# own genre names.
GENRES = {
    "family": (r"animat|famil|children|fairy|christmas",
               ["Children & Family", "Anime"]),
    "horror-scifi": (r"horror|science fiction|monster|zombie|vampire|ghost|fantasy|kaiju",
                     ["Horror", "Sci-Fi & Fantasy", "Paranormal"]),
    "crime": (r"noir|crime|thriller|mystery|suspense|detective|gangster|heist",
              ["Thriller", "Crime"]),
    "comedy-silent": (r"comed|slapstick|silent|screwball",
                      ["Comedy"]),
}
# Wikidata genres that rule a film out: not feature films, or not what
# anyone means by a movie night.
SKIP_GENRES = re.compile(r"documentar|propaganda|short film|pornograph|sexploitation|"
                         r"educational|newsreel", re.I)

# Pluto categories that say "this one is popular or hand-picked", best first.
# Every other category counts after these, in Pluto's own order.
PLUTO_TOP = ["Most Popular Movies", "Trending Now", "Top Titles", "Staff Picks",
             "Award-Winning Movies", "Hollywood Icons", "Favorite Franchises",
             "Cult Films", "Hidden Gems", "Classic Award-Winning Movies"]

DEFAULTS = {
    "genres": list(GENRES),
    "archive": {"max": 200, "min_views": 5000, "min_minutes": 40, "max_mbps": 8},
    "pluto": {"max": 250, "min_minutes": 60, "skip_leaving_days": 7},
    "exclude": [],
    "kodi": "http://127.0.0.1:8080/jsonrpc",
}

SPARQL = """
SELECT ?film ?label ?tmdb ?links (MIN(?y) AS ?year)
       (GROUP_CONCAT(DISTINCT ?ia; separator=" ") AS ?ias)
       (GROUP_CONCAT(DISTINCT ?gl; separator="|") AS ?genres) WHERE {
  ?film wdt:P31 wd:Q11424; wdt:P724 ?ia; wdt:P4947 ?tmdb; wikibase:sitelinks ?links;
        p:P6216 ?st. ?st ps:P6216 wd:Q19652.
  FILTER NOT EXISTS { ?st pq:P1001 ?j. FILTER(?j != wd:Q30) }
  OPTIONAL { ?film wdt:P577 ?d. BIND(YEAR(?d) AS ?y) }
  OPTIONAL { ?film wdt:P136 ?g. ?g rdfs:label ?gl. FILTER(LANG(?gl) = "en") }
  OPTIONAL { ?film rdfs:label ?label. FILTER(LANG(?label) = "en") }
} GROUP BY ?film ?label ?tmdb ?links
"""


def log(msg):
    print(msg, flush=True)


def fetch(url, data=None, headers=None, timeout=60):
    # Asking for gzip matters: Wikidata's query service rate-limits requests
    # that don't (urllib's default) far more strictly.
    req = urllib.request.Request(url, data=data, headers={
        "User-Agent": UA, "Accept-Encoding": "gzip", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read()
        if r.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
        return body


def fetch_json(url, **kw):
    return json.loads(fetch(url, **kw))


def norm(title):
    """Loose title key, for the exclude list and films on both sources."""
    title = re.sub(r"\s*\(\d{4}\)\s*$", "", title.lower())
    title = re.sub(r"^(the|a|an)\s+", "", title.replace("&", "and"))
    return re.sub(r"[^a-z0-9]", "", title)


def film_key(title, year):
    return "%s|%s" % (norm(title), year)


def folder_name(title, year):
    name = re.sub(r'[\\/:*?"<>|]+', " ", title)
    name = re.sub(r"\s+", " ", name).strip(" .")
    return "%s (%s)" % (name, year) if year else name


def round_robin(ranked, groups, keep, limit):
    """Pick up to `limit` items: first the ones in `keep` (still available),
    then the rest of `ranked` taking turns between genre groups, so one genre
    can't fill the whole list. `groups(item)` gives an item's genre keys."""
    chosen, seen = [], set()
    for item in ranked:
        if item["key"] in keep and len(chosen) < limit:
            chosen.append(item)
            seen.add(item["key"])
    queues = {}
    for item in ranked:
        if item["key"] not in seen:
            gs = groups(item)
            if gs:
                queues.setdefault(gs[0], []).append(item)
    while len(chosen) < limit and any(queues.values()):
        for g in list(queues):
            while queues[g] and queues[g][0]["key"] in seen:
                queues[g].pop(0)
            if queues[g] and len(chosen) < limit:
                item = queues[g].pop(0)
                chosen.append(item)
                seen.add(item["key"])
    return chosen


# ---------------------------------------------------------------- Internet Archive

def ia_best_file(meta, min_minutes, max_mbps):
    """The best playable video in an archive.org item: MP4/M4V/MKV, at least
    `min_minutes` long, at most `max_mbps` (so it streams smoothly), highest
    resolution first, MP4 before MKV, smaller before larger."""
    best = None
    for f in meta.get("files", []):
        name = f.get("name", "")
        ext = name.rsplit(".", 1)[-1].lower()
        if ext not in ("mp4", "m4v", "mkv"):
            continue
        length = f.get("length", "0")
        try:
            if ":" in str(length):
                secs = 0
                for part in str(length).split(":"):
                    secs = secs * 60 + float(part)
            else:
                secs = float(length)
            size, height = int(f.get("size", 0)), int(float(f.get("height", 0) or 0))
        except ValueError:
            continue
        if secs < min_minutes * 60 or not size:
            continue
        if size * 8 / secs / 1e6 > max_mbps:
            continue
        score = (height, ext != "mkv", -size)
        if best is None or score > best[0]:
            best = (score, name, secs, height)
    return best


def ia_meta(ident, cache_dir):
    """archive.org item metadata, cached for 30 days (it rarely changes)."""
    path = os.path.join(cache_dir, re.sub(r"[^A-Za-z0-9._-]", "_", ident) + ".json")
    try:
        if time.time() - os.path.getmtime(path) < 30 * 86400:
            with open(path) as fh:
                return json.load(fh)
    except (OSError, ValueError):
        pass
    meta = fetch_json(IA_META + urllib.parse.quote(ident), timeout=60)
    slim = {"is_dark": meta.get("is_dark"),
            "title": meta.get("metadata", {}).get("title"),
            "files": [{k: f.get(k) for k in ("name", "format", "length", "size", "height")}
                      for f in meta.get("files", [])]}
    with open(path, "w") as fh:
        json.dump(slim, fh)
    return slim


def ia_views(idents, cache_dir):
    """All-time views of archive.org items (how much people actually watch
    them), 30 items per request, cached for a week."""
    path = os.path.join(cache_dir, "views.json")
    try:
        with open(path) as fh:
            views = json.load(fh)
        if time.time() - os.path.getmtime(path) > 7 * 86400:
            views = {}
    except (OSError, ValueError):
        views = {}
    missing = [i for i in idents if i not in views]
    for k in range(0, len(missing), 30):
        chunk = missing[k:k + 30]
        url = IA_VIEWS + ",".join(urllib.parse.quote(i, safe="") for i in chunk)
        for ident, v in fetch_json(url, timeout=60).items():
            views[ident] = (v or {}).get("all_time", 0)
        for ident in chunk:
            views.setdefault(ident, 0)
    with open(path + ".tmp", "w") as fh:
        json.dump(views, fh)
    os.replace(path + ".tmp", path)
    return views


def archive_movies(cfg, keep, exclude, _taken, cache_dir):
    # The Wikidata list barely changes; if the query service is busy (it
    # rate-limits), the last list that loaded is used instead.
    saved = os.path.join(cache_dir, "wikidata.json")
    try:
        rows = fetch_json(WIKIDATA + "?" + urllib.parse.urlencode({"query": SPARQL}),
                          headers={"Accept": "application/sparql-results+json"},
                          timeout=180)["results"]["bindings"]
        with open(saved + ".tmp", "w") as fh:
            json.dump(rows, fh)
        os.replace(saved + ".tmp", saved)
    except Exception as exc:
        if not os.path.exists(saved):
            raise
        log("archive: Wikidata not reached (%s); using the last list" % exc)
        with open(saved) as fh:
            rows = json.load(fh)
    patterns = {g: re.compile(GENRES[g][0], re.I) for g in cfg["genres"] if g in GENRES}
    films = {}
    for r in rows:
        tmdb = r["tmdb"]["value"]
        genres = r.get("genres", {}).get("value", "")
        if not tmdb.isdigit() or "year" not in r or SKIP_GENRES.search(genres):
            continue
        groups = [g for g, p in patterns.items() if p.search(genres)]
        if not groups:
            continue
        label = r.get("label", {}).get("value", "")
        film = films.setdefault(tmdb, {"key": "tmdb:" + tmdb, "tmdb": tmdb, "title": label,
                                       "year": int(r["year"]["value"]), "ias": [],
                                       "links": 0, "groups": groups})
        film["ias"] += r["ias"]["value"].split()
        film["links"] = max(film["links"], int(r["links"]["value"]))
    # Most watched on archive.org first (a film's copies added up); Wikipedia
    # articles (Wikidata sitelinks) favour film-history landmarks over what
    # people put on, so they only break ties, or rank alone if the view
    # counts can't be loaded.
    try:
        views = ia_views(sorted({i for f in films.values() for i in f["ias"]}), cache_dir)
    except Exception as exc:
        log("archive: view counts not loaded (%s); ranking by Wikipedia articles" % exc)
        views = {}
    for f in films.values():
        f["views"] = sum(views.get(i, 0) for i in set(f["ias"]))
    ranked = sorted(films.values(), key=lambda f: (-f["views"], -f["links"]))
    if views:  # leave out films hardly anyone watches (mostly obscure silents)
        ranked = [f for f in ranked if f["views"] >= cfg["archive"]["min_views"]]
    log("archive: %d public-domain films with a TMDb ID in the chosen genres, %d of them "
        "watched enough" % (len(films), len(ranked)))

    acfg = cfg["archive"]
    chosen, checked = [], 0
    # Pick in rounds: round_robin decides the order, and each pick is only
    # kept if archive.org has a good copy. Films without one are dropped and
    # the next round fills their place.
    pool = [f for f in ranked if norm(f["title"]) not in exclude]
    rejected = set()
    while len(chosen) < acfg["max"]:
        want = acfg["max"] - len(chosen)
        have = {c["key"] for c in chosen}
        batch = [f for f in round_robin([f for f in pool if f["key"] not in rejected],
                                        lambda f: f["groups"], keep | have,
                                        len(chosen) + want)
                 if f["key"] not in have]
        if not batch:
            break
        for film in batch:
            best = None
            for ident in dict.fromkeys(film["ias"]):
                try:
                    meta = ia_meta(ident, cache_dir)
                except Exception as exc:  # one bad item shouldn't stop the run
                    log("archive: %s: %s" % (ident, exc))
                    continue
                checked += 1
                if meta.get("is_dark"):
                    continue
                found = ia_best_file(meta, acfg["min_minutes"], acfg["max_mbps"])
                if found and (best is None or found[0] > best[0][0]):
                    best = (found, ident, meta.get("title") or "")
            if not best:
                rejected.add(film["key"])
                continue
            (_, name, secs, height), ident, ia_title = best
            if not film["title"] or re.fullmatch(r"Q\d+", film["title"]):
                film["title"] = re.sub(r"\s*\(\d{4}\)\s*$", "", ia_title).strip() or ident
            film.update(url=IA_DOWNLOAD + urllib.parse.quote(ident) + "/" + urllib.parse.quote(name),
                        height=height, minutes=round(secs / 60))
            chosen.append(film)
    log("archive: picked %d films (%d archive.org items checked)" % (len(chosen), checked))
    return chosen


def archive_files(film):
    nfo = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
           "<movie>\n  <tag>Internet Archive</tag>\n</movie>\n"
           "https://www.themoviedb.org/movie/%s\n" % film["tmdb"])
    return film["url"] + "\n", nfo


# ---------------------------------------------------------------- Pluto TV

def pluto_movies(cfg, keep, exclude, taken, data_dir):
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
        "clientID": client, "clientModelNumber": "1.0.0"}),
        headers={"User-Agent": BROWSER_UA})
    url = boot["servers"]["vod"] + "/v4/vod/categories?" + urllib.parse.urlencode({
        "includeItems": "true", "itemOffset": 10000, "offset": 1000, "page": 1})
    cats = fetch_json(url, headers={"Authorization": "Bearer " + boot["sessionToken"],
                                    "User-Agent": BROWSER_UA}, timeout=120)["categories"]
    order = sorted(cats, key=lambda c: (PLUTO_TOP.index(c["name"]) if c["name"] in PLUTO_TOP
                                        else len(PLUTO_TOP)))
    wanted = {name: g for g in cfg["genres"] if g in GENRES for name in GENRES[g][1]}
    pcfg = cfg["pluto"]
    soon = time.strftime("%Y-%m-%dT%H:%M:%S",
                         time.gmtime(time.time() + pcfg["skip_leaving_days"] * 86400))
    tomorrow = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() + 86400))
    ranked, seen = [], set()
    for cat in order:
        for it in cat.get("items", []):
            if it.get("type") != "movie" or it["_id"] in seen:
                continue
            seen.add(it["_id"])
            group = wanted.get(it.get("genre"))
            minutes = round((it.get("originalContentDuration") or it.get("duration") or 0) / 60000)
            title = re.sub(r"\s*\(\d{4}\)\s*$", "", it.get("name", "")).strip()
            if not group or minutes < pcfg["min_minutes"] or not title or norm(title) in exclude:
                continue
            # Films leaving soon aren't added; ones already added stay until
            # their last day.
            ends = (it.get("avail") or {}).get("endDate") or ""
            key = "pluto:" + it["_id"]
            if ends and ends < (tomorrow if key in keep else soon):
                continue
            # The release date is often missing or a re-release's; the slug
            # (e.g. "the-carnival-of-souls-1961-1-1") usually has the year.
            date = (it.get("clip") or {}).get("originalReleaseDate") or ""
            if date.startswith("1970-01-01"):  # Pluto's "no date"
                date = ""
            years = [int(y) for y in re.findall(r"(?:^|-)((?:19|20)\d\d)(?=-)", it.get("slug", ""))]
            years += [int(date[:4])] if date[:4].isdigit() else []
            year = min(years) if years else None
            if year and any(film_key(title, y) in taken for y in (year - 1, year, year + 1)):
                continue  # the Internet Archive has it, without ads
            ranked.append({"key": key, "id": it["_id"], "title": title, "year": year,
                           "minutes": minutes, "groups": [group], "item": it})
    log("pluto: %d movies in the chosen genres (%d categories)" % (len(ranked), len(cats)))
    chosen = round_robin(ranked, lambda f: f["groups"], keep, pcfg["max"])
    log("pluto: picked %d movies" % len(chosen))
    return chosen


def pluto_image(url, w, h):
    """Pluto's images resize by query string; ask for the size Kodi shows."""
    if not url:
        return ""
    parts = urllib.parse.urlsplit(url)
    query = dict(urllib.parse.parse_qsl(parts.query))
    query.update(w=str(w), h=str(h), fit="fill", fm="jpg", q="80")
    return urllib.parse.urlunsplit(parts._replace(query=urllib.parse.urlencode(query)))


def pluto_files(film):
    """A full .nfo from Pluto's own details, so Kodi doesn't scrape."""
    it, clip = film["item"], film["item"].get("clip") or {}
    poster = next((c.get("url") for c in it.get("covers") or []
                   if c.get("aspectRatio") == "347:500"), "")
    landscape = (it.get("poster16_9") or {}).get("path", "")
    fanart = (it.get("featuredImage") or {}).get("path", "") or landscape
    x = lambda v: escape(str(v))
    lines = ["<movie>",
             "  <title>%s</title>" % x(film["title"]),
             "  <plot>%s</plot>" % x(it.get("description") or it.get("summary") or ""),
             "  <runtime>%d</runtime>" % film["minutes"],
             "  <genre>%s</genre>" % x(it.get("genre", "")),
             "  <tag>Pluto TV</tag>",
             '  <uniqueid type="pluto" default="true">%s</uniqueid>' % x(film["id"])]
    if film["year"]:
        lines.append("  <year>%d</year>" % film["year"])
        date = clip.get("originalReleaseDate") or ""
        # A real date only: not a re-release's, and not a bare 1 January.
        if date.startswith(str(film["year"])) and date[4:10] != "-01-01":
            lines.append("  <premiered>%s</premiered>" % x(date[:10]))
    if it.get("rating") and it["rating"] != "Not Rated":
        lines.append("  <mpaa>%s</mpaa>" % x(it["rating"]))
    lines += ["  <director>%s</director>" % x(d) for d in clip.get("directors") or []]
    lines += ["  <actor><name>%s</name><order>%d</order></actor>" % (x(a), i)
              for i, a in enumerate((clip.get("actors") or [])[:10])]
    if poster:
        lines.append('  <thumb aspect="poster">%s</thumb>' % x(pluto_image(poster, 680, 1000)))
    if landscape:
        lines.append('  <thumb aspect="landscape">%s</thumb>' % x(pluto_image(landscape, 1280, 720)))
    if fanart:
        lines.append("  <fanart><thumb>%s</thumb></fanart>" % x(pluto_image(fanart, 1920, 1080)))
    lines.append("</movie>")
    nfo = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' + "\n".join(lines) + "\n"
    return PLUTO_PLUGIN + film["id"] + "\n", nfo


# ---------------------------------------------------------------- library

def write_if_changed(path, text):
    try:
        with open(path, encoding="utf-8") as fh:
            if fh.read() == text:
                return False
    except OSError:
        pass
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)
    return True


def write_source(root, films, make_files, previous):
    """Write one folder per film under `root`; remove folders this script
    made on an earlier run (listed in `previous`) that are no longer picked.
    Returns ({key: folder}, added, removed)."""
    os.makedirs(root, exist_ok=True)
    folders, used, added = {}, set(), 0
    for film in films:
        name = previous.get(film["key"]) or folder_name(film["title"], film["year"])
        if name in used:  # two films with the same title and year
            name = "%s [%s]" % (name, film["key"].split(":")[1])
        used.add(name)
        folders[film["key"]] = name
        strm, nfo = make_files(film)
        d = os.path.join(root, name)
        os.makedirs(d, exist_ok=True)
        new = write_if_changed(os.path.join(d, name + ".strm"), strm)
        write_if_changed(os.path.join(d, name + ".nfo"), nfo)
        added += new and film["key"] not in previous
    removed = 0
    for key, name in previous.items():
        if key not in folders and name not in used:
            shutil.rmtree(os.path.join(root, name), ignore_errors=True)
            removed += 1
    return folders, added, removed


def kodi_rpc(url, method, params):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()
    return fetch_json(url, data=body, headers={"Content-Type": "application/json"}, timeout=15)


def load_config(path):
    cfg = json.loads(json.dumps(DEFAULTS))
    if os.path.exists(path):
        with open(path) as fh:
            user = json.load(fh)
        for k, v in user.items():
            if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                cfg[k].update(v)
            elif not k.startswith("_"):
                cfg[k] = v
    return cfg


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--library", default="/storage/movies", help="Kodi's movie source folder")
    ap.add_argument("--data", default="/storage/free-movies",
                    help="settings, state and cache folder")
    ap.add_argument("--no-kodi", action="store_true", help="don't ask Kodi to scan afterwards")
    args = ap.parse_args()

    cache = os.path.join(args.data, "cache")
    os.makedirs(cache, exist_ok=True)
    cfg = load_config(os.path.join(args.data, "free-movies.json"))
    state_path = os.path.join(args.data, "state.json")
    try:
        with open(state_path) as fh:
            state = json.load(fh)
    except (OSError, ValueError):
        state = {}
    exclude = {norm(t) for t in cfg["exclude"]}

    sources = [("archive", "Internet Archive", archive_movies, archive_files, cache),
               ("pluto", "Pluto TV", pluto_movies, pluto_files, args.data)]
    taken = set()
    for key, folder, pick, make_files, extra in sources:
        previous = state.get(key, {})
        try:
            films = pick(cfg, set(previous), exclude, taken, extra) if cfg[key]["max"] else []
        except Exception as exc:
            log("%s: not reached (%s); keeping its %d movies" % (key, exc, len(previous)))
            for name in previous.values():
                m = re.match(r"(.*) \((\d{4})\)", name)
                if m:
                    taken.add(film_key(m.group(1), int(m.group(2))))
            continue
        folders, added, removed = write_source(os.path.join(args.library, folder), films,
                                               make_files, previous)
        log("%s: %d movies (%d new, %d removed)" % (key, len(folders), added, removed))
        state[key] = folders
        taken |= {film_key(f["title"], f["year"]) for f in films}  # Pluto skips these
        with open(state_path + ".tmp", "w") as fh:
            json.dump(state, fh, indent=1, sort_keys=True)
        os.replace(state_path + ".tmp", state_path)

    if args.no_kodi or not cfg.get("kodi"):
        return 0
    try:
        library = args.library.rstrip("/") + "/"
        kodi_rpc(cfg["kodi"], "VideoLibrary.Scan", {"directory": library, "showdialogs": False})
        log("kodi: library scan started")
        # Then clean out movies whose folders were removed, after every run
        # (it only checks local files, so it's quick). Kodi refuses to clean
        # while it's scanning, so wait for the scan first; a first scan of
        # hundreds of movies can take longer, and then the next run cleans.
        for _ in range(180):
            time.sleep(5)
            busy = kodi_rpc(cfg["kodi"], "XBMC.GetInfoBooleans",
                            {"booleans": ["Library.IsScanningVideo"]})
            if not busy.get("result", {}).get("Library.IsScanningVideo"):
                break
        else:
            log("kodi: still scanning after 15 minutes; clean skipped")
            return 0
        kodi_rpc(cfg["kodi"], "VideoLibrary.Clean",
                 {"showdialogs": False, "content": "movies", "directory": library})
        log("kodi: library cleaned of removed movies")
    except Exception as exc:
        log("kodi: not reached (%s); the movies appear after the next library update" % exc)
    return 0


if __name__ == "__main__":
    sys.exit(main())
