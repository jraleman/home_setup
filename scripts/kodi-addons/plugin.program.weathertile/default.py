"""Weather Tile: Kodi's current weather as one banner tile for a home-screen row.

Listing (the row's path, plugin://plugin.program.weathertile/): one item whose
banner image is drawn here from the weather Kodi already has (your weather
add-on, e.g. Open-Meteo): condition icon, temperature, conditions, today's
high/low and location. Selecting it opens Kodi's weather window.

Kodi caches images by path, so each new reading gets its own file name; older
banners are deleted.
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

ADDON = xbmcaddon.Addon()
BASE = sys.argv[0]
HANDLE = int(sys.argv[1])
ARGS = dict(parse_qsl(sys.argv[2][1:]))

W, H = 1136, 200                       # the skin's banner tile shape (about 5.7:1)
NAVY_TOP, NAVY_BOTTOM = (16, 30, 62), (7, 14, 32)
ACCENT = (230, 92, 46)                 # the theme's rust highlight
ICONS = "/usr/share/kodi/addons/resource.images.weathericons.default/resources"


def info(prop):
    return xbmc.getInfoLabel("Window(Weather).Property(%s)" % prop)


def font(name, size):
    from PIL import ImageFont
    for path in (xbmcvfs.translatePath("special://skin/fonts/%s" % name),
                 "/usr/share/kodi/media/Fonts/arial.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def draw_banner(path, temp, unit, cond, line2, code):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (W, H))
    px = img.load()
    for y in range(H):  # vertical navy gradient
        t = y / (H - 1)
        row = tuple(int(a + (b - a) * t) for a, b in zip(NAVY_TOP, NAVY_BOTTOM))
        for x in range(W):
            px[x, y] = row
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 8, H], fill=ACCENT)  # thin accent bar on the left

    x = 40
    icon_path = os.path.join(ICONS, "%s.png" % code)
    if code and os.path.exists(icon_path):
        icon = Image.open(icon_path).convert("RGBA")
        icon.thumbnail((140, 140))
        img.paste(icon, (x, (H - icon.height) // 2), icon)
        x += icon.width + 30

    big = font("Inter-Bold.ttf", 92)
    temp_text = "%s%s" % (temp, unit) if temp else "--"
    d.text((x, H // 2 - 6), temp_text, font=big, fill=(255, 255, 255), anchor="lm")
    x += int(d.textlength(temp_text, font=big)) + 36

    d.text((x, H // 2 - 26), cond or "Weather", font=font("Inter-Bold.ttf", 40),
           fill=(255, 255, 255), anchor="lm")
    d.text((x, H // 2 + 28), line2, font=font("Inter-Regular.ttf", 30),
           fill=(200, 210, 230), anchor="lm")
    img.save(path)


def listing():
    temp = info("Current.Temperature")
    unit = xbmc.getInfoLabel("System.TemperatureUnits") or "°"
    cond = info("Current.Condition")
    hi, lo = info("Day0.HighTemp"), info("Day0.LowTemp")
    place = (info("Location") or xbmc.getInfoLabel("Weather.Location")).split(",")[0]
    code = info("Current.FanartCode")
    parts = []
    if hi and lo:
        parts.append("H %s°  L %s°" % (hi, lo))
    feels = info("Current.FeelsLike")
    if feels:
        parts.append("Feels %s°" % feels)
    if place:
        parts.append(place)
    line2 = "  ·  ".join(parts) or "Weather not loaded yet"

    folder = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
    os.makedirs(folder, exist_ok=True)
    key = hashlib.md5(("%s|%s|%s|%s|%s|%dx%d" % (temp, unit, cond, line2, code, W, H)).encode()).hexdigest()[:12]
    banner = os.path.join(folder, "banner-%s.png" % key)
    if not os.path.exists(banner):
        try:
            draw_banner(banner, temp, unit, cond, line2, code)
        except Exception as exc:  # no Pillow, bad font...: plain tile
            xbmc.log("[weathertile] banner failed: %s" % exc, xbmc.LOGWARNING)
            banner = ""
        for old in glob.glob(os.path.join(folder, "banner-*.png")):
            if old != banner:
                os.remove(old)

    label = "%s%s  %s" % (temp, unit, cond) if temp else "Weather"
    li = xbmcgui.ListItem(label=label, label2=line2)
    art = {"icon": os.path.join(ICONS, "%s.png" % code) if code else "DefaultAddonWeather.png"}
    if banner:
        art.update({"banner": banner, "landscape": banner, "thumb": banner, "poster": banner})
    li.setArt(art)
    li.getVideoInfoTag().setPlot("%s\n%s" % (label, line2))
    li.setProperty("IsPlayable", "false")
    xbmcplugin.addDirectoryItem(HANDLE, BASE + "?action=forecast", li, isFolder=False)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


if ARGS.get("action") == "forecast":
    xbmc.executebuiltin("ActivateWindow(weather)")
else:
    listing()
