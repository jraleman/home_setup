"""Browse Tile: one wide tile that opens a full screen, for a Browse row.

The side menu's items move into their rows when you press OK (their action is
Action(Right)), so the screens they used to open get a tile instead, in a
last row called Browse:

    plugin://plugin.program.browsetile/?screen=movies    All movies (the movie library)
    plugin://plugin.program.browsetile/?screen=tvguide   TV guide
    plugin://plugin.program.browsetile/?screen=games     All games (the Games screen)
    plugin://plugin.program.browsetile/?screen=radio     All stations (Kodi's Radio)
    plugin://plugin.program.browsetile/?screen=itchio    itch.io (the itch.io add-on's shelf)

Several screens make several tiles in one row: ?screen=games,itchio.

The tile is drawn here for Arctic Fuse 2's Banner style (1760x310), in the
theme's navy and rust like the Summary tile, with the item's own menu icon
and a live count (movies, channels, stations). OK on it (?action=open) opens the
screen. Kodi caches images by path, so a new count gets a new file name;
older ones are deleted.

Like Summary, the tile has no fanart: the skin shows the focused item's
fanart behind the rows.
"""
import glob
import hashlib
import json
import os
import sys
from urllib.parse import parse_qsl

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

ADDON = xbmcaddon.Addon()
BASE = sys.argv[0]
HANDLE = int(sys.argv[1])
ARGS = dict(parse_qsl(sys.argv[2][1:]))
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))

W, H = 1760, 310                        # Arctic Fuse 2's Banner tile
NAVY_TOP, NAVY_BOTTOM = (16, 30, 62), (7, 14, 32)
ACCENT = (230, 92, 46)                  # the theme's rust highlight
WHITE, MIST = (255, 255, 255), (200, 210, 230)
LAYOUT = 2                              # change when the drawing changes: new file names

# screen: (title, icon, window to open)
SCREENS = {
    "movies": ("All movies", "film.png", "ActivateWindow(videos,videodb://movies/titles/,return)"),
    "tvguide": ("TV guide", "tvguide.png", "ActivateWindow(TVGuide)"),
    "games": ("All games", "gamepad.png", "ActivateWindow(games)"),
    "radio": ("All stations", "radio.png", "ActivateWindow(RadioChannels)"),
    "itchio": ("itch.io", "gamepad.png",
               "ActivateWindow(programs,plugin://plugin.program.itchio/?view=browse,return)"),
}
ITCH_CATALOG = "/storage/itch-games/catalog.json"     # scripts/itch-games/build-itch-games.py


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("[browsetile] %s" % msg, level)


def rpc_total(method, params):
    """How many items a JSON-RPC list has (asks for one item only)."""
    params = dict(params, limits={"start": 0, "end": 1})
    try:
        reply = json.loads(xbmc.executeJSONRPC(json.dumps(
            {"jsonrpc": "2.0", "id": 1, "method": method, "params": params})))
        return reply["result"]["limits"]["total"]
    except (KeyError, TypeError, ValueError):
        return None


def subtitle(screen):
    if screen == "movies":
        n = rpc_total("VideoLibrary.GetMovies", {})
        return "{:,} movies, A to Z".format(n) if n else "The whole movie library"
    if screen == "tvguide":
        n = rpc_total("PVR.GetChannels", {"channelgroupid": "alltv"})
        return "What's on now and next on {:,} channels".format(n) if n else "What's on now and next"
    if screen == "radio":
        n = rpc_total("PVR.GetChannels", {"channelgroupid": "allradio"})
        return "{:,} radio stations, by genre".format(n) if n else "Radio stations, by genre"
    if screen == "itchio":
        try:
            with open(ITCH_CATALOG, encoding="utf-8") as f:
                n = len(json.load(f).get("games", []))
        except (OSError, ValueError):
            n = 0
        return ("{:,} indie games: homebrew, browser games, yours".format(n) if n
                else "Indie games: homebrew and browser games")
    return "Every game in your sources"


def font(name, size):
    from PIL import ImageFont
    for path in (xbmcvfs.translatePath("special://skin/fonts/%s" % name),
                 "/usr/share/kodi/media/Fonts/arial.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def draw_tile(path, title, icon_name, sub):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(NAVY_TOP, NAVY_BOTTOM)))
    d.rectangle([0, 0, 10, H], fill=ACCENT)
    x = 60
    icon_path = xbmcvfs.translatePath("special://skin/extras/icons/%s" % icon_name)
    if os.path.exists(icon_path):
        icon = Image.open(icon_path).convert("RGBA")
        icon = icon.resize((150, 150), Image.LANCZOS)  # the icons have padding
        # The skin's icons are white shapes: tint them the accent colour.
        tinted = Image.new("RGBA", icon.size, ACCENT + (255,))
        img.paste(tinted, (x, (H - icon.height) // 2), icon)
        x += icon.width + 30
    # Everything sits in the left part of the tile, which stays on screen
    # with the side menu open (see the Summary add-on).
    d.text((x, 150), title, font=font("Inter-Bold.ttf", 76), fill=WHITE, anchor="ls")
    d.text((x, 205), sub, font=font("Inter-Regular.ttf", 32), fill=MIST, anchor="ls")
    d.text((x, 252), "Press OK to open", font=font("Inter-Regular.ttf", 25), fill=ACCENT, anchor="ls")
    img.save(path, "PNG")


def add_tile(screen):
    title, icon_name, _ = SCREENS[screen]
    sub = subtitle(screen)
    key = hashlib.md5(repr((screen, title, sub, W, H, LAYOUT)).encode()).hexdigest()[:12]
    tile = os.path.join(PROFILE, "%s-%s.png" % (screen, key))
    if not os.path.exists(tile):
        os.makedirs(PROFILE, exist_ok=True)
        try:
            draw_tile(tile, title, icon_name, sub)
        except Exception as exc:  # no Pillow, bad font...: a plain tile
            log("tile failed: %s" % exc, xbmc.LOGWARNING)
            tile = ""
        for old in glob.glob(os.path.join(PROFILE, "%s-*.png" % screen)):
            if old != tile:
                os.remove(old)
    li = xbmcgui.ListItem(label=title, label2=sub)
    art = {"icon": "special://skin/extras/icons/%s" % icon_name}
    if tile:                                 # no fanart: see the top of this file
        art.update({"banner": tile, "landscape": tile, "thumb": tile, "poster": tile})
    li.setArt(art)
    tag = li.getVideoInfoTag()
    tag.setTitle(title)
    tag.setPlot("%s. Press OK to open." % sub)
    li.setProperty("IsPlayable", "false")
    xbmcplugin.addDirectoryItem(HANDLE, "%s?action=open&screen=%s" % (BASE, screen), li, isFolder=False)


screens = [s for s in ARGS.get("screen", "movies").split(",") if s]
unknown = [s for s in screens if s not in SCREENS]
if unknown or not screens:
    log("unknown screen %r" % ARGS.get("screen"), xbmc.LOGWARNING)
    xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
elif ARGS.get("action") == "open":
    xbmc.executebuiltin(SCREENS[screens[0]][2])
else:
    for screen in screens:
        add_tile(screen)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)
