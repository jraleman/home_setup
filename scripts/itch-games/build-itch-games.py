#!/usr/bin/env python3
"""The itch.io shelf for the TV: the catalog the itch.io add-on
(plugin.program.itchio) shows on the Games menu.

Three kinds of game, all from itch.io:

  Homebrew        New games for old consoles (Game Boy, GBA, NES, SNES, Mega
                  Drive, Master System, Game Gear), sold or given away as ROM
                  files. Found through itch.io's browse feeds (tag-nes.xml,
                  made-with-gb-studio.xml, ...); a game counts when its page
                  lists a ROM file (by extension, or inside a zip). Kodi's
                  RetroPlayer plays them.
  Play in browser Browser games that support a gamepad, PICO-8 and TIC-80
                  games: the feeds for those, keeping games whose page embeds
                  a player. They play in Chromium while Kodi steps aside.
  My library      Games you own on itch.io (bought, from bundles) that run
                  here: ROMs, and HTML games that list gamepad support.
                  Needs the API key.

One request per game: its page has the title, author, cover, screenshots,
description, genre, tags, inputs, players, price, the files it offers and
its browser player. Pages are cached and read again only when the feed says
the game changed (or after PAGE_DAYS), so a daily run is a few dozen
requests. Requests to itch.io are spaced out, and a "too many requests"
answer (429) ends the run's fetching: what's cached is used for the rest.

The API key (itch.io -> Settings -> API keys) is optional for Homebrew and
Play in browser: without it, games whose ROM sits inside a zip can't be
checked and are left out, and the TV can't download anything. With it, the
builder also notes each file's upload ID, looks inside small zips, and reads
My library. It's read from <data>/api-key and never written anywhere else.

Writes <data>/catalog.json and the artwork in <data>/art/ (16:9 tiles and
fanart made from the cover and first screenshot when Pillow is there, the
plain images when it isn't). Settings are in <data>/itch-games.json; see
itch-games.example.json. Standard library only (Pillow optional), so it runs
on LibreELEC as-is.

    python3 build-itch-games.py [--data DIR] [--limit N] [--max-requests N]
"""
import argparse
import hashlib
import html
import io
import json
import os
import re
import sys
import time
import zipfile
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse, urlsplit
from urllib.request import Request, urlopen

# A browser's User-Agent, with nothing about this house in it.
UA = ("Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
FEED = "https://itch.io/games/%s.xml"
API = "https://api.itch.io"
TIMEOUT = 30
PAUSE = {"page": 2.5, "api": 1.0, "image": 0.3}   # seconds between requests, by kind
PAGE_DAYS = 30            # read a game's page again at least this often
UPLOADS_DAYS = 14         # and its file list from the API
ZIP_MAX = 32 << 20        # look inside zips up to this size (the whole zip is fetched once)
LIBRARY_PAGE_MAX = 100    # safety stop for /profile/owned-keys paging

# System: name, file extensions, the emulator (libretro core add-on) that plays it.
# One emulator per system, so Kodi never asks which one to use.
SYSTEMS = {
    "gb": ("Game Boy", [".gb"], "game.libretro.gambatte"),
    "gbc": ("Game Boy Color", [".gbc", ".cgb"], "game.libretro.gambatte"),
    "gba": ("Game Boy Advance", [".gba"], "game.libretro.mgba"),
    "nes": ("NES", [".nes"], "game.libretro.nestopia"),
    "snes": ("Super Nintendo", [".sfc", ".smc"], "game.libretro.snes9x"),
    "md": ("Mega Drive", [".md", ".gen", ".smd"], "game.libretro.genplus"),
    "sms": ("Master System", [".sms"], "game.libretro.genplus"),
    "gg": ("Game Gear", [".gg"], "game.libretro.genplus"),
}
# A game that offers several, e.g. a .gbc and a .gg: the first of these wins.
PREFER = ["gba", "snes", "md", "gbc", "gb", "nes", "sms", "gg"]
# .bin is a Mega Drive ROM only when the game came from a Mega Drive feed.
BIN_FEEDS = re.compile(r"genesis|mega-?drive", re.I)
DOC_NAME = re.compile(r"readme|read me|changelog|change log|licen[cs]e|manual|instructions|notes", re.I)
ROM_MIN = 8 << 10         # the smallest ROMs (Master System, Atari) are 8 kB
EXT_SYSTEM = {ext: sid for sid, (_, exts, _) in SYSTEMS.items() for ext in exts}
# Zips that are builds for computers or phones, not ROMs.
NOT_ROM_ZIP = re.compile(r"(^|[^a-z])(win(dows|32|64)?|mac(os)?|osx|linux|android|apk|"
                         r"html5?|web|source|src|soundtrack|ost|manual|wallpaper|art ?book|"
                         r"press ?kit)([^a-z]|$)", re.I)
GAMEPAD_INPUTS = re.compile(r"gamepad|controller|joy-?con", re.I)
WEB_ENGINES = re.compile(r"pico-?8|tic-?80", re.I)
PLAYER = re.compile(r"(?:https?:)?//(?:html-classic\.itch\.zone|v6p9d9t4\.ssl\.hwcdn\.net)/html/[^\"'&\s<>]+")

DEFAULTS = {
    "feeds": ["tag-gameboy", "tag-gameboy-color", "made-with-gb-studio", "tag-gameboy-advance",
              "tag-nes", "tag-snes", "tag-sega-genesis", "tag-mega-drive",
              "tag-master-system", "tag-game-gear"],
    "pages": 2,
    "browser_feeds": ["input-gamepad/platform-web", "made-with-pico-8", "made-with-tic-80"],
    "browser_pages": 2,
    "max_per_system": 40,
    "max_browser": 60,
    "paid": True,
    "library": True,
    "hide_adult": False,
    "exclude": [],
    "exclude_tags": [],
    "max_requests": 1200,
}


class RateLimited(Exception):
    pass


class Budget(Exception):
    pass


def log(msg):
    print(msg, flush=True)


# ---- fetching ---------------------------------------------------------------------
class Fetcher:
    """Every request to itch.io goes through here: spaced out, counted, and
    stopped for the run at the first 429 or when the budget is spent."""

    def __init__(self, max_requests, key=None):
        self.left = max_requests
        self.key = key
        self.auth = None            # which Authorization form the API took
        self.key_refused = False
        self.last = {}
        self.stopped = None         # why fetching stopped, if it did

    def _wait(self, kind):
        gap = PAUSE[kind] - (time.monotonic() - self.last.get(kind, 0))
        if gap > 0:
            time.sleep(gap)
        self.last[kind] = time.monotonic()

    def get(self, url, kind="page", headers=None, binary=False):
        """Images come from itch.io's image servers and don't count, or stop."""
        if kind != "image":
            if self.stopped:
                raise RateLimited(self.stopped)
            if self.left <= 0:
                self.stopped = "request budget spent"
                raise Budget(self.stopped)
            self.left -= 1
        self._wait(kind)
        req = Request(url, headers=dict({"User-Agent": UA}, **(headers or {})))
        try:
            with urlopen(req, timeout=TIMEOUT) as r:
                data = r.read()
        except HTTPError as e:
            if e.code == 429 and kind != "image":
                self.stopped = "itch.io said too many requests (429)"
                raise RateLimited(self.stopped)
            raise
        return data if binary else data.decode("utf-8", "replace")

    # The API takes the key as "Authorization: <key>" (itch.io's own app) or
    # "Bearer <key>" (its server-side docs); whichever works first is kept.
    def api(self, path, **params):
        if not self.key:
            raise ValueError("no API key")
        if self.key_refused:
            raise ValueError("the API key wasn't accepted")
        url = API + path + ("?" + urlencode(params) if params else "")
        forms = [self.auth] if self.auth else ["%s", "Bearer %s"]
        for i, form in enumerate(forms):
            try:
                out = json.loads(self.get(url, "api", {"Authorization": form % self.key}))
            except HTTPError as e:
                if e.code in (401, 403) and i + 1 < len(forms):
                    continue
                if e.code in (401, 403) and not self.auth:
                    self.key_refused = True
                    log("the API key wasn't accepted: check %s" % "api-key")
                    raise ValueError("the API key wasn't accepted")
                raise
            if isinstance(out, dict) and out.get("errors"):
                if i + 1 < len(forms) and any("auth" in str(x).lower() for x in out["errors"]):
                    continue
                raise ValueError("itch.io API: %s" % "; ".join(map(str, out["errors"])))
            self.auth = form
            return out
        raise ValueError("itch.io API: the key wasn't accepted")


def pick(d, *keys, default=None):
    """The API answers in snake_case or camelCase depending on its version."""
    for k in keys:
        if isinstance(d, dict) and d.get(k) is not None:
            return d[k]
    return default


# ---- feeds ----------------------------------------------------------------------------
def read_feed(fetch, name, pages, cache_dir):
    """[(link, title, price, updated)] for one browse feed, best first. A feed
    that can't be read falls back to its last good copy."""
    items = []
    for page in range(1, pages + 1):
        url = FEED % name + ("?page=%d" % page if page > 1 else "")
        path = os.path.join(cache_dir, "feed-%s-%d.xml" % (name.replace("/", "_"), page))
        try:
            text = fetch.get(url)
            ET.fromstring(text)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        except (RateLimited, Budget, HTTPError, URLError, OSError, ET.ParseError) as e:
            log("  feed %s page %d: %s%s" % (name, page, e, ", using the last copy" if os.path.exists(path) else ""))
            try:
                with open(path, encoding="utf-8") as f:
                    text = f.read()
            except OSError:
                break
        try:
            root = ET.fromstring(text)
        except ET.ParseError:
            break
        got = 0
        for it in root.iter("item"):
            link = (it.findtext("link") or "").strip()
            if link:
                items.append((link, (it.findtext("plainTitle") or it.findtext("title") or "").strip(),
                              (it.findtext("price") or "").strip(), (it.findtext("updateDate") or "").strip()))
                got += 1
        if got == 0:
            break
    return items


# ---- a game's page --------------------------------------------------------------------
class _Description(HTMLParser):
    """The text of the first element whose class has formatted_description,
    with paragraph breaks kept."""
    VOID = {"br", "img", "hr", "input", "meta", "link", "source", "wbr", "area", "col", "embed", "param", "track"}
    BREAK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "hr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.done = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if self.done:
            return
        if self.depth == 0:
            if "formatted_description" in (dict(attrs).get("class") or ""):
                self.depth = 1
            return
        if tag in self.BREAK:
            self.parts.append("\n")
        if tag == "li":
            self.parts.append("• ")
        if tag not in self.VOID:
            self.depth += 1

    def handle_endtag(self, tag):
        if self.depth and not self.done and tag not in self.VOID:
            self.depth -= 1
            if tag in self.BREAK:
                self.parts.append("\n")
            if self.depth == 0:
                self.done = True

    def handle_data(self, data):
        if self.depth and not self.done:
            self.parts.append(data)

    def text(self):
        s = "".join(self.parts).replace("\xa0", " ")
        s = re.sub(r"[ \t]+", " ", s)
        s = re.sub(r" *\n *", "\n", s)
        return re.sub(r"\n{3,}", "\n\n", s).strip()


def _text(fragment):
    s = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", fragment))).strip()
    return re.sub(r"\s+,", ",", s)


def _attrs(tag):
    return {k.lower(): html.unescape(v) for k, v in re.findall(r'([\w:-]+)="([^"]*)"', tag)}


def _list(value):
    return [x.strip() for x in value.split(",") if x.strip()]


def parse_page(text, url):
    """What the TV needs from a game's page."""
    g = {"url": url}
    m = re.search(r'data-game_id="(\d+)"', text)
    g["id"] = int(m.group(1)) if m else None
    metas = [_attrs(t) for t in re.findall(r"<meta\b[^>]*>", text)]
    meta = {(a.get("property") or a.get("name") or ""): a.get("content", "") for a in metas}
    g["title"] = meta.get("og:title") or ""
    g["summary"] = meta.get("og:description") or meta.get("description") or ""
    g["cover"] = meta.get("og:image") or ""
    h1 = re.search(r'<h1[^>]*class="game_title"[^>]*>(.*?)</h1>', text, re.S)
    if h1:
        g["title"] = _text(h1.group(1)) or g["title"]
    d = _Description()
    try:
        d.feed(text)
    except Exception:          # a broken page: no description, the rest still works
        pass
    g["description"] = d.text()[:3000]

    # the "More information" table
    info = {}
    panel = re.search(r'class="game_info_panel_widget[^"]*"[^>]*>(.*?)</table>', text, re.S)
    if panel:
        for row in re.findall(r"<tr>(.*?)</tr>", panel.group(1), re.S):
            cells = [_text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)]
            if len(cells) >= 2:
                info[cells[0]] = cells[1]
    g["author"] = ", ".join(_list(info.get("Author") or info.get("Authors") or ""))
    g["genres"] = _list(info.get("Genre", ""))
    g["genre"] = ", ".join(g["genres"])
    g["tags"] = _list(info.get("Tags", ""))
    g["inputs"] = _list(info.get("Inputs", ""))
    g["players"] = info.get("Player count", "")
    g["multiplayer"] = _list(info.get("Multiplayer", ""))
    g["made_with"] = _list(info.get("Made with", ""))
    g["platforms"] = _list(info.get("Platforms", ""))
    g["session"] = info.get("Average session", "")
    r = re.search(r"Rated ([\d.]+) out of 5 stars \((\d+) total ratings", info.get("Rating", ""))
    g["rating"], g["ratings"] = (float(r.group(1)), int(r.group(2))) if r else (None, 0)

    # its maker marked it adult: itch.io asks visitors for their birthdate first
    g["adult"] = "content_warning_widget" in text
    m = re.search(r'"min_price":(\d+)', text)
    g["min_price"] = int(m.group(1)) if m else 0
    g["screenshots"] = re.findall(r'<a href="(https://img\.itch\.zone/[^"]+)" data-image_lightbox', text)[:4]

    # the files, as the download section lists them
    files = []
    for chunk in re.split(r'<div class="upload">', text)[1:]:
        chunk = chunk.split("</div></div></div>", 1)[0][:3000]     # where each file's block ends
        name = None
        for tag in re.findall(r"<strong\b[^>]*>", chunk):
            a = _attrs(tag)
            if "name" in a.get("class", "").split():
                name = a.get("title")
                break
        if not name:
            continue
        size = re.search(r'class="file_size"[^>]*>\s*<span>([^<]+)</span>', chunk)
        files.append({"name": name, "size": size.group(1).strip() if size else "",
                      "paid_only": "if you pay" in chunk,
                      "demo": bool(re.search(r'class="[^"]*demo', chunk))})
    g["files"] = files

    # a browser game's player, and the size the page shows it at
    m = PLAYER.search(text)
    g["player"] = ("https:" + m.group(0) if m.group(0).startswith("//") else m.group(0)) if m else None
    g["player_size"] = None
    embed = re.search(r'id="html_embed_\d+"(.{0,4000})', text, re.S)
    if embed:
        s = re.search(r"width:\s*(\d+)px;\s*height:\s*(\d+)px", embed.group(1))
        if s:
            g["player_size"] = [int(s.group(1)), int(s.group(2))]
    return g


def size_bytes(text):
    """'256 kB' -> 262144 (the page's file sizes); None when it doesn't say."""
    m = re.match(r"([\d.]+)\s*([kmg]?)b", (text or "").strip(), re.I)
    if not m:
        return None
    return int(float(m.group(1)) * {"": 1, "k": 1 << 10, "m": 1 << 20, "g": 1 << 30}[m.group(2).lower()])


def rom_system(filename, feeds, size=None):
    """The system a file is a ROM for, by its extension, or None. .md and .bin
    are also other things (Markdown, any binary): they count only for games
    from a Mega Drive feed, and never when tiny or named like a document."""
    name = os.path.basename(filename.lower())
    ext = os.path.splitext(name)[1]
    if DOC_NAME.search(name) or (size is not None and size < ROM_MIN):
        return None
    if ext in (".md", ".bin"):
        return "md" if any(BIN_FEEDS.search(f) for f in feeds) else None
    return EXT_SYSTEM.get(ext)


def best_rom(files, feeds):
    """(system, file) for the best ROM among files, or (None, None)."""
    found = {}
    for f in files:
        if f.get("paid_only"):
            continue
        sid = rom_system(f["name"], feeds, size_bytes(f.get("size")))
        if sid and sid not in found:
            found[sid] = f
    for sid in PREFER:
        if sid in found:
            return sid, found[sid]
    return None, None


def is_free(g, feed_price=""):
    return g.get("min_price", 0) == 0 and not re.search(r"[1-9]", feed_price or "0")


# ---- uploads, through the API (needs the key) -----------------------------------------
def uploads(fetch, cache, game_id, download_key_id=None):
    """The game's files: [{id, filename, size, type, demo, updated}]."""
    key = "%s:%s" % (game_id, download_key_id or "")
    hit = cache.get(key)
    if hit and time.time() - hit["at"] < UPLOADS_DAYS * 86400:
        return hit["uploads"]
    params = {"download_key_id": download_key_id} if download_key_id else {}
    out = fetch.api("/games/%d/uploads" % game_id, **params)
    ups = []
    for u in pick(out, "uploads", default=[]) or []:
        ups.append({"id": pick(u, "id"), "filename": pick(u, "filename", default=""),
                    "display": pick(u, "display_name", "displayName", default=""),
                    "size": pick(u, "size", default=0) or 0, "type": pick(u, "type", default="default"),
                    "demo": bool(pick(u, "demo", default=False)),
                    "updated": pick(u, "updated_at", "updatedAt", default="")})
    cache[key] = {"at": time.time(), "uploads": ups}
    return ups


def download_url(fetch, upload_id, download_key_id=None):
    """Where the API sends a download (it answers with a redirect)."""
    params = {"api_key": fetch.key}
    if download_key_id:
        params["download_key_id"] = download_key_id
    return API + "/uploads/%d/download?%s" % (upload_id, urlencode(params))


def zip_roms(fetch, cache, upload, feeds, download_key_id=None):
    """The ROMs inside a zip upload: [(system, inner path)]. Cached by upload
    and its date, so each zip is fetched once."""
    key = "%s:%s" % (upload["id"], upload.get("updated", ""))
    if key in cache:
        return [tuple(x) for x in cache[key]]
    if not upload.get("size") or upload["size"] > ZIP_MAX:
        return []
    data = fetch.get(download_url(fetch, upload["id"], download_key_id), "api", binary=True)
    found = []
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for info in z.infolist():
                if info.is_dir() or "__MACOSX" in info.filename:
                    continue
                sid = rom_system(info.filename, feeds, info.file_size)
                if sid:
                    found.append((sid, info.filename))
    except zipfile.BadZipFile:
        pass
    cache[key] = found
    return found


def attach_uploads(fetch, caches, g, feeds, download_key_id=None):
    """With the key: the upload ID of the game's ROM (direct, or a zip with a
    ROM in it), or an HTML upload for a game we own. Fills g["file"]."""
    ups = uploads(fetch, caches["uploads"], g["id"], download_key_id)
    # the page shows a file's display name when it has one, else its file name
    by_name = {}
    for u in ups:
        by_name.setdefault(u["filename"], u)
        if u.get("display"):
            by_name.setdefault(u["display"], u)
    f = g.get("file")
    if f and f["name"] in by_name:
        u = by_name[f["name"]]
        f.update({"name": u["filename"], "upload_id": u["id"], "size": u["size"]})
        return True
    # a ROM the page names by its display name, or one inside a zip
    roms = [(rom_system(u["filename"], feeds, u["size"] or None), u) for u in ups
            if not u["demo"] or download_key_id]
    for sid in PREFER:
        for s, u in roms:
            if s == sid:
                g["system"], g["file"] = sid, {"name": u["filename"], "upload_id": u["id"], "size": u["size"]}
                return True
    for u in ups:
        if u["filename"].lower().endswith(".zip") and u["type"] == "default" and not NOT_ROM_ZIP.search(u["filename"]):
            inner = zip_roms(fetch, caches["zips"], u, feeds, download_key_id)
            for sid in PREFER:
                hit = next((p for s, p in inner if s == sid), None)
                if hit:
                    g["system"] = sid
                    g["file"] = {"name": u["filename"], "upload_id": u["id"], "size": u["size"], "inner": hit}
                    return True
    return False


# ---- artwork --------------------------------------------------------------------------
def _ext(url, default=".png"):
    ext = os.path.splitext(urlparse(url).path)[1].lower()
    return ext if ext in (".png", ".jpg", ".jpeg", ".gif", ".webp") else default


def _tag(url):
    """A short tag for an image's address: a new cover gets new file names."""
    return hashlib.sha1(url.encode()).hexdigest()[:8]


def save_image(fetch, url, path):
    if os.path.exists(path):
        return True
    try:
        data = fetch.get(url, "image", binary=True)
    except (HTTPError, URLError, OSError, ValueError) as e:
        log("  image %s: %s" % (url, e))
        return False
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)
    return True


def make_art(g, art_dir, fetch):
    """cover (at most 800 px), tile (16:9, for the rows) and fanart (1920x1080,
    from the first screenshot). Without Pillow, the images as itch.io has
    them. Paths relative to the data folder."""
    try:
        from PIL import Image, ImageFilter
    except ImportError:
        Image = ImageFilter = None
    gid, out = g["id"], {}
    jobs = []
    if g.get("cover"):
        t = "%d-%s" % (gid, _tag(g["cover"]))
        jobs += [("cover", g["cover"], t + "-cover", None), ("tile", g["cover"], t + "-tile.jpg", (1280, 720))]
    if g.get("screenshots"):
        url = g["screenshots"][0]
        jobs.append(("fanart", url, "%d-%s-fanart.jpg" % (gid, _tag(url)), (1920, 1080)))
    for kind, url, name, size in jobs:
        if kind == "cover":                         # its own type: PNG stays PNG, crisp
            have = [n for n in os.listdir(art_dir) if n.startswith(name + ".")]
            if have:
                out[kind] = os.path.join(art_dir, have[0])
                continue
        elif os.path.exists(os.path.join(art_dir, name)):
            out[kind] = os.path.join(art_dir, name)
            continue
        raw = os.path.join(art_dir, "%s.src%s" % (name, _ext(url)))
        if not save_image(fetch, url, raw):
            continue
        try:
            if not Image:
                if kind == "cover":                 # no Pillow: the image as it is
                    path = os.path.join(art_dir, name + _ext(url))
                    os.replace(raw, path)
                    out[kind] = path
                continue
            with Image.open(raw) as im:
                im.seek(0)                          # an animated GIF: its first frame
                rgb = im.convert("RGB")
            if kind == "cover":
                small = rgb.width <= 800 and rgb.height <= 800
                if not small:
                    rgb.thumbnail((800, 800), Image.LANCZOS)
                path = os.path.join(art_dir, name + (".png" if small else ".jpg"))
                rgb.save(path, **({} if small else {"quality": 90}))
            else:
                path = os.path.join(art_dir, name)
                _backdrop(Image, ImageFilter, rgb, size).save(path, quality=86)
            out[kind] = path
        except Exception as e:                       # a broken image: go without
            log("  %s for %s: %s" % (kind, gid, e))
        finally:
            if os.path.exists(raw) and (Image or kind != "cover"):
                os.remove(raw)
    out.setdefault("tile", out.get("cover"))
    out.setdefault("fanart", out.get("tile"))
    return {k: os.path.relpath(v, os.path.dirname(art_dir)) for k, v in out.items() if v}


def _backdrop(Image, ImageFilter, im, size):
    """The picture whole, centred, over a blurred, darkened copy of itself
    that fills `size`. Enlarged two times or more, it's enlarged in whole
    steps with nearest-neighbour, so pixel art stays crisp."""
    W, H = size
    bg = im.resize((max(1, W // 8), max(1, H // 8)), Image.BILINEAR)
    bg = bg.filter(ImageFilter.GaussianBlur(3)).resize((W, H), Image.BILINEAR)
    bg = Image.eval(bg, lambda v: int(v * 0.45))
    w, h = im.size
    scale = min(W / w, H / h)
    if scale >= 2:
        n = int(scale)
        fg = im.resize((w * n, h * n), Image.NEAREST)
    else:
        fg = im.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.LANCZOS)
    bg.paste(fg, ((W - fg.width) // 2, (H - fg.height) // 2))
    return bg


# ---- the run ---------------------------------------------------------------------------
def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def excluded(g, cfg):
    if cfg.get("hide_adult") and g.get("adult"):
        return True
    ex = {str(x).strip().lower() for x in cfg["exclude"]}
    if str(g.get("id")) in ex or g.get("url", "").lower().rstrip("/") in ex:
        return True
    bad = {t.strip().lower() for t in cfg["exclude_tags"]}
    return bool(bad & {t.lower() for t in g.get("tags", [])})


def get_page(fetch, pages, url, updated):
    """A game's page, parsed, from the cache when the feed says it's unchanged."""
    hit = pages.get(url)
    fresh = hit and time.time() - hit["at"] < PAGE_DAYS * 86400
    if fresh and (updated in ("", hit.get("feed_updated"))):     # "": not from a feed (My library)
        return hit["game"]
    try:
        game = parse_page(fetch.get(url), url)
    except (RateLimited, Budget):
        return hit["game"] if hit else None
    except (HTTPError, URLError, OSError) as e:
        log("  %s: %s" % (url, e))
        if isinstance(e, HTTPError) and e.code in (404, 410):
            pages.pop(url, None)
            return None
        return hit["game"] if hit else None
    if game.get("id"):
        pages[url] = {"at": time.time(), "feed_updated": updated, "game": game}
    return game


def _drawable(ch):
    o = ord(ch)
    return o < 0x0590 or 0x1D00 <= o < 0x2E80


def tv_text(s, lines=False):
    """The text without the characters the TV can't draw. Arctic Fuse 2's font
    (Inter) has Latin, Greek, Cyrillic and the common symbols, but no Chinese,
    Japanese, Korean, Thai, Hebrew, Arabic or emoji: those show as boxes."""
    if not s or all(_drawable(c) or c == "\n" for c in s):
        return s or ""
    s = "".join(c if _drawable(c) or c == "\n" else " " for c in s)
    s = re.sub(r"\(\s*\)|\[\s*\]", " ", s)
    if lines:
        s = "\n".join(re.sub(r"[ \t]+", " ", x).strip() for x in s.split("\n"))
        return re.sub(r"\n{3,}", "\n\n", s).strip()
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"(?:\s*[-|:/\u00b7]\s*){2,}", " - ", s)     # "A  -  - B" left by a removed word
    return s.strip(" -|:/\u00b7,")


def _from_url(url, part):
    """A name from the game's address when its own can't be drawn:
    https://maker.itch.io/castle-evil -> "Castle Evil" (part "path") or "maker" ("host")."""
    u = urlsplit(url or "")
    if part == "host":
        return u.netloc.split(".")[0] if u.netloc.endswith(".itch.io") else ""
    slug = u.path.rstrip("/").rsplit("/", 1)[-1]
    return " ".join(w.capitalize() for w in re.split(r"[-_]+", slug) if w)


def entry(g, kind, rank, feeds, price):
    """A game as catalog.json has it (without its art yet)."""
    title = tv_text(g["title"])
    if not re.search(r"\w", re.sub(r"\([^)]*\)|\[[^\]]*\]", "", title)):     # nothing, or only "(Game Boy)"
        title = _from_url(g["url"], "path") or g["title"]
    author = tv_text(g["author"])
    if g["author"] and not re.search(r"\w", author):
        author = _from_url(g["url"], "host") or g["author"]
    return {
        "id": g["id"], "kind": kind, "title": title, "url": g["url"], "author": author,
        "summary": tv_text(g["summary"]), "description": tv_text(g["description"], lines=True), "genre": g["genre"],
        "genres": g.get("genres") or _list(g.get("genre", "")),
        "tags": g["tags"], "inputs": g["inputs"], "players": g["players"],
        "multiplayer": g["multiplayer"], "made_with": g["made_with"], "session": g.get("session", ""),
        "rating": g["rating"], "ratings": g["ratings"], "price": price or ("$0.00" if g["min_price"] == 0 else ""),
        "free": g["min_price"] == 0 and not re.search(r"[1-9]", price or "0"),
        "rank": rank, "feeds": sorted(feeds), "adult": bool(g.get("adult")),
        "cover_url": g.get("cover"), "screenshots": g.get("screenshots", []),
    }


def collect_feed_games(fetch, cfg, pages, caches, cache_dir, limit):
    """Homebrew and browser games from the feeds."""
    seen = {}       # url -> {"rank", "feeds", "price", "updated", "browser"}
    rank = 0
    for kind, feeds, npages in (("rom", cfg["feeds"], cfg["pages"]),
                                ("web", cfg["browser_feeds"], cfg["browser_pages"])):
        lists = []
        for name in feeds:
            items = read_feed(fetch, name, npages, cache_dir)
            log("feed %-28s %d games" % (name, len(items)))
            lists.append((name, items[:limit] if limit else items))
        # feeds take turns, so the top of every feed comes before the rest of any one
        for i in range(max((len(x) for _, x in lists), default=0)):
            for name, items in lists:
                if i < len(items):
                    link, _title, price, updated = items[i]
                    s = seen.get(link)
                    if not s:
                        s = seen[link] = {"rank": rank, "feeds": set(), "price": price,
                                          "updated": updated, "kinds": set()}
                        rank += 1
                    s["feeds"].add(name)
                    s["kinds"].add(kind)

    games, per_system, n_web = [], {}, 0
    for link, s in sorted(seen.items(), key=lambda kv: kv[1]["rank"]):
        g = get_page(fetch, pages, link, s["updated"])
        if not g or not g.get("id") or excluded(g, cfg):
            continue
        free = is_free(g, s["price"])
        if not free and not cfg["paid"]:
            continue
        added = False
        if "rom" in s["kinds"] or any(rom_system(f["name"], s["feeds"]) for f in g["files"]):
            sid, f = best_rom(g["files"], s["feeds"])
            e = entry(g, "rom", s["rank"], s["feeds"], s["price"])
            e["system"], e["file"] = sid, (dict(f) if f else None)
            ok = sid is not None
            if fetch.key and free and not fetch.stopped:
                try:
                    ok = attach_uploads(fetch, caches, e, s["feeds"]) or ok
                except (RateLimited, Budget):
                    pass
                except (HTTPError, URLError, OSError, ValueError) as err:
                    log("  uploads of %s: %s" % (g["title"], err))
            if ok and e.get("system") and per_system.get(e["system"], 0) < cfg["max_per_system"]:
                per_system[e["system"]] = per_system.get(e["system"], 0) + 1
                games.append(e)
                added = True
        if not added and "web" in s["kinds"] and g.get("player") and free and n_web < cfg["max_browser"]:
            web_ok = (any(GAMEPAD_INPUTS.search(x) for x in g["inputs"]) or
                      any(WEB_ENGINES.search(x) for x in g["made_with"] + sorted(s["feeds"])))
            if web_ok:
                e = entry(g, "web", s["rank"], s["feeds"], s["price"])
                e["player"], e["player_size"] = g["player"], g["player_size"]
                games.append(e)
                n_web += 1
    return games


def collect_library(fetch, cfg, pages, caches):
    """Games we own that run here (Stage 3): ROMs, and HTML games with gamepad
    support, each with the download key that lets us fetch them."""
    keys, page = [], 1
    while page <= LIBRARY_PAGE_MAX:
        out = fetch.api("/profile/owned-keys", page=page)
        got = pick(out, "owned_keys", "ownedKeys", default=[]) or []
        keys += got
        per = pick(out, "per_page", "perPage", default=50) or 50
        if len(got) < per:
            break
        page += 1
    log("library: %d games owned" % len(keys))
    found = []
    for k in keys:
        game = pick(k, "game", default={}) or {}
        gid = pick(game, "id") or pick(k, "game_id", "gameId")
        kid = pick(k, "id")
        url = pick(game, "url", default="")
        if not gid or not kid:
            continue
        if pick(game, "classification", default="game") not in ("game", None):
            continue
        if excluded({"id": gid, "url": url, "tags": []}, cfg):
            continue
        try:
            ups = uploads(fetch, caches["uploads"], gid, kid)
        except (RateLimited, Budget):
            hit = caches["uploads"].get("%s:%s" % (gid, kid))
            if not hit:
                continue
            ups = hit["uploads"]
        except (HTTPError, URLError, OSError, ValueError) as e:
            log("  uploads of %s: %s" % (pick(game, "title", default=gid), e))
            continue
        feeds = []
        rom = next(((rom_system(u["filename"], feeds, u["size"] or None), u) for u in ups
                    if rom_system(u["filename"], feeds, u["size"] or None)), None)
        web = next((u for u in ups if u["type"] == "html"), None)
        zips = [u for u in ups if u["filename"].lower().endswith(".zip") and u["type"] == "default"
                and not NOT_ROM_ZIP.search(u["filename"])]
        if not rom and not web and not zips:
            continue
        g = get_page(fetch, pages, url, "") if url else None
        if not g:
            g = {"id": gid, "url": url, "title": pick(game, "title", default=""),
                 "author": pick(pick(game, "user", default={}), "display_name", "displayName", "username", default=""),
                 "summary": pick(game, "short_text", "shortText", default=""), "description": "",
                 "genre": "", "genres": [], "tags": [], "inputs": [], "players": "", "multiplayer": [], "made_with": [],
                 "rating": None, "ratings": 0, "min_price": 0,
                 "cover": pick(game, "cover_url", "coverUrl", default=""), "screenshots": []}
        e = entry(g, "rom", 0, feeds, "")
        e["owned"] = kid
        e["free"] = True                     # it's ours: it downloads
        if rom:
            sid, u = rom
            e["system"], e["file"] = sid, {"name": u["filename"], "upload_id": u["id"], "size": u["size"]}
        elif zips:
            try:
                if not attach_uploads(fetch, caches, e, feeds, kid):
                    e = None
            except (RateLimited, Budget, HTTPError, URLError, OSError, ValueError):
                e = None
            if e is None and not web:
                continue
        if (e is None or not e.get("system")) and web:
            if not (any(GAMEPAD_INPUTS.search(x) for x in g["inputs"]) or
                    any(WEB_ENGINES.search(x) for x in g.get("made_with", []))):
                continue
            e = entry(g, "web", 0, feeds, "")
            e["owned"], e["free"] = kid, True
            embed = pick(game, "embed", default={}) or {}
            e["file"] = {"name": web["filename"], "upload_id": web["id"], "size": web["size"], "html": True}
            e["player"] = g.get("player")
            e["player_size"] = ([pick(embed, "width"), pick(embed, "height")]
                                if pick(embed, "width") else g.get("player_size"))
        if e and (e.get("system") or e["kind"] == "web") and not excluded(e, cfg):
            found.append(e)
    return found


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", default="/storage/itch-games", help="where the catalog, art, cache and settings live")
    ap.add_argument("--limit", type=int, default=0, help="only the first N games of each feed (for testing)")
    ap.add_argument("--max-requests", type=int, help="most requests to itch.io this run")
    args = ap.parse_args()

    data = args.data
    cache_dir, art_dir = os.path.join(data, "cache"), os.path.join(data, "art")
    for d in (data, cache_dir, art_dir):
        os.makedirs(d, exist_ok=True)
    cfg = dict(DEFAULTS)
    cfg.update({k: v for k, v in load_json(os.path.join(data, "itch-games.json"), {}).items()
                if not k.startswith("_")})
    if args.max_requests is not None:
        cfg["max_requests"] = args.max_requests
    key = None
    try:
        with open(os.path.join(data, "api-key"), encoding="utf-8") as f:
            key = f.read().strip() or None
    except OSError:
        pass
    log("API key: %s" % ("yes" if key else "no (ROMs in zips, downloads and My library need one)"))

    started = time.time()
    fetch = Fetcher(cfg["max_requests"], key)
    pages = load_json(os.path.join(cache_dir, "pages.json"), {})
    caches = {"uploads": load_json(os.path.join(cache_dir, "uploads.json"), {}),
              "zips": load_json(os.path.join(cache_dir, "zips.json"), {})}
    old = load_json(os.path.join(data, "catalog.json"), {})

    try:
        games = collect_feed_games(fetch, cfg, pages, caches, cache_dir, args.limit)
        library = []
        if key and cfg["library"]:
            try:
                library = collect_library(fetch, cfg, pages, caches)
            except (RateLimited, Budget):
                library = [g for g in old.get("games", []) if g.get("owned")]
                log("library: kept the last list (%s)" % fetch.stopped)
            except (HTTPError, URLError, OSError, ValueError) as e:
                library = [g for g in old.get("games", []) if g.get("owned")]
                log("library: %s; kept the last list" % e)
    finally:
        save_json(os.path.join(cache_dir, "pages.json"), pages)
        save_json(os.path.join(cache_dir, "uploads.json"), caches["uploads"])
        save_json(os.path.join(cache_dir, "zips.json"), caches["zips"])

    # one entry per game: an owned copy wins over the shop's
    owned_ids = {g["id"] for g in library}
    games = library + [g for g in games if g["id"] not in owned_ids]
    for g in games:
        source = dict(g, cover=g.get("cover_url") or "", screenshots=g.get("screenshots") or [])
        g["art"] = make_art(source, art_dir, fetch)
        g.pop("cover_url", None)
    # art no game uses any more
    keep = {os.path.basename(p) for g in games for p in g["art"].values()}
    for name in os.listdir(art_dir):
        if name not in keep:
            try:
                os.remove(os.path.join(art_dir, name))
            except OSError:
                pass

    catalog = {
        "built": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "has_key": bool(key),
        "systems": {sid: {"name": n, "core": core} for sid, (n, _, core) in SYSTEMS.items()},
        "games": games,
    }
    save_json(os.path.join(data, "catalog.json"), catalog)
    count = {}
    for g in games:
        k = "library" if g.get("owned") else (g.get("system") or g["kind"])
        count[k] = count.get(k, 0) + 1
    log("catalog: %d games (%s) in %.0f s, %d requests left%s" % (
        len(games), ", ".join("%s %d" % kv for kv in sorted(count.items())), time.time() - started,
        fetch.left, "; stopped early: " + fetch.stopped if fetch.stopped else ""))


if __name__ == "__main__":
    sys.exit(main())
