"""Play a page link: plugin://plugin.video.livingroom.link/?url=<link, URL-encoded>

The web remote sends links here that aren't YouTube (Instagram, TikTok,
Twitch, Kick, X, Facebook, Vimeo, Dailymotion, SoundCloud…). yt-dlp
(resolve.py) finds the video behind the page, and Kodi plays it: HLS streams
through inputstream.adaptive, files directly. If it can't, a notification
on the TV says why, in a few words.
"""
import sys
from urllib.parse import parse_qs, urlencode

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

import resolve

DATA = xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo("profile"))


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("[playlink] %s" % msg, level)


def fail(handle, why):
    xbmcgui.Dialog().notification("Can't play that link", why, xbmcgui.NOTIFICATION_ERROR, 8000)
    xbmcplugin.setResolvedUrl(handle, False, xbmcgui.ListItem())


def play(handle, link):
    try:
        if not xbmcvfs.exists(DATA + "yt-dlp.zip"):
            xbmcgui.Dialog().notification("Play Link", "Getting yt-dlp (first time only)…",
                                          xbmcgui.NOTIFICATION_INFO, 4000, False)
        found = resolve.resolve(link, resolve.ensure_ytdlp(DATA, log), log)
    except Exception as exc:
        log("can't play %s: %s" % (link, exc), xbmc.LOGWARNING)
        fail(handle, resolve.explain(exc))
        return
    log("%s: %s (%s)" % (found["site"], found["title"], "HLS" if found["hls"] else "file"))
    if found["hls"]:
        item = xbmcgui.ListItem(path=found["url"])
        item.setMimeType("application/vnd.apple.mpegurl")
        item.setProperty("inputstream", "inputstream.adaptive")
        if found["headers"]:
            headers = urlencode(found["headers"])
            item.setProperty("inputstream.adaptive.manifest_headers", headers)
            item.setProperty("inputstream.adaptive.stream_headers", headers)
    else:
        item = xbmcgui.ListItem(path=found["kodi_url"])
    item.setContentLookup(False)
    item.setLabel(found["title"])
    if found["thumb"]:
        item.setArt({"thumb": found["thumb"], "icon": found["thumb"], "poster": found["thumb"]})
    tag = item.getVideoInfoTag()
    tag.setTitle(found["title"])
    if found["uploader"]:
        tag.setStudios([found["uploader"]])
    xbmcplugin.setResolvedUrl(handle, True, item)


if __name__ == "__main__":
    handle = int(sys.argv[1])
    link = parse_qs(sys.argv[2].lstrip("?")).get("url", [""])[0]
    if link:
        play(handle, link)
    else:
        fail(handle, "No link")
