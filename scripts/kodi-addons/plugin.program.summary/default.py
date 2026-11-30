"""Summary: the weather and this week near Tempe, in one home-screen tile.

Listing (the row's path, plugin://plugin.program.summary/): one wide tile,
drawn here for Arctic Fuse 2's Banner style (1760x310): the current weather
on the left (from the weather Kodi already has), and on the right a paragraph
about the week's culture, art, music, LGBTQ+, tech and gaming events within
10 miles of Tempe (events.py).

OK on the tile (?action=week) shows the whole week as text: a header for each
day, then that day's events with time, place and what kind of thing it is.

The tile has no fanart on purpose: the skin shows the focused item's fanart
behind the rows, and this tile is focused whenever Home opens, so it would
hide the Home background.

The week is fetched again every 3 hours, after Home has drawn the tile (so
Home never waits for the 15 or so web pages); the tile shows the new week the
next time Home loads. Kodi caches images by path, so each new tile gets its
own file name; older ones are deleted.
"""
import glob
import hashlib
import os
import sys
from urllib.parse import parse_qsl

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

import events

ADDON = xbmcaddon.Addon()
BASE = sys.argv[0]
HANDLE = int(sys.argv[1])
ARGS = dict(parse_qsl(sys.argv[2][1:]))
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))

W, H = 1760, 310                        # Arctic Fuse 2's Banner tile
NAVY_TOP, NAVY_BOTTOM = (16, 30, 62), (7, 14, 32)
ACCENT = (230, 92, 46)                  # the theme's rust highlight
WHITE, MIST = (255, 255, 255), (200, 210, 230)
WEATHER_ICONS = "/usr/share/kodi/addons/resource.images.weathericons.default/resources"
# With the side menu expanded, only about the left 1360 px of the tile are on
# screen (it starts at x=560 of 1920), so everything is drawn in VISIBLE; the
# rest is background, seen when the menu is collapsed.
VISIBLE = 1320
LAYOUT = 2                              # change when the drawing changes: new file names
SPLIT = 500                             # weather left of this, events right of it


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("[summary] %s" % msg, level)


def font(name, size):
    from PIL import ImageFont
    for path in (xbmcvfs.translatePath("special://skin/fonts/%s" % name),
                 "/usr/share/kodi/media/Fonts/arial.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def week_data():
    """The saved week, fetching it first if there's none yet; and whether it's old."""
    data, stale = events.load(PROFILE)
    if data is None:
        data, stale = events.refresh(PROFILE) or {"events": [], "errors": []}, False
    for err in data.get("errors", []):
        log(err, xbmc.LOGWARNING)
    return data, stale


# --- weather -----------------------------------------------------------------

def weather():
    def info(prop):
        return xbmc.getInfoLabel("Window(Weather).Property(%s)" % prop)
    return {
        "temp": info("Current.Temperature"),
        "unit": xbmc.getInfoLabel("System.TemperatureUnits") or "°",
        "cond": info("Current.Condition"),
        "hi": info("Day0.HighTemp"), "lo": info("Day0.LowTemp"),
        "feels": info("Current.FeelsLike"),
        "place": (info("Location") or xbmc.getInfoLabel("Weather.Location")).split(",")[0],
        "code": info("Current.FanartCode"),
    }


# --- the tile ----------------------------------------------------------------

def wrap(d, words, fnt, width):
    lines, words = [], words.split()
    while words:
        line = words.pop(0)
        while words and d.textlength(line + " " + words[0], font=fnt) <= width:
            line += " " + words.pop(0)
        lines.append(line)
    return lines


def draw_tile(path, w, headline, sentences):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(NAVY_TOP, NAVY_BOTTOM)))
    d.rectangle([0, 0, 10, H], fill=ACCENT)

    # Left: the weather.
    x = 40
    icon_path = os.path.join(WEATHER_ICONS, "%s.png" % w["code"])
    if w["code"] and os.path.exists(icon_path):
        icon = Image.open(icon_path).convert("RGBA")
        icon.thumbnail((120, 120))
        img.paste(icon, (x, (H - icon.height) // 2), icon)
        x += icon.width + 18
    if w["temp"]:
        d.text((x, 112), "%s%s" % (w["temp"], w["unit"]), font=font("Inter-Bold.ttf", 84), fill=WHITE, anchor="ls")
        d.text((x, 160), w["cond"] or "", font=font("Inter-Bold.ttf", 30), fill=WHITE, anchor="ls")
        small = font("Inter-Regular.ttf", 25)
        if w["hi"] and w["lo"]:
            d.text((x, 202), "H %s°  L %s°" % (w["hi"], w["lo"]), font=small, fill=MIST, anchor="ls")
        line = "  ·  ".join(b for b in ("Feels %s°" % w["feels"] if w["feels"] else "", w["place"]) if b)
        d.text((x, 240), line, font=small, fill=MIST, anchor="ls")
    else:
        d.text((x, H // 2), "Weather not loaded yet", font=font("Inter-Regular.ttf", 32), fill=MIST, anchor="lm")

    d.line([(SPLIT, 48), (SPLIT, H - 48)], fill=(44, 64, 108), width=2)

    # Right: this week, as many sentences as fit in five lines.
    left, right, most = SPLIT + 40, VISIBLE, 5
    d.text((left, 56), headline, font=font("Inter-Bold.ttf", 25), fill=ACCENT, anchor="ls")
    body = font("Inter-Regular.ttf", 32)
    lines = []
    for n in range(len(sentences), 0, -1):
        lines = wrap(d, " ".join(sentences[:n]), body, right - left)
        if len(lines) <= most:
            break
    if len(lines) > most:                    # even the first sentence is too long
        lines = lines[:most]
        lines[-1] = lines[-1].rstrip(".,;:") + "…"
    y = 100
    for line in lines:
        d.text((left, y), line, font=body, fill=WHITE, anchor="ls")
        y += 42
    img.save(path)


def listing():
    data, stale = week_data()
    w = weather()
    headline, sentences = events.summary(data["events"])
    key = hashlib.md5(repr((sorted(w.items()), headline, sentences, W, H, LAYOUT)).encode()).hexdigest()[:12]
    tile = os.path.join(PROFILE, "summary-%s.png" % key)
    if not os.path.exists(tile):
        os.makedirs(PROFILE, exist_ok=True)
        try:
            draw_tile(tile, w, headline, sentences)
        except Exception as exc:  # no Pillow, bad font...: a plain tile
            log("tile failed: %s" % exc, xbmc.LOGWARNING)
            tile = ""
        for old in glob.glob(os.path.join(PROFILE, "summary-*.png")):
            if old != tile:
                os.remove(old)

    weather_line = ("%s%s %s" % (w["temp"], w["unit"], w["cond"])).strip() if w["temp"] else ""
    label = " · ".join(x for x in (weather_line, "%d events this week" % len(data["events"])) if x)
    li = xbmcgui.ListItem(label=label or "Summary", label2=headline.title())
    art = {"icon": "special://skin/extras/icons/calendar-day.png"}
    if tile:                                 # no fanart: see the top of this file
        art.update({"banner": tile, "landscape": tile, "thumb": tile, "poster": tile})
    li.setArt(art)
    tag = li.getVideoInfoTag()
    tag.setTitle(li.getLabel())
    tag.setPlot("%s\n\nPress OK for the whole week." % " ".join(sentences))
    li.setProperty("IsPlayable", "false")
    xbmcplugin.addDirectoryItem(HANDLE, BASE + "?action=week", li, isFolder=False)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)

    if stale:                                # Home has its tile; now fetch the new week
        try:
            events.refresh(PROFILE)
        except Exception as exc:
            log("refresh failed: %s" % exc, xbmc.LOGWARNING)


def week():
    data, _ = week_data()
    xbmcgui.Dialog().textviewer("This week near Tempe", events.week_text(data["events"]))


action = ARGS.get("action")
if action == "week":
    week()
elif action != "none":
    listing()
