"""Continue Watching: recently watched channels and unfinished videos, one row.

Like Google TV's row, newest first, mixing:

- TV channels you watched: Kodi's own "last watched" times (its TV database);
- YouTube-based Live TV channels (e.g. Phineas and Ferb TV), which Kodi doesn't
  record because their playback is handed to a video: Grayjay's
  recent_channels.json, written by the play-latest patch;
- videos you started but didn't finish in Grayjay (its watch_state.json).

A channel tile shows what's on now and tunes the channel; a video tile resumes.
"""
import glob
import json
import os
import re
import sqlite3
import sys
import time
from urllib.parse import parse_qsl, urlencode

import xbmc
import xbmcgui
import xbmcplugin
import xbmcvfs

BASE = sys.argv[0]
HANDLE = int(sys.argv[1])
ARGS = dict(parse_qsl(sys.argv[2][1:]))
GRAYJAY = xbmcvfs.translatePath("special://profile/addon_data/plugin.video.grayjay/")
LIMIT = 15
MIN_SECONDS = 30      # same as Grayjay's On Deck
FINISHED = 0.95       # watched past 95% = done


def rpc(method, **params):
    reply = xbmc.executeJSONRPC(json.dumps(
        {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}))
    return json.loads(reply).get("result") or {}


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def tv_database():
    dbs = glob.glob(xbmcvfs.translatePath("special://database/TV*.db"))
    dbs.sort(key=lambda p: int(re.search(r"TV(\d+)\.db$", p).group(1)))
    return dbs[-1] if dbs else None


def channels():
    db = tv_database()
    if not db:
        return []
    found, by_name = {}, {}
    con = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
    try:
        rows = con.execute("SELECT idChannel, sChannelName, sIconPath, iLastWatched, bIsHidden, idEpg "
                           "FROM channels WHERE bIsRadio = 0").fetchall()
    finally:
        con.close()
    for cid, name, icon, last, hidden, epg in rows:
        if hidden:
            continue
        by_name.setdefault(name, (cid, icon, epg))
        if last:
            found[cid] = {"kind": "channel", "time": last, "id": cid, "name": name,
                          "icon": icon, "epg": epg}
    for name, when in load(os.path.join(GRAYJAY, "recent_channels.json"), {}).items():
        if name in by_name:
            cid, icon, epg = by_name[name]
            if when > found.get(cid, {}).get("time", 0):
                found[cid] = {"kind": "channel", "time": when, "id": cid, "name": name,
                              "icon": icon, "epg": epg}
    return list(found.values())


def videos():
    out = []
    for e in load(os.path.join(GRAYJAY, "watch_state.json"), []):
        pos, dur = float(e.get("position") or 0), float(e.get("duration") or 0)
        if pos < MIN_SECONDS or (dur and pos >= dur * FINISHED):
            continue
        out.append({"kind": "video", "time": e.get("updated") or 0, "name": e.get("name", ""),
                    "thumb": e.get("thumbnail", ""), "url": e.get("url", ""),
                    "source": e.get("source", ""), "position": pos, "duration": dur})
    return out


def now_playing(epg_ids):
    """{idEpg: (title, artwork)} for programmes on now, from Kodi's guide
    database. Read directly, never through JSON-RPC: calling into Kodi from a
    row that reloads as playback stops can freeze it. The database is written
    every so often, so a channel without a current entry just shows its logo."""
    dbs = glob.glob(xbmcvfs.translatePath("special://database/Epg*.db"))
    if not dbs or not epg_ids:
        return {}
    dbs.sort(key=lambda p: int(re.search(r"Epg(\d+)\.db$", p).group(1)))
    now = int(time.time())
    con = sqlite3.connect("file:%s?mode=ro" % dbs[-1], uri=True)
    try:
        rows = con.execute(
            "SELECT idEpg, sTitle, sIconPath FROM epgtags WHERE idEpg IN (%s) "
            "AND iStartTime <= ? AND iEndTime > ?" % ",".join("?" * len(epg_ids)),
            list(epg_ids) + [now, now]).fetchall()
    finally:
        con.close()
    return {e: (t or "", i or "") for e, t, i in rows}


def listing():
    # Kodi keeps a reloaded row's previous selection by matching item paths,
    # which would leave the newest item scrolled off to the left. Paths that
    # change with each reload make the row start at the front again.
    token = ARGS.get("reload", "")
    items = sorted(channels() + videos(), key=lambda i: i["time"], reverse=True)[:LIMIT]
    try:
        guide = now_playing({i["epg"] for i in items if i.get("epg")})
    except Exception as exc:  # the row still works without it
        xbmc.log("[continuewatching] guide not read: %s" % exc, xbmc.LOGWARNING)
        guide = {}
    for it in items:
        if it["kind"] == "channel":
            title, art = guide.get(it.get("epg"), ("", ""))
            li = xbmcgui.ListItem(label=it["name"], label2=title)
            li.setArt({"thumb": art or it["icon"], "landscape": art or it["icon"],
                       "icon": it["icon"], "poster": it["icon"]})
            tag = li.getVideoInfoTag()
            tag.setTitle(it["name"])
            tag.setPlot(title)
            li.setProperty("IsPlayable", "false")
            url = BASE + "?" + urlencode({"action": "channel", "id": it["id"], "r": token})
            xbmcplugin.addDirectoryItem(HANDLE, url, li, isFolder=False)
        else:
            li = xbmcgui.ListItem(label=it["name"])
            li.setArt({"thumb": it["thumb"], "landscape": it["thumb"], "fanart": it["thumb"]})
            tag = li.getVideoInfoTag()
            tag.setTitle(it["name"])
            if it["duration"]:
                tag.setResumePoint(it["position"], it["duration"])
                tag.setDuration(int(it["duration"]))
            li.setProperty("IsPlayable", "true")
            url = "plugin://plugin.video.grayjay/?" + urlencode(
                {"action": "play", "source": it["source"], "url": it["url"], "cw": token})
            xbmcplugin.addDirectoryItem(HANDLE, url, li, isFolder=False)
    xbmcplugin.setContent(HANDLE, "videos")
    xbmcplugin.endOfDirectory(HANDLE, cacheToDisc=False)


if ARGS.get("action") == "channel":
    rpc("Player.Open", item={"channelid": int(ARGS["id"])})
else:
    listing()
