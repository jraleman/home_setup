"""Seasonal: the season's row on Home (Christmas, Halloween, Easter, Chinese New Year).

The seasonal builder (scripts/seasonal/build-seasonal.py, daily at 05:00)
picks the titles and writes them to row.json in this add-on's data folder;
this only lists them:

- a Pluto TV movie plays through plugin.video.plutovod, which gets a fresh
  Pluto stream link (with Pluto's ads, so the Ad Break Badge works too);
- a Pluto TV show opens as a folder of its episodes, played the same way;
- CCTV's Spring Festival Gala plays from YouTube through Grayjay.

The builder only puts the row on Home while there's a season with titles, so
the row is never empty; off-season it leaves row.json with no items, so the
phone remote, which lists this folder too, shows no row either.
"""
import json
import os
import sys
from urllib.parse import parse_qsl, urlencode

import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

BASE = sys.argv[0]
HANDLE = int(sys.argv[1])
ARGS = dict(parse_qsl(sys.argv[2][1:]))
PROFILE = xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo("profile"))
PLUTO_PLAY = "plugin://plugin.video.plutovod/?action=play&id="


def load_row():
    try:
        with open(os.path.join(PROFILE, "row.json"), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def info(li, it, mediatype):
    tag = li.getVideoInfoTag()
    tag.setMediaType(mediatype)
    tag.setTitle(it.get("title", ""))
    tag.setPlot(it.get("plot", ""))
    if it.get("year"):
        tag.setYear(int(it["year"]))
    if it.get("minutes"):
        tag.setDuration(int(it["minutes"]) * 60)
    if it.get("genre"):
        tag.setGenres([it["genre"]])
    if it.get("mpaa"):
        tag.setMpaa(it["mpaa"])
    if it.get("source"):
        tag.setStudios([it["source"]])
    return tag


def art(li, it):
    a = it.get("art") or {}
    land = a.get("landscape") or a.get("fanart") or a.get("poster") or ""
    li.setArt({"thumb": land, "landscape": land, "poster": a.get("poster") or land,
               "fanart": a.get("fanart") or land, "icon": land})


def row():
    data = load_row()
    # The row's title, for the phone remote, which lists this folder too.
    xbmcgui.Window(10000).setProperty("Seasonal.Label",
                                      data.get("label", "") if data.get("items") else "")
    xbmcplugin.setContent(HANDLE, "movies")
    for it in data.get("items", []):
        li = xbmcgui.ListItem(label=it.get("title", ""))
        art(li, it)
        if it.get("type") == "series":
            info(li, it, "tvshow")
            url = BASE + "?" + urlencode({"series": it["id"]})
            xbmcplugin.addDirectoryItem(HANDLE, url, li, isFolder=True)
            continue
        info(li, it, "movie" if it.get("type") == "movie" else "video")
        li.setProperty("IsPlayable", "true")
        url = it.get("url") or PLUTO_PLAY + it["id"]
        xbmcplugin.addDirectoryItem(HANDLE, url, li, isFolder=False)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


def episodes(series_id):
    show = next((it for it in load_row().get("items", []) if it.get("id") == series_id), None)
    if not show:
        # The season changed since this folder was opened.
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    xbmcplugin.setContent(HANDLE, "episodes")
    for e in show.get("episodes", []):
        li = xbmcgui.ListItem(label=e.get("title", ""))
        art(li, e)
        tag = info(li, e, "episode")
        tag.setTvShowTitle(show.get("title", ""))
        tag.setSeason(int(e.get("season") or 1))
        tag.setEpisode(int(e.get("episode") or 0))
        li.setProperty("IsPlayable", "true")
        xbmcplugin.addDirectoryItem(HANDLE, PLUTO_PLAY + e["id"], li, isFolder=False)
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


if ARGS.get("series"):
    episodes(ARGS["series"])
else:
    row()
