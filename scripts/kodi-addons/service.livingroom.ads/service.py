"""Say when what's playing is an ad.

Runs in the background from Kodi's start. While a Pluto TV movie or a Live
TV channel plays, it reads the stream's playlist (adbreaks.py tells the ads
apart) and keeps Window(Home) up to date:

  LivingRoom.Ad        "true" during an ad break, empty otherwise: the skin's
                       AD badge (skinpatch.py) shows while it's set.
  LivingRoom.Ad.Info   JSON, for the web remote and for anything that wants to
                       do something during the breaks:
                         ad      true during a break
                         kind    "movie" or "live"
                         source  "pluto", "wurl", "amagi" or "cue"
                         left    seconds left in this break, if known
                         next    seconds to the next break, if known
                         at      when left/next were measured (Unix time)
                         exact   true for movies (the whole playlist is known);
                                 live channels are within a few seconds

Every change is also announced (JSONRPC.NotifyAll, sender "livingroom.ads",
message "ad", the same JSON), so the phones update straight away.

Movies: plugin.video.plutovod leaves the stream link in
LivingRoom.Ad.Pluto; the whole movie's playlist, ads included, is known up
front, so Kodi's position says exactly when a break is on.

Live TV: the channel's link comes from Kodi's log (PVR IPTV Simple writes it
there), and the service reads the playlist itself every few seconds. It
can't see Kodi's own copy, so it works out where Kodi is: Kodi's HLS reader
starts three segments behind the newest one and then plays at normal speed
(pauses and buffering don't move it forward). A channel whose playlist
never says anything about ads is left alone after 15 minutes.
"""
import json
import os
import re
import threading
import time
import urllib.request

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

import adbreaks
import skinpatch

ADDON = xbmcaddon.Addon()
HOME = xbmcgui.Window(10000)
PROP = "LivingRoom.Ad"
INFO = PROP + ".Info"
PLUTO = PROP + ".Pluto"          # set by plugin.video.plutovod
SENDER = "livingroom.ads"
# Pluto and some others only answer browsers
UA = ("Mozilla/5.0 (X11; Linux aarch64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/120.0 Safari/537.36")
LIVE_START_SEGMENTS = 3          # FFmpeg's HLS reader starts this many segments from the end
GIVE_UP = 15 * 60                # a live channel with no ad markers: stop reading it after this
SKIN_EVERY = 3600                # look for a skin update that removed the badge
STREAM_URL = re.compile(r"^(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\.(\d+) .*GetChannelStreamProperties - Live Stream URL: (\S+)")


def log(msg, level=xbmc.LOGINFO):
    xbmc.log("[ads] %s" % msg, level)


def fetch(url):
    """(final URL, text) of a playlist."""
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=4) as r:
        return r.geturl(), r.read(4 * 1024 * 1024).decode("utf-8", "replace")


def media_playlist(url):
    """(media playlist URL, parsed playlist), following a master playlist to its first variant."""
    final, text = fetch(url)
    v = adbreaks.variant(text, final)
    if v:
        final, text = fetch(v)
    if "#EXTINF" not in text:
        raise ValueError("not an HLS playlist")
    return final, adbreaks.parse(text, final)


def source_of(url):
    host = urllib.request.urlparse(url).netloc.lower()
    for name in ("pluto", "wurl", "amagi"):
        if name in host:
            return name
    return "cue"


def live_url(since=None):
    """The stream link of the Live TV channel that just started (opened after
    `since`, or the last one opened), from Kodi's log: (link, when it was
    opened) or (None, None)."""
    path = os.path.join(xbmcvfs.translatePath("special://logpath"), "kodi.log")
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            fh.seek(max(0, fh.tell() - 512 * 1024))
            lines = fh.read().decode("utf-8", "replace").splitlines()
    except OSError as exc:
        log("can't read the log: %s" % exc, xbmc.LOGWARNING)
        return None, None
    for line in reversed(lines):
        m = STREAM_URL.match(line)
        if m:
            opened = time.mktime(time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S")) + float("0." + m.group(2))
            if since and opened < since - 120:
                return None, None
            return m.group(3), opened
    return None, None


class Movie:
    """A Pluto TV movie: all its breaks are in the playlist from the start."""
    kind = "movie"

    def __init__(self, url):
        self.url = url
        self.source = "pluto"
        _, playlist = media_playlist(url)
        self.breaks, total = adbreaks.breaks(playlist)
        log("movie: %d ad breaks in %d min" % (len(self.breaks), total // 60))

    def state(self, player):
        try:
            pos = player.getTime()
        except RuntimeError:
            return None
        return adbreaks.at(self.breaks, pos)

    def done(self):
        return not self.breaks


class Live:
    """A Live TV channel: its playlist read every few seconds, laid out on the wall clock."""
    kind = "live"

    def __init__(self, url, opened):
        self.url = url
        self.source = source_of(url)
        self.opened = opened
        self.timeline = adbreaks.Timeline()
        self.media = None              # the media playlist's URL (after the master)
        self.target = 6.0
        self.next_fetch = 0
        self.fails = 0
        self.marked = False            # has the playlist ever said anything about ads?
        self.started = time.time()
        self.pos = None                # where Kodi is, on the timeline's stream clock
        self.clock = None              # wall time pos was last moved on
        self.lead = None               # how far behind the live edge Kodi started
        self.dead = False              # not an HLS stream: nothing to read

    def poll(self, now):
        if now < self.next_fetch:
            return
        self.next_fetch = now + max(2.0, min(self.target, 10.0))
        try:
            if self.media:
                text = fetch(self.media)[1]
                playlist = adbreaks.parse(text, self.media)
            else:
                self.media, playlist = media_playlist(self.url)
            self.fails = 0
        except ValueError as exc:                      # not HLS (or not a playlist at all)
            log("%s: %s" % (self.url, exc))
            self.dead = True
            return
        except Exception as exc:                       # network, HTTP
            self.fails += 1
            if self.fails in (1, 5):
                log("%s: %s" % (self.url, exc), xbmc.LOGWARNING)
            if self.fails >= 3:
                self.media = None                      # the session may have expired: start over
            return
        self.target = playlist["target"]
        self.marked = self.marked or playlist["marked"]
        self.timeline.add(playlist, now)
        if self.lead is None and len(playlist["segments"]) >= LIVE_START_SEGMENTS:
            self.lead = sum(s["dur"] for s in playlist["segments"][-LIVE_START_SEGMENTS:])

    def state(self, paused, extra):
        now = time.time()
        self.poll(now)
        if self.lead is None or not self.timeline.edges:
            return None
        if self.pos is None:
            # Kodi started `lead` seconds behind the edge as it was when it opened the stream
            self.pos = self.timeline.edge(self.opened) - self.lead
            self.clock = self.opened
        if not paused:
            self.pos += now - self.clock
        self.clock = now
        return self.timeline.state(self.pos - extra)

    def seek(self, offset):
        if self.pos is not None:
            self.pos += offset

    def done(self):
        return self.dead or (not self.marked and time.time() - self.started > GIVE_UP)


class Player(xbmc.Player):
    def __init__(self, svc):
        super().__init__()
        self.svc = svc

    def onAVStarted(self):
        self.svc.event("start")

    def onPlayBackStopped(self):
        self.svc.event("stop")

    def onPlayBackEnded(self):
        self.svc.event("stop")

    def onPlayBackError(self):
        self.svc.event("stop")

    def onPlayBackSeek(self, time_ms, offset_ms):
        self.svc.event(("seek", offset_ms / 1000.0))


class Service(xbmc.Monitor):
    def __init__(self):
        super().__init__()
        self.player = Player(self)
        self.events = []
        self.lock = threading.Lock()
        self.track = None
        self.shown = None              # what was last published
        self.extra = self.read_extra()
        self.skin_checked = 0
        self.publish(False, None, None, force=True)
        if self.player.isPlayingVideo():
            self.events.append("late")     # enabled or updated while something plays

    def onSettingsChanged(self):
        self.extra = self.read_extra()

    def read_extra(self):
        try:
            return float(ADDON.getSetting("live_delay") or 0)
        except ValueError:
            return 0.0

    def event(self, what):
        with self.lock:
            self.events.append(what)

    def start(self, late=False):
        self.track = None
        path = xbmc.getInfoLabel("Player.Filenameandpath")
        try:
            playing = self.player.getPlayingFile()
        except RuntimeError:
            playing = ""
        try:
            if path.startswith("pvr://channels/"):
                url, opened = live_url(None if late else time.time())
                if url and url.startswith("http"):
                    self.track = Live(url, opened)
                    log("live: %s" % url)
                elif not url:
                    log("couldn't find the channel's link in the log", xbmc.LOGWARNING)
                return
            pluto = {}
            try:
                pluto = json.loads(HOME.getProperty(PLUTO) or "{}")
            except ValueError:
                pass
            url = playing if "/stitch/hls/episode/" in playing else None
            if not url and pluto.get("url") and time.time() - pluto.get("at", 0) < 300:
                url = pluto["url"]
            if url:
                HOME.clearProperty(PLUTO)
                self.track = Movie(url)
        except Exception as exc:
            log("can't read what's playing: %s" % exc, xbmc.LOGWARNING)
            self.track = None

    def tick(self):
        with self.lock:
            events, self.events = self.events, []
        for e in events:
            if e in ("start", "late"):
                self.start(late=e == "late")
            elif e == "stop":
                self.track = None
            elif isinstance(e, tuple) and e[0] == "seek" and isinstance(self.track, Live):
                self.track.seek(e[1])
        if self.track and self.track.done():
            log("nothing about ads in this stream: stopped reading it")
            self.track = None
        st = None
        if self.track and self.player.isPlayingVideo():
            paused = xbmc.getCondVisibility("Player.Paused") or xbmc.getCondVisibility("Player.Caching")
            if isinstance(self.track, Live):
                st = self.track.state(paused, self.extra)
            else:
                st = self.track.state(self.player)
        if st:
            self.publish(*st)
        else:
            self.publish(False, None, None)
        now = time.time()
        if now - self.skin_checked > SKIN_EVERY:
            self.skin_checked = now
            self.check_skin()

    def publish(self, ad, left, nxt, force=False):
        t = self.track
        # announce a change of state, or when how long is left / until the next becomes known or unknown
        key = (bool(ad), left is None, nxt is None, t.kind if t else None)
        if key == self.shown and not force:
            return
        was_ad = bool(self.shown and self.shown[0])
        self.shown = key
        info = {"ad": bool(ad), "kind": t.kind if t else None, "source": t.source if t else None,
                "left": round(left) if left is not None else None,
                "next": round(nxt) if nxt is not None else None,
                "at": round(time.time(), 1), "exact": isinstance(t, Movie)}
        if ad:
            HOME.setProperty(PROP, "true")
        else:
            HOME.clearProperty(PROP)
        HOME.setProperty(INFO, json.dumps(info))
        xbmc.executeJSONRPC(json.dumps({
            "jsonrpc": "2.0", "id": 1, "method": "JSONRPC.NotifyAll",
            "params": {"sender": SENDER, "message": "ad", "data": info}}))
        if t and bool(ad) != was_ad:
            log("ad break %s (%s, %s)" % ("starts" if ad else "ends", t.kind, t.source))

    def check_skin(self):
        skin = xbmcvfs.translatePath(skinpatch.SKIN)
        if not os.path.isdir(skin):
            return
        changed = skinpatch.ensure(skin, log)
        if not changed:
            return
        log("AD badge added to %s" % ", ".join(changed))
        if not xbmc.getCondVisibility("Player.HasMedia"):
            xbmc.executebuiltin("ReloadSkin()")
        else:
            log("it shows after the next restart (something is playing)")

    def run(self):
        while not self.abortRequested():
            self.tick()
            if self.waitForAbort(1):
                break
        HOME.clearProperty(PROP)
        HOME.clearProperty(INFO)


if __name__ == "__main__":
    Service().run()
