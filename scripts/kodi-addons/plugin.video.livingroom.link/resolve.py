"""Turn a page link (Instagram, TikTok, Twitch, X…) into something Kodi can play.

Uses yt-dlp, which knows over a thousand sites. Kodi's own repository only has
the old youtube-dl (script.module.youtube.dl), which no longer handles
Instagram, TikTok or Kick, so this keeps its own copy of yt-dlp: the official
release (one zip file that Python imports directly), checked against the
release's SHA2-256SUMS and refreshed at most once a day, since sites change
often and yt-dlp follows them.

No Kodi imports here, so it runs on a computer too:

    python3 resolve.py https://www.twitch.tv/monstercat     # prints what Kodi would play
"""
import hashlib
import os
import re
import sys
import tempfile
import time
from urllib.parse import quote
from urllib.request import Request, urlopen

RELEASES = "https://github.com/yt-dlp/yt-dlp/releases"
ASSET = "yt-dlp"                      # the pure-Python zip (the others are per-OS executables)
UA = "livingroom-link/1.0 (Kodi add-on)"
REFRESH = 24 * 3600                   # check for a new yt-dlp at most this often
TIMEOUT = 30

# What Kodi plays well: one file or stream with both picture and sound (Kodi
# can't join yt-dlp's separate video-only and audio-only DASH parts), HLS
# included, up to 1080p. Audio-only sites (SoundCloud) fall through to "b".
# Last resort: a video-only HLS variant, played through its master playlist
# (manifest_url), which also lists the sound (Vimeo does this).
FORMAT = ("b[vcodec!=none][acodec!=none][protocol!*=dash][protocol!*=f4m][protocol!*=ism][height<=?1080]"
          "/b[protocol!*=dash][protocol!*=f4m][protocol!*=ism]/b/bv*[protocol*=m3u8][height<=?1080]/bv*[protocol*=m3u8]")


def _get(url):
    with urlopen(Request(url, headers={"User-Agent": UA}), timeout=TIMEOUT) as r:
        return r.geturl(), r.read()


def latest_release():
    """(tag, sha256 of the yt-dlp zip) of the newest release."""
    final, _ = _get(RELEASES + "/latest")              # redirects to …/releases/tag/<tag>
    tag = final.rstrip("/").rsplit("/", 1)[-1]
    _, sums = _get("%s/download/%s/SHA2-256SUMS" % (RELEASES, tag))
    for line in sums.decode().splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == ASSET:
            return tag, parts[0].lower()
    raise RuntimeError("no checksum for %s in release %s" % (ASSET, tag))


def ensure_ytdlp(data_dir, log=print, force=False):
    """Path of a checked yt-dlp zip in data_dir; downloads or refreshes it when due.

    A failed refresh keeps the copy we have (it's only out of date); only with
    no copy at all does it raise.
    """
    path = os.path.join(data_dir, "yt-dlp.zip")
    stamp = os.path.join(data_dir, "yt-dlp.version")
    have = os.path.exists(path)
    if have and not force and time.time() - os.path.getmtime(stamp if os.path.exists(stamp) else path) < REFRESH:
        return path
    try:
        tag, digest = latest_release()
        current = open(stamp).read().split()[:1] if os.path.exists(stamp) else []
        if have and current == [tag]:
            os.utime(stamp)                                  # still the newest: check again tomorrow
            return path
        _, blob = _get("%s/download/%s/%s" % (RELEASES, tag, ASSET))
        if hashlib.sha256(blob).hexdigest() != digest:
            raise RuntimeError("yt-dlp %s doesn't match its published checksum" % tag)
        os.makedirs(data_dir, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=data_dir)
        with os.fdopen(fd, "wb") as f:
            f.write(blob)
        os.replace(tmp, path)
        with open(stamp, "w") as f:
            f.write(tag + "\n")
        log("yt-dlp %s installed" % tag)
    except Exception as exc:
        if not have:
            raise
        log("yt-dlp refresh failed, keeping the current one: %s" % exc)
    return path


def _with_headers(url, headers):
    """Kodi's way of sending headers with a plain URL: url|Name=value&Name=value."""
    if not headers:
        return url
    return url + "|" + "&".join("%s=%s" % (k, quote(str(v), safe="")) for k, v in headers.items())


class _Quiet:
    """yt-dlp's messages go to log (errors come back as the exception anyway)."""
    def __init__(self, log):
        self.log = log

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        if self.log:
            self.log("yt-dlp: " + msg)

    def error(self, msg):
        pass


# vimeo.com pages now want a login in yt-dlp; the same video's embed player doesn't.
VIMEO_PAGE = re.compile(r"https?://(?:www\.)?vimeo\.com/(\d+)(?:/([0-9a-f]+))?/?(?:[?#].*)?$")


def tidy(url):
    m = VIMEO_PAGE.match(url.strip())
    if m:
        return "https://player.vimeo.com/video/%s%s" % (m.group(1), "?h=" + m.group(2) if m.group(2) else "")
    return url.strip()


def resolve(url, ytdlp_zip, log=None):
    """What to play for a page link: {url, headers, kodi_url, hls, title, thumb, live, audio_only}."""
    url = tidy(url)
    if ytdlp_zip not in sys.path:
        sys.path.insert(0, ytdlp_zip)
    import yt_dlp                                          # noqa: E402 (from the zip)

    opts = {"format": FORMAT, "quiet": True, "no_warnings": True, "noplaylist": True,
            "skip_download": True, "socket_timeout": TIMEOUT, "logger": _Quiet(log)}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    if info.get("_type") == "playlist":                    # e.g. an X post or Reddit gallery: the first video
        entries = [e for e in info.get("entries") or [] if e]
        if not entries:
            raise RuntimeError("nothing to play in that link")
        info = entries[0]
    stream = info.get("url")
    proto = info.get("protocol") or ""
    hls = "m3u8" in proto
    if hls and info.get("manifest_url"):
        # The master playlist: every quality (Kodi picks as the connection
        # allows) and the sound, when the variant yt-dlp chose has none.
        stream = info["manifest_url"]
    if not stream:
        raise RuntimeError("no single stream Kodi can play")
    headers = info.get("http_headers") or {}
    return {
        "url": stream,
        "headers": headers,
        "kodi_url": _with_headers(stream, headers),
        "hls": hls,
        "title": info.get("title") or info.get("fulltitle") or "",
        "uploader": info.get("uploader") or info.get("channel") or "",
        "thumb": info.get("thumbnail") or "",
        "live": bool(info.get("is_live")),
        "audio_only": info.get("vcodec") == "none",
        "site": info.get("extractor_key") or "",
        "height": info.get("height"),
    }


def explain(exc):
    """A short reason for the TV, from yt-dlp's long error messages."""
    text = str(exc)
    low = text.lower()
    for needles, why in (
        (("not currently live", "is offline"), "That channel isn't live right now"),
        (("logged-in", "login", "authentication", "cookies", "sign in", "private"), "That one needs a login on the site"),
        (("ip address is blocked", "not available in your country", "geo"), "Blocked in this country"),
        (("unsupported url",), "That site isn't supported"),
        (("404", "not found", "does not exist", "removed", "deleted"), "That video is gone"),
        (("no video", "nothing to play", "requested format"), "No video in that link"),
        (("timed out", "temporary failure", "name or service", "connection"), "The site didn't answer"),
    ):
        if any(n in low for n in needles):
            return why
    return re.sub(r"^ERROR:\s*(\[[^\]]*\]\s*)?", "", text).strip()[:80] or "Something went wrong"


if __name__ == "__main__":
    data = os.environ.get("YTDLP_DIR") or os.path.join(os.path.expanduser("~"), ".cache", "livingroom-link")
    zip_path = ensure_ytdlp(data)
    for link in sys.argv[1:]:
        t = time.time()
        try:
            r = resolve(link, zip_path)
            kind = "audio" if r["audio_only"] else "%sp" % r["height"] if r["height"] else "video"
            print("OK   %-11s %-6s %s%s · %s (%.1f s)" % (r["site"], kind, "LIVE " if r["live"] else "",
                  r["title"][:60], "HLS" if r["hls"] else "file", time.time() - t))
        except Exception as exc:
            print("FAIL %s: %s" % (link, explain(exc)))
