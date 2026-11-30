"""Local Events: free things to do in Tempe, as a home-screen row.

Listing (the row's path, plugin://plugin.program.localevents/): the next two
weeks' events from the Tempe Public Library and Downtown Tempe (see
events.py), soonest first. Each tile is drawn here: a big date on the left in
the theme's navy and rust, readable from the couch, and the event's picture on
the right. Selecting one shows the details.

The list is fetched at most every 3 hours (Home reloads the row each time it
opens); offline, the last list is shown. Kodi caches images by path, so each
tile's file name changes with its contents; unused tiles and pictures are
deleted.
"""
import glob
import hashlib
import json
import os
import sys
from datetime import datetime
from urllib.parse import parse_qsl, urlencode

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
CARDS = os.path.join(PROFILE, "cards")
PICTURES = os.path.join(PROFILE, "pictures")

W, H = 960, 540                         # 16:9, the skin's Landscape tile
NAVY_TOP, NAVY_BOTTOM = (16, 30, 62), (7, 14, 32)
ACCENT = (230, 92, 46)                  # the theme's rust highlight


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("[localevents] %s" % msg, level)


def font(name, size):
    from PIL import ImageFont
    for path in (xbmcvfs.translatePath("special://skin/fonts/%s" % name),
                 "/usr/share/kodi/media/Fonts/arial.ttf"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def when(e):
    """'Sat, Dec 12 · 4pm–9pm'"""
    start = datetime.fromisoformat(e["start"])
    day = start.strftime("%a, %b ") + str(start.day)
    return "%s · %s" % (day, e["time"]) if e["time"] else "%s · All day" % day


def draw_card(path, e, picture):
    from PIL import Image, ImageDraw, ImageFilter
    img = Image.new("RGB", (W, H), NAVY_BOTTOM)
    pic = None
    if picture:
        try:
            pic = Image.open(picture).convert("RGB")
        except Exception as exc:
            log("bad picture for %s: %s" % (e["title"], exc), xbmc.LOGWARNING)
    if pic:
        # Behind everything: the picture, filling the tile, blurred and dimmed.
        scale = max(W / pic.width, H / pic.height)
        bg = pic.resize((max(1, round(pic.width * scale)), max(1, round(pic.height * scale))))
        bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H))
        img = Image.blend(bg.filter(ImageFilter.GaussianBlur(28)), Image.new("RGB", (W, H), NAVY_BOTTOM), 0.55)
        # On the right: the whole picture, as big as fits.
        fit = pic.copy()
        fit.thumbnail((H, H), Image.LANCZOS)
        img.paste(fit, (W - (H + fit.width) // 2, (H - fit.height) // 2))

    # On the left: a navy panel with the date.
    panel_w = W - H if pic else W
    panel = Image.new("RGB", (panel_w, H))
    d = ImageDraw.Draw(panel)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (panel_w, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(NAVY_TOP, NAVY_BOTTOM)))
    img.paste(panel, (0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, 10, H], fill=ACCENT)

    start = datetime.fromisoformat(e["start"])
    x = 56
    d.text((x, 70), start.strftime("%a").upper(), font=font("Inter-Bold.ttf", 52), fill=ACCENT)
    d.text((x - 6, 128), str(start.day), font=font("Inter-Bold.ttf", 190), fill=(255, 255, 255))
    d.text((x, 345), start.strftime("%b").upper(), font=font("Inter-Bold.ttf", 52), fill=(200, 210, 230))
    small = font("Inter-Regular.ttf", 38)
    label = e["time"] or "All day"
    while d.textlength(label, font=small) > panel_w - x - 24 and len(label) > 4:
        label = label[:-2].rstrip() + "…"
    d.text((x, 432), label, font=small, fill=(200, 210, 230))
    if not pic:
        # No picture: the title on the right instead, up to four lines.
        left, right = 430, W - 48
        title = font("Inter-Bold.ttf", 58)
        lines, words = [], e["title"].split()
        while words and len(lines) < 4:
            line = words.pop(0)
            while words and d.textlength(line + " " + words[0], font=title) <= right - left:
                line += " " + words.pop(0)
            lines.append(line)
        if words:
            lines[-1] = lines[-1].rstrip(".,:;") + "…"
        y = (H - 72 * len(lines)) // 2 - 20
        for line in lines:
            d.text((left, y), line, font=title, fill=(255, 255, 255))
            y += 72
        d.text((left, y + 18), e["venue"] or e["source"], font=font("Inter-Regular.ttf", 32), fill=(200, 210, 230))
    img.save(path)


def card_for(e):
    picture = events.image_file(e["image"], PICTURES)
    key = hashlib.md5(json.dumps([e["id"], e["start"], e["time"], e["image"], bool(picture), W, H]).encode()).hexdigest()[:12]
    path = os.path.join(CARDS, "card-%s.png" % key)
    if not os.path.exists(path):
        os.makedirs(CARDS, exist_ok=True)
        try:
            draw_card(path, e, picture)
        except Exception as exc:  # no Pillow, bad font...: the plain picture
            log("card failed for %s: %s" % (e["title"], exc), xbmc.LOGWARNING)
            return picture
    return path


def tidy(keep):
    """Delete tiles and pictures that no event in the list uses any more."""
    for pattern in (os.path.join(CARDS, "card-*.png"), os.path.join(PICTURES, "*")):
        for f in glob.glob(pattern):
            if f not in keep:
                try:
                    os.remove(f)
                except OSError:
                    pass


def plot(e):
    lines = [when(e)]
    if e["venue"]:
        lines.append(e["venue"])
    if e["ages"]:
        lines.append("Ages: %s" % e["ages"])
    if e["summary"]:
        lines += ["", e["summary"]]
    if e["also"]:
        lines += ["", "Also: " + ", ".join(datetime.fromisoformat(s).strftime("%a %b ") + str(datetime.fromisoformat(s).day) for s in e["also"][:4])]
    return "\n".join(lines)


def listing():
    data = events.cached(PROFILE)
    for err in data.get("errors", []):
        log(err, xbmc.LOGWARNING)
    keep = set()
    for e in data["events"]:
        card = card_for(e)
        keep.update({card, events.image_file(e["image"], PICTURES)})
        li = xbmcgui.ListItem(label=e["title"], label2=when(e))
        li.setArt({"thumb": card, "landscape": card, "fanart": card, "icon": card, "poster": card})
        tag = li.getVideoInfoTag()
        tag.setTitle(e["title"])
        tag.setPlot(plot(e))
        tag.setGenres(e["tags"][:3])
        li.setProperty("IsPlayable", "false")
        xbmcplugin.addDirectoryItem(HANDLE, BASE + "?" + urlencode({"action": "details", "id": e["id"]}), li, isFolder=False)
    if not data["events"]:
        li = xbmcgui.ListItem(label="No events loaded", label2="Check the internet connection")
        li.setArt({"icon": "DefaultAddonProgram.png"})
        li.getVideoInfoTag().setPlot("\n".join(data.get("errors", [])) or "Nothing on in the next two weeks.")
        xbmcplugin.addDirectoryItem(HANDLE, BASE + "?action=none", li, isFolder=False)
    xbmcplugin.setContent(HANDLE, "videos")
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)
    tidy(keep)


def details(event_id):
    data = events.cached(PROFILE)
    e = next((x for x in data["events"] if x["id"] == event_id), None)
    if not e:
        xbmcgui.Dialog().notification("Local Events", "That event isn't in the list any more", xbmcgui.NOTIFICATION_INFO)
        return
    body = e["details"] or e["summary"]
    if not body and e["source"] == "Downtown Tempe":
        try:
            body = events.downtown_details(e["url"])
        except Exception as exc:
            log("details failed for %s: %s" % (e["url"], exc), xbmc.LOGWARNING)
    lines = ["[B]%s[/B]" % when(e)]
    if e["venue"]:
        lines.append(e["venue"])
    if e["ages"]:
        lines.append("Ages: %s" % e["ages"])
    if e["also"]:
        lines.append("Also: " + ", ".join(when(dict(e, start=s)).split(" · ")[0] for s in e["also"]))
    lines += ["", body or "No description.", "", "[COLOR grey]%s · %s[/COLOR]" % (e["source"], e["url"])]
    xbmcgui.Dialog().textviewer(e["title"], "\n".join(lines))


action = ARGS.get("action")
if action == "details":
    details(ARGS.get("id", ""))
elif action != "none":
    listing()
