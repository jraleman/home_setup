"""Pluto TV Movies: plays a Pluto TV on-demand movie from the movie library.

The free-movies builder writes .strm files containing
plugin://plugin.video.plutovod/?action=play&id=<Pluto episode ID>. Pluto's
stream links carry a session token that expires after a few hours, so the
link is made here, at play time: start a Pluto session (cached until shortly
before it expires), build the movie's stream URL from it, and hand it to
Kodi. The stream is HLS with AES-128 (no DRM), with Pluto's ads; InputStream
Adaptive plays it when it's enabled, Kodi's own player otherwise.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import uuid

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1])
ARGS = dict(urllib.parse.parse_qsl(sys.argv[2][1:]))
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
BOOT = "https://boot.pluto.tv/v4/start"
# Pluto only answers browsers, so this sends what its web app sends.
UA = ("Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120.0 Safari/537.36")


def log(msg):
    xbmc.log("[plugin.video.plutovod] %s" % msg, xbmc.LOGINFO)


def session():
    """Pluto's boot response (stitcher server and parameters, token), cached
    in the add-on's data folder until 10 minutes before it says to refresh."""
    os.makedirs(PROFILE, exist_ok=True)
    path = os.path.join(PROFILE, "session.json")
    try:
        with open(path) as fh:
            cached = json.load(fh)
        if cached["expires"] > time.time():
            return cached
    except (OSError, ValueError, KeyError):
        cached = {}
    client = cached.get("clientID") or str(uuid.uuid4())
    url = BOOT + "?" + urllib.parse.urlencode({
        "appName": "web", "appVersion": "9.0.0", "deviceVersion": "120.0.0",
        "deviceModel": "web", "deviceMake": "chrome", "deviceType": "web",
        "clientID": client, "clientModelNumber": "1.0.0"})
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=20) as r:
        boot = json.load(r)
    data = {"clientID": client,
            "stitcher": boot["servers"]["stitcher"],
            "params": boot["stitcherParams"],
            "token": boot["sessionToken"],
            "expires": time.time() + int(boot.get("refreshInSec", 3600)) - 600}
    with open(path + ".tmp", "w") as fh:
        json.dump(data, fh)
    os.replace(path + ".tmp", path)
    return data


def play(episode):
    try:
        s = session()
    except Exception as exc:
        log("session failed: %s" % exc)
        xbmcgui.Dialog().notification("Pluto TV", "Pluto TV couldn't be reached",
                                      xbmcgui.NOTIFICATION_ERROR, 5000)
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    url = "%s/v2/stitch/hls/episode/%s/master.m3u8?%s&jwt=%s&masterJWTPassthrough=true" % (
        s["stitcher"], urllib.parse.quote(episode), s["params"], s["token"])
    item = xbmcgui.ListItem(path=url)
    item.setMimeType("application/vnd.apple.mpegurl")
    item.setContentLookup(False)
    if xbmc.getCondVisibility("System.AddonIsEnabled(inputstream.adaptive)"):
        item.setProperty("inputstream", "inputstream.adaptive")
        # Pluto answers Kodi's own user agent with 403. Since inputstream.adaptive
        # 21.5, stream_headers only go with the segments, so the playlist needs
        # manifest_headers too.
        headers = "User-Agent=" + urllib.parse.quote(UA)
        item.setProperty("inputstream.adaptive.manifest_headers", headers)
        item.setProperty("inputstream.adaptive.stream_headers", headers)
    log("playing %s" % episode)
    # for the Ad Break Badge service: this link's playlist has the whole movie, ads included
    xbmcgui.Window(10000).setProperty("LivingRoom.Ad.Pluto", json.dumps({"url": url, "at": time.time()}))
    xbmcplugin.setResolvedUrl(HANDLE, True, item)


if ARGS.get("action") == "play" and ARGS.get("id"):
    play(ARGS["id"])
else:
    # Opened from the add-ons list: there's nothing to browse here.
    xbmcgui.Dialog().ok("Pluto TV Movies",
                        "Pluto TV's movies are in Movies, next to the Internet Archive ones. "
                        "This add-on only plays them.")
    xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
