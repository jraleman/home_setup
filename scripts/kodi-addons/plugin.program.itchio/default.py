"""itch.io on the TV: rows on the Games menu, a Browse screen, and each game's page.

The catalog is built on the Pi by scripts/itch-games/build-itch-games.py
(daily) into /storage/itch-games/catalog.json, with its artwork, so the TV
never waits on itch.io to show the shelf. This add-on reads it:

    ?row=homebrew    Homebrew: console games, the systems taking turns
    ?row=browser     Play in browser: browser games that work with a gamepad
    ?view=browse     the whole shelf: Ready to play, by system, My library, by genre,
                     two players or more, search

Both rows start with the games on this TV (last played first), then the ones
you own on itch.io, then the rest, so neither is ever empty (Arctic Fuse 2
shows a "No Results" card in an empty row). ?row=ready and ?row=library, the
two alone, still work.

OK on a game plays it: a ROM is downloaded first (once) into
/storage/emulators/itch.io/<system>/ with its cover, then RetroPlayer plays it
with that system's emulator (installed when missing), so Kodi never asks
which. A browser game hands over to webplay.py, which stops Kodi, runs the
game full screen in Chromium and always starts Kodi again. A paid game opens
its page, where Buy shows a QR code for its itch.io page: nothing is bought
on the TV. The context menu (long OK) has the page, Remove and Buy.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from urllib.parse import parse_qsl, urlencode

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

ADDON = xbmcaddon.Addon()
PATH = ADDON.getAddonInfo("path")
sys.path.insert(0, os.path.join(PATH, "resources", "lib"))

import itchapi  # noqa: E402
import qr  # noqa: E402

BASE = sys.argv[0] if sys.argv and sys.argv[0].startswith("plugin://") else "plugin://plugin.program.itchio/"
HANDLE = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].lstrip("-").isdigit() else -1
ARGS = dict(parse_qsl(sys.argv[2][1:])) if len(sys.argv) > 2 else {}
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))

DATA = "/storage/itch-games"                  # the builder's folder
CATALOG = os.path.join(DATA, "catalog.json")
WEB_GAMES = os.path.join(DATA, "web")         # browser games we own, downloaded
ROMS = "/storage/emulators/itch.io"           # also a Games source: All games shows them
STATE = os.path.join(PROFILE, "downloads.json")
WEBPLAY = os.path.join(PATH, "resources", "lib", "webplay.py")
PLAYER_DIR = os.path.join(PATH, "resources", "web-player")
IMAGE = "livingroom-web-player"
PLAY_UNIT = "livingroom-play"
BUILD_UNIT = "livingroom-web-build"
DOCKERS = ["/storage/.kodi/addons/service.system.docker/bin/docker", "/usr/bin/docker"]
RELOAD = "ItchIO.Reload"                      # Home's property: rows read again when it changes
ROW_MAX = 50
PAGE_XML = "script-itchio-game.xml"
# what a ROM inside a zip can be called (the builder's systems)
ROM_EXTS = (".gb", ".gbc", ".cgb", ".gba", ".nes", ".sfc", ".smc", ".md", ".gen", ".smd", ".bin", ".sms", ".gg")
PLAY, REMOVE, BUY, CLOSE = 10, 11, 12, 13


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("[itchio] %s" % msg, level)


def notify(msg, heading="itch.io", ms=5000):
    xbmcgui.Dialog().notification(heading, msg, os.path.join(PATH, "icon.png"), ms)


def rpc(method, **params):
    reply = json.loads(xbmc.executeJSONRPC(json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})))
    return reply.get("result")


def url(**kw):
    return BASE + "?" + urlencode(kw)


# ---- what we know ---------------------------------------------------------------------
def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


_catalog = None


def catalog():
    global _catalog
    if _catalog is None:
        _catalog = load_json(CATALOG, {"games": [], "systems": {}})
    return _catalog


def systems():
    return catalog().get("systems", {})


_downloads = None


def downloads():
    """{game id: {path, system, title, cover, at, played, kind, game}} for this TV.
    Read once per run; callers that change it save a copy."""
    global _downloads
    if _downloads is None:
        _downloads = load_json(STATE, {})
    return json.loads(json.dumps(_downloads))


def save_downloads(d):
    global _downloads
    save_json(STATE, d)
    _downloads = d
    xbmcgui.Window(10000).setProperty(RELOAD, str(time.time()))


def find(gid):
    """A game by ID: from the catalog, or from what we downloaded (a game can
    leave itch.io's feeds and still be on the TV)."""
    gid = str(gid)
    for g in catalog().get("games", []):
        if str(g["id"]) == gid:
            return g
    d = downloads().get(gid)
    return d.get("game") if d else None


def art(g):
    a = {k: os.path.join(DATA, v) for k, v in (g.get("art") or {}).items()}
    d = downloads().get(str(g["id"]))
    if d and d.get("cover") and not os.path.exists(a.get("cover", "")):
        a = {"cover": d["cover"], "tile": d["cover"], "fanart": d["cover"]}
    return a


def system_name(g):
    if g.get("kind") == "web":
        return "Browser"
    return systems().get(g.get("system"), {}).get("name", "")


def max_players(g):
    """How many can play at once: the page's player count, else its tags."""
    nums = [int(n) for n in re.findall(r"\d+", g.get("players") or "")]
    if nums:
        return max(nums)
    words = " ".join(g.get("tags", []) + g.get("multiplayer", [])).lower()
    if "local multiplayer" in words or "local co-op" in words or "co-op" in words:
        return 2
    return 1


def players_text(g):
    p = (g.get("players") or "").replace(" - ", "–")
    if p:
        return "%s player%s" % (p, "" if p == "1" else "s")
    return "2+ players" if max_players(g) > 1 else ""


def pads_text(g):
    """Which controllers work: every pad in the house and the phones, for
    ROMs (RetroPlayer); for a browser game, what its page lists."""
    if g.get("kind") != "web":
        return "Any controller, and phones as gamepads"
    pads = [x for x in g.get("inputs", []) if re.search(r"gamepad|controller|joy", x, re.I)]
    if not pads and re.search(r"pico-?8|tic-?80", " ".join(g.get("made_with", []) + g.get("feeds", [])), re.I):
        pads = ["Gamepad (any)"]
    return ", ".join(pads) or "Keyboard only"


def price_text(g):
    if g.get("owned"):
        return "In your library"
    if g.get("free"):
        return "Free"
    return g.get("price") or "Paid"


def plot(g):
    bits = ["On this TV" if str(g["id"]) in downloads() else "", system_name(g), players_text(g),
            g.get("genre"), price_text(g), "18+" if g.get("adult") else ""]
    line = "  ·  ".join(b for b in bits if b)
    summary = g.get("summary") or ""
    by = ("by %s" % g["author"]) if g.get("author") else ""
    return "[B]%s[/B][CR]%s%s" % (line, summary, ("[CR][I]%s[/I]" % by) if by else "")


def list_item(g):
    li = xbmcgui.ListItem(label=g["title"], label2=system_name(g))
    a = art(g)
    li.setArt({"thumb": a.get("tile", ""), "landscape": a.get("tile", ""), "poster": a.get("cover", ""),
               "icon": a.get("cover", ""), "fanart": a.get("fanart", "")})
    tag = li.getVideoInfoTag()
    tag.setTitle(g["title"])
    tag.setPlot(plot(g))
    if game_genres(g):
        tag.setGenres(game_genres(g))
    if g.get("author"):
        tag.setStudios([g["author"]])
    if g.get("rating"):
        tag.setRating(float(g["rating"]) * 2, int(g.get("ratings") or 0), "itch.io", True)
    li.setProperty("IsPlayable", "false")
    gid = g["id"]
    menu = [("About this game", "RunPlugin(%s)" % url(action="page", id=gid))]
    if str(gid) in downloads():
        menu.append(("Remove from the TV", "RunPlugin(%s)" % url(action="remove", id=gid)))
    if not g.get("owned"):
        menu.append(("Buy or support (QR code)", "RunPlugin(%s)" % url(action="buy", id=gid)))
    li.addContextMenuItems(menu)
    return li


def add_games(games):
    for g in games:
        xbmcplugin.addDirectoryItem(HANDLE, url(action="play", id=g["id"]), list_item(g), isFolder=False)


def add_folder(label, sub, icon="", **kw):
    li = xbmcgui.ListItem(label=label, label2=sub)
    li.setArt({"icon": icon or "DefaultFolder.png", "thumb": icon or "DefaultFolder.png"})
    li.getVideoInfoTag().setPlot(sub)
    xbmcplugin.addDirectoryItem(HANDLE, url(**kw), li, isFolder=True)


# ---- rows and folders -----------------------------------------------------------------------
def ready_games():
    have = downloads()
    out = []
    for gid, d in sorted(have.items(), key=lambda kv: -(kv[1].get("played") or kv[1].get("at") or 0)):
        if d.get("kind") == "rom" and not os.path.exists(d.get("path", "")):
            continue
        g = find(gid)
        if g:
            out.append(g)
    return out


def homebrew_games(system=None):
    """Console games not downloaded yet; the systems take turns, each in
    itch.io's order (most popular first)."""
    have = downloads()
    by_sys = {}
    for g in catalog().get("games", []):
        if g["kind"] != "rom" or g.get("owned") or str(g["id"]) in have:
            continue
        if system and g.get("system") != system:
            continue
        by_sys.setdefault(g["system"], []).append(g)
    lists = sorted(by_sys.values(), key=lambda gs: min(x["rank"] for x in gs))
    out = []
    for i in range(max((len(x) for x in lists), default=0)):
        out += [gs[i] for gs in lists if i < len(gs)]
    return out


def browser_games():
    return [g for g in catalog().get("games", []) if g["kind"] == "web" and not g.get("owned")]


def library_games():
    return [g for g in catalog().get("games", []) if g.get("owned")]


def mine_first(kind, rest, system=None):
    """Games of this kind on this TV first (last played first), then the ones
    you own, then rest."""
    here = [g for g in ready_games() if g["kind"] == kind]
    ids = {g["id"] for g in here}
    owned = [g for g in library_games() if g["kind"] == kind and g["id"] not in ids]
    ids |= {g["id"] for g in owned}
    out = here + owned + [g for g in rest if g["id"] not in ids]
    return [g for g in out if g.get("system") == system] if system else out


def homebrew_row(system=None):
    return mine_first("rom", homebrew_games(system), system)


def browser_row():
    return mine_first("web", browser_games())


def row(name):
    games = {"ready": ready_games, "homebrew": homebrew_row, "browser": browser_row,
             "library": library_games}[name]()
    add_games(games[:ROW_MAX])
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def games_text(n):
    return "1 game" if n == 1 else "%d games" % n


def browse():
    games = catalog().get("games", [])
    ready = ready_games()
    if ready:
        add_folder("Ready to play", "%d downloaded to this TV" % len(ready), view="list", list="ready")
    counts = {}
    for g in homebrew_row():
        counts[g["system"]] = counts.get(g["system"], 0) + 1
    for sid, info in systems().items():
        if counts.get(sid):
            add_folder(info["name"], games_text(counts[sid]), view="system", system=sid)
    web = browser_row()
    if web:
        add_folder("Play in browser", "%d games that work with a gamepad" % len(web), view="list", list="browser")
    lib = library_games()
    if lib:
        add_folder("My library", "%d of your games run here" % len(lib), view="list", list="library")
    together = [g for g in games if max_players(g) > 1]
    if together:
        add_folder("Two players or more", "%d games to play together" % len(together), view="together")
    add_folder("By genre", "Platformers, puzzles, shooters…", view="genres")
    add_folder("Search", "Find a game by name", icon="DefaultAddonsSearch.png", view="search")
    if not catalog().get("has_key"):
        li = xbmcgui.ListItem(label="Downloads need an itch.io API key",
                              label2="See the itch.io add-on's README")
        li.getVideoInfoTag().setPlot("Put the key from itch.io -> Settings -> API keys in "
                                     "/storage/itch-games/api-key, then run the builder again.")
        xbmcplugin.addDirectoryItem(HANDLE, url(action="nokey"), li, isFolder=False)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def game_genres(g):
    return g.get("genres") or [x.strip() for x in (g.get("genre") or "").split(",") if x.strip()]


def genres():
    found = {}
    for g in catalog().get("games", []):
        for name in game_genres(g):
            found[name] = found.get(name, 0) + 1
    for name, n in sorted(found.items(), key=lambda kv: -kv[1]):
        add_folder(name, games_text(n), view="genre", genre=name)
    xbmcplugin.endOfDirectory(HANDLE)


def listing(view):
    games = catalog().get("games", [])
    if view == "system":
        found = homebrew_row(ARGS.get("system"))
    elif view == "list":
        found = {"ready": ready_games, "browser": browser_row, "library": library_games}[ARGS["list"]]()
    elif view == "together":
        found = sorted((g for g in games if max_players(g) > 1), key=lambda g: g["rank"])
    elif view == "genre":
        found = [g for g in games if ARGS.get("genre") in game_genres(g)]
    elif view == "search":
        text = ARGS.get("q") or xbmcgui.Dialog().input("Search itch.io games")
        if not text:
            xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
            return
        words = text.lower().split()
        found = [g for g in games if all(w in (g["title"] + " " + g.get("author", "")).lower() for w in words)]
    else:
        found = []
    add_games(found)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


# ---- downloading -------------------------------------------------------------------------------
def safe(name):
    s = re.sub(r'[\\/:*?"<>|]+', " ", name).strip(" .")
    return re.sub(r"\s+", " ", s)[:80] or "game"


def need_key():
    xbmcgui.Dialog().ok("itch.io", "Downloading games needs an itch.io API key.[CR][CR]"
                        "On itch.io: Settings -> API keys -> Generate new API key. Put it in "
                        "/storage/itch-games/api-key on the TV, then run the builder again "
                        "(see the itch.io add-on's README).")


def fetch(g, dest):
    """Download the game's file to dest, with a progress dialog. False if it
    was cancelled or failed (the dialog says why)."""
    try:
        api = itchapi.Api()
    except itchapi.NoKey:
        need_key()
        return False
    f = g["file"]
    progress = xbmcgui.DialogProgress()
    progress.create("itch.io", "Downloading %s…" % g["title"])

    def step(done, total):
        if progress.iscanceled():
            raise itchapi.Cancelled()
        if total:
            progress.update(int(done * 100 / total), "Downloading %s…[CR]%.1f of %.1f MB" % (
                g["title"], done / 1048576, total / 1048576))

    try:
        upload = f.get("upload_id") or api.find_upload(g["id"], f["name"], g.get("owned"))
        if not upload:
            raise ValueError("itch.io doesn't offer %s any more" % f["name"])
        api.download(upload, dest, g.get("owned"), step)
        return True
    except itchapi.Cancelled:
        return False
    except Exception as e:            # network, API, disk: say so, never with the key's URL
        log("download of %s failed: %s" % (g["title"], type(e).__name__ + ": " + str(e)[:200]), xbmc.LOGWARNING)
        xbmcgui.Dialog().ok("itch.io", "Couldn't download %s.[CR]%s" % (g["title"], str(e)[:200]))
        return False
    finally:
        progress.close()


def download_rom(g):
    """The ROM on this TV (downloaded now if needed): its path, or None."""
    if not itchapi.read_key():
        need_key()
        return None
    sysname = systems().get(g["system"], {}).get("name", g["system"])
    folder = os.path.join(ROMS, safe(sysname))
    os.makedirs(folder, exist_ok=True)
    stem = safe(g["title"])
    tmp = os.path.join(folder, ".download-%s" % g["id"])
    if not fetch(g, tmp):
        return None
    try:
        f = g["file"]
        inner = f.get("inner")
        if inner or zipfile.is_zipfile(tmp):
            with zipfile.ZipFile(tmp) as z:
                names = [n for n in z.namelist() if not n.endswith("/")]
                if not inner:              # a zip the builder didn't look into: its first ROM
                    want = os.path.splitext(f["name"])[1].lower()
                    inner = next((n for n in names if os.path.splitext(n)[1].lower() in ROM_EXTS), None)
                    if not inner and want in ROM_EXTS:
                        inner = names[0] if len(names) == 1 else None
                if not inner:
                    raise ValueError("no ROM inside %s" % f["name"])
                path = os.path.join(folder, stem + os.path.splitext(inner)[1].lower())
                with z.open(inner) as src, open(path, "wb") as dst:
                    shutil.copyfileobj(src, dst)
            os.remove(tmp)
        else:
            path = os.path.join(folder, stem + os.path.splitext(f["name"])[1].lower())
            os.replace(tmp, path)
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        if os.path.exists(tmp):
            os.remove(tmp)
        xbmcgui.Dialog().ok("itch.io", "Couldn't set up %s.[CR]%s" % (g["title"], e))
        return None
    # the cover next to it: the Games screen shows <name>.tbn as its picture
    cover = art(g).get("cover")
    tbn = os.path.splitext(path)[0] + ".tbn"
    if cover and os.path.exists(cover):
        shutil.copyfile(cover, tbn)
    d = downloads()
    d[str(g["id"])] = {"kind": "rom", "path": path, "system": g["system"], "title": g["title"],
                       "cover": tbn if os.path.exists(tbn) else "", "at": time.time(), "game": g}
    save_downloads(d)
    log("downloaded %s to %s" % (g["title"], path))
    return path



def download_web(g):
    """A browser game we own, unpacked under WEB_GAMES: the path of its page
    relative to WEB_GAMES, or None."""
    d = downloads().get(str(g["id"]))
    if d and d.get("kind") == "web" and os.path.exists(os.path.join(WEB_GAMES, d["page"])):
        return d["page"]
    if not itchapi.read_key():
        need_key()
        return None
    folder = os.path.join(WEB_GAMES, str(g["file"]["upload_id"]))
    os.makedirs(WEB_GAMES, exist_ok=True)
    tmp = folder + ".zip"
    if not fetch(g, tmp):
        return None
    try:
        shutil.rmtree(folder, ignore_errors=True)
        with zipfile.ZipFile(tmp) as z:
            for name in z.namelist():            # nothing may land outside the folder
                if name.startswith("/") or ".." in name.split("/"):
                    raise ValueError("unsafe path in the zip: %s" % name)
            z.extractall(folder)
        os.remove(tmp)
        pages = []
        for root, _dirs, files in os.walk(folder):
            if "index.html" in files:
                pages.append(os.path.join(root, "index.html"))
        if not pages:
            raise ValueError("no index.html in the game")
        page = os.path.relpath(min(pages, key=lambda p: p.count(os.sep)), WEB_GAMES)
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        shutil.rmtree(folder, ignore_errors=True)
        if os.path.exists(tmp):
            os.remove(tmp)
        xbmcgui.Dialog().ok("itch.io", "Couldn't set up %s.[CR]%s" % (g["title"], e))
        return None
    cover = art(g).get("cover", "")
    have = downloads()
    have[str(g["id"])] = {"kind": "web", "page": page, "dir": folder, "title": g["title"],
                          "cover": cover, "at": time.time(), "game": g}
    save_downloads(have)
    return page


def remove(gid, ask=True):
    have = downloads()
    d = have.get(str(gid))
    if not d:
        return
    if ask and not xbmcgui.Dialog().yesno("Remove %s?" % d["title"],
                                          "It's taken off this TV. Saved games stay, and it can be "
                                          "downloaded again.", nolabel="Keep it", yeslabel="Remove"):
        return
    for p in (d.get("path"), os.path.splitext(d.get("path") or "")[0] + ".tbn" if d.get("path") else None):
        if p and os.path.exists(p):
            os.remove(p)
    if d.get("dir"):
        shutil.rmtree(d["dir"], ignore_errors=True)
    del have[str(gid)]
    save_downloads(have)
    xbmc.executebuiltin("Container.Refresh")
    notify("%s was removed" % d["title"])


# ---- playing ----------------------------------------------------------------------------------
def ensure_core(core, name):
    """The system's emulator, installed and enabled. Kodi asks before it
    installs from its repository; we wait for that (up to two minutes)."""
    if xbmc.getCondVisibility("System.HasAddon(%s)" % core):
        return True
    details = rpc("Addons.GetAddonDetails", addonid=core, properties=["enabled"])
    if details and not details["addon"].get("enabled"):
        rpc("Addons.SetAddonEnabled", addonid=core, enabled=True)
        return True
    log("installing %s" % core)
    xbmc.executebuiltin("InstallAddon(%s)" % core)
    monitor = xbmc.Monitor()
    for _ in range(120):
        if monitor.waitForAbort(1):
            return False
        if xbmc.getCondVisibility("System.HasAddon(%s)" % core):
            return True
    xbmcgui.Dialog().ok("itch.io", "The %s emulator (%s) isn't installed, so the game can't start." % (name, core))
    return False


def start_rom(g, d):
    info = systems().get(g["system"], {})
    core, name = info.get("core"), info.get("name", "")
    if core and not ensure_core(core, name):
        return
    li = xbmcgui.ListItem(g["title"], path=d["path"])
    a = art(g)
    li.setArt({"thumb": a.get("cover", ""), "icon": a.get("cover", ""), "fanart": a.get("fanart", "")})
    try:
        tag = li.getGameInfoTag()               # Kodi 20+: name the emulator, so Kodi doesn't ask
        tag.setTitle(g["title"])
        tag.setPlatform(name)
        if g.get("author"):
            tag.setDeveloper(g["author"])
        if g.get("summary"):
            tag.setOverview(g["summary"])
        if core:
            tag.setGameClient(core)
    except AttributeError:
        li.setInfo("game", {"title": g["title"], "platform": name})
    have = downloads()
    if str(g["id"]) in have:
        have[str(g["id"])]["played"] = time.time()
        save_downloads(have)
    log("playing %s with %s" % (g["title"], core))
    xbmc.Player().play(d["path"], li)


def docker():
    return next((p for p in DOCKERS if os.path.exists(p)), shutil.which("docker"))


def web_ready():
    """(True, "") when browser games can start, else (False, why)."""
    exe = docker()
    if not exe:
        return False, "nodocker"
    try:
        if subprocess.run(["systemctl", "is-active", "--quiet", BUILD_UNIT], timeout=10).returncode == 0:
            return False, "building"
        r = subprocess.run([exe, "image", "inspect", IMAGE], capture_output=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return False, "nodaemon"
    if r.returncode != 0:
        return False, "noimage" if b"No such image" in r.stderr or b"no such image" in r.stderr.lower() else "nodaemon"
    return True, ""


def setup_web():
    exe = docker()
    if not exe:
        xbmcgui.Dialog().ok("Play in browser", "Browser games need the Docker add-on (Add-ons -> "
                            "Install from repository -> LibreELEC Add-ons -> Services -> Docker).")
        return
    if not xbmcgui.Dialog().yesno("Play in browser", "Browser games need a player set up first: "
                                  "Chromium in a container, about 600 MB. It takes 10 to 20 minutes, "
                                  "and the TV works as usual meanwhile. Set it up now?",
                                  nolabel="Not now", yeslabel="Set it up"):
        return
    subprocess.run(["systemd-run", "--unit=" + BUILD_UNIT, "--collect", "--quiet", "--nice=10",
                    exe, "build", "--pull", "-t", IMAGE, PLAYER_DIR], timeout=30)
    notify("Setting up browser games. Try again in about 15 minutes.", ms=8000)


def play_web(g):
    ok, why = web_ready()
    if not ok:
        if why == "building":
            notify("Browser games are still being set up. Try again in a few minutes.")
        elif why == "nodaemon":
            xbmcgui.Dialog().ok("Play in browser", "Docker isn't running. Enable the Docker add-on "
                                "(Add-ons -> My add-ons -> Services -> Docker).")
        else:
            setup_web()
        return
    if subprocess.run(["systemctl", "is-active", "--quiet", PLAY_UNIT]).returncode == 0:
        notify("A browser game is already starting")
        return
    cmd = ["/usr/bin/python3", "-I", WEBPLAY, "play", "--title", g["title"]]
    if g.get("owned") and (g.get("file") or {}).get("html"):
        page = download_web(g)
        if not page:
            return
        cmd += ["--local", page]
    elif g.get("player"):
        cmd += ["--url", g["player"]]
    else:
        notify("%s can't play on the TV" % g["title"])
        return
    size = g.get("player_size")
    if size and all(size):
        cmd += ["--size", "%dx%d" % tuple(size)]
    if art(g).get("cover"):
        cmd += ["--cover", art(g)["cover"]]
    if not xbmcgui.Dialog().yesno(
            g["title"], "The game opens full screen, and Kodi steps aside until it ends.[CR][CR]"
            "To come back: [B]Home[/B] on a phone pad, hold [B]Select + Start[/B] on a controller, "
            "[B]Back[/B] on the TV remote, or [B]End the game[/B] on the web remote.",
            nolabel="Cancel", yeslabel="Play"):
        return
    have = downloads()
    if str(g["id"]) in have:
        have[str(g["id"])]["played"] = time.time()
        save_downloads(have)
    log("browser game: %s" % g["title"])
    # systemd-run, so the launcher outlives Kodi; if it dies, Kodi starts anyway
    subprocess.run(["systemd-run", "--unit=" + PLAY_UNIT, "--collect", "--quiet",
                    "--property=ExecStopPost=/usr/bin/systemctl --no-block start kodi.service"] + cmd,
                   timeout=30)


def play(gid):
    g = find(gid)
    if not g:
        notify("That game isn't on the shelf any more")
        return
    if not g.get("free") and not g.get("owned"):
        page(gid, buy=True)
        return
    if g["kind"] == "web":
        play_web(g)
        return
    d = downloads().get(str(gid))
    if not (d and os.path.exists(d.get("path", ""))):
        if not download_rom(g):
            return
        d = downloads()[str(gid)]
    start_rom(g, d)


# ---- the game's page --------------------------------------------------------------------------------
class GamePage(xbmcgui.WindowXMLDialog):
    """Cover, who made it, description, players and pads; Play, Remove, Buy."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args)
        self.game = kwargs["game"]
        self.buy = kwargs.get("buy", False)
        self.choice = None

    def onInit(self):
        g = self.game
        a = art(g)
        have = str(g["id"]) in downloads()
        props = {
            "title": g["title"], "author": g.get("author", ""), "system": system_name(g),
            "players": players_text(g), "pads": pads_text(g), "price": price_text(g),
            "genre": g.get("genre", ""), "summary": g.get("summary", ""),
            "description": (g.get("description") or g.get("summary") or "").replace("[", "(").replace("]", ")"),
            "cover": a.get("cover", ""), "fanart": a.get("fanart", ""),
            "rating": ("%.1f ★ (%d)" % (g["rating"], g.get("ratings", 0))) if g.get("rating") else "",
            "session": g.get("session", ""), "downloaded": "true" if have else "",
            "canbuy": "" if g.get("owned") else "true", "url": g.get("url", ""),
            "adult": "18+ (its maker says)" if g.get("adult") else "",
        }
        for k, v in props.items():
            self.setProperty(k, v or "")
        if not g.get("free") and not g.get("owned"):
            label = "Buy"
        elif g["kind"] == "web":
            label = "Play in browser"
        else:
            label = "Play" if have else "Download and play"
        self.getControl(PLAY).setLabel(label)
        self.getControl(BUY).setLabel("Support" if g.get("free") else "Buy")
        if self.buy:
            self.show_qr()
        else:
            self.setFocusId(PLAY)

    def show_qr(self):
        g = self.game
        if qr.available():
            os.makedirs(PROFILE, exist_ok=True)
            path = os.path.join(PROFILE, "qr-%s.png" % g["id"])
            if not os.path.exists(path):
                qr.make_png(g["url"], path, 440)
            self.setProperty("qr", path)
        self.setProperty("qrview", "true")
        self.getControl(CLOSE).setLabel("Close" if self.buy else "Back")
        self.setFocusId(CLOSE)

    def hide_qr(self):
        self.setProperty("qrview", "")
        self.getControl(CLOSE).setLabel("Close")
        self.setFocusId(PLAY)

    def onClick(self, cid):
        g = self.game
        if cid == PLAY:
            if not g.get("free") and not g.get("owned"):
                self.show_qr()
                return
            self.choice = "play"
            self.close()
        elif cid == REMOVE:
            self.choice = "remove"
            self.close()
        elif cid == BUY:
            self.show_qr()
        elif cid == CLOSE:
            if self.getProperty("qrview") and not self.buy:
                self.hide_qr()
            else:
                self.close()

    def onAction(self, action):
        if action.getId() in (9, 10, 92, 216, 247, 275):      # every kind of Back
            if self.getProperty("qrview") and not self.buy:
                self.hide_qr()
            else:
                self.close()


def page(gid, buy=False):
    g = find(gid)
    if not g:
        notify("That game isn't on the shelf any more")
        return
    w = GamePage(PAGE_XML, PATH, "default", "1080i", game=g, buy=buy)
    w.doModal()
    choice = w.choice
    del w
    if choice == "play":
        play(gid)
    elif choice == "remove":
        remove(gid)


# ---- start ------------------------------------------------------------------------------------------
def main():
    action, view = ARGS.get("action"), ARGS.get("view")
    if action == "play":
        play(ARGS["id"])
    elif action == "page":
        page(ARGS["id"])
    elif action == "buy":
        page(ARGS["id"], buy=True)
    elif action == "remove":
        remove(ARGS["id"])
    elif action == "setup":
        setup_web()
    elif action == "nokey":
        need_key()
    elif ARGS.get("row") in ("ready", "homebrew", "browser", "library"):
        row(ARGS["row"])
    elif view == "genres":
        genres()
    elif view in ("system", "list", "together", "genre", "search"):
        listing(view)
    else:
        browse()


if __name__ == "__main__":
    main()
