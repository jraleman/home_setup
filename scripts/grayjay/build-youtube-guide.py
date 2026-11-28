#!/usr/bin/env python3
"""Turn the YouTube channels you follow in Grayjay into Live TV channels.

Reads Grayjay's subscription list on the Pi and, for every YouTube channel in
it, looks up the newest upload (YouTube's public RSS feeds, no API key).
Writes, for IPTV Simple Client:

  <out>/youtube.m3u         one channel per subscription, group "YouTube"
  <out>/youtube-guide.xml   the newest upload as what's "on now"

and <grayjay profile>/latest.json, which the add-on's play_latest action reads
(patch grayjay-kodi-03), so selecting a channel plays the video the guide shows.
Each channel's stream URL never changes, so Kodi keeps it as the same channel.

Standard library only. A channel whose feed fails keeps its last known video.
"""
import argparse
import json
import os
import re
import sys
import tempfile
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape, quoteattr

PROFILE = "/storage/.kodi/userdata/addon_data/plugin.video.grayjay"
PLUGIN = "plugin://plugin.video.grayjay/"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux aarch64) build-youtube-guide",
    "Cookie": "SOCS=CAI",  # skip the EU cookie-consent page
}
NS = {
    "a": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "media": "http://search.yahoo.com/mrss/",
}
CHANNEL_ID = re.compile(r"/channel/(UC[\w-]{22})")
PAGE_ID = [
    re.compile(r'<link rel="canonical" href="https://www\.youtube\.com/channel/(UC[\w-]{22})"'),
    re.compile(r'"externalId":"(UC[\w-]{22})"'),
    re.compile(r'"channelId":"(UC[\w-]{22})"'),
]


def fetch(url, timeout=20):
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def write_atomic(path, data):
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data.encode("utf-8") if isinstance(data, str) else data)
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def channel_id(url, known):
    """UC… id for a channel URL (/channel/UC…, /@handle, /c/…, /user/…)."""
    m = CHANNEL_ID.search(url)
    if m:
        return m.group(1)
    if url in known:
        return known[url]
    page = fetch(url).decode("utf-8", "replace")
    for rx in PAGE_ID:
        m = rx.search(page)
        if m:
            return m.group(1)
    raise ValueError("no channel id on page")


def newest_upload(cid):
    """Newest long-form upload: the uploads-without-Shorts feed (UULF…),
    falling back to the channel feed minus Shorts."""
    feeds = [
        "https://www.youtube.com/feeds/videos.xml?playlist_id=UULF" + cid[2:],
        "https://www.youtube.com/feeds/videos.xml?channel_id=" + cid,
    ]
    err = None
    for feed in feeds:
        try:
            root = ET.fromstring(fetch(feed))
        except Exception as exc:  # 404 for some channels, network errors
            err = exc
            continue
        best = None
        for e in root.findall("a:entry", NS):
            link = e.find("a:link", NS)
            href = link.get("href", "") if link is not None else ""
            vid = e.findtext("yt:videoId", "", NS)
            if not vid or "/shorts/" in href:
                continue
            published = e.findtext("a:published", "", NS)
            if best is None or published > best["published"]:
                group = e.find("media:group", NS)
                thumb = group.find("media:thumbnail", NS) if group is not None else None
                best = {
                    "url": "https://www.youtube.com/watch?v=" + vid,
                    "title": e.findtext("a:title", "", NS),
                    "published": published,
                    "thumb": thumb.get("url", "") if thumb is not None else "",
                    "desc": (group.findtext("media:description", "", NS)
                             if group is not None else ""),
                }
        if best:
            return best
    raise err or ValueError("no uploads")


def xmltv_time(dt):
    return dt.strftime("%Y%m%d%H%M%S +0000")


def parse_time(s):
    try:
        return datetime.fromisoformat(s).astimezone(timezone.utc)
    except ValueError:
        return datetime.now(timezone.utc)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--profile", default=PROFILE,
                    help="Grayjay add-on data folder (default: %(default)s)")
    ap.add_argument("--out", default="/storage/iptv",
                    help="folder for youtube.m3u / youtube-guide.xml (default: %(default)s)")
    ap.add_argument("--group", default="YouTube", help="channel group name")
    args = ap.parse_args()

    subs = load_json(os.path.join(args.profile, "subscriptions.json"), [])
    subs = [s for s in subs
            if "youtube.com" in s.get("url", "") or "youtu.be" in s.get("url", "")]
    cache_path = os.path.join(args.out, "youtube-cache.json")
    cache = load_json(cache_path, {"ids": {}, "latest": {}})

    def work(sub):
        url = sub["url"]
        try:
            cid = channel_id(url, cache["ids"])
        except Exception as exc:
            return sub, None, None, "channel lookup failed: %s" % exc
        try:
            return sub, cid, newest_upload(cid), None
        except Exception as exc:
            return sub, cid, cache["latest"].get(cid), "feed failed: %s" % exc

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(work, subs))

    now = datetime.now(timezone.utc)
    stop = xmltv_time(now + timedelta(days=2))
    m3u = ["#EXTM3U"]
    xml = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<tv generator-info-name="build-youtube-guide">']
    programmes = []
    latest_map = {}
    ok = failed = 0
    for sub, cid, video, err in sorted(results, key=lambda r: r[0].get("name", "").lower()):
        name = sub.get("name") or sub["url"]
        if err:
            print("  %s: %s" % (name, err), file=sys.stderr)
        if not cid or not video:
            failed += 1
            continue
        ok += 1 if not err else 0
        failed += 1 if err else 0
        cache["ids"][sub["url"]] = cid
        cache["latest"][cid] = video
        latest_map[sub["url"]] = {"url": video["url"], "title": video["title"],
                                  "thumb": video["thumb"], "channel": name}

        tvg = "yt." + cid
        logo = sub.get("thumbnail", "")
        stream = PLUGIN + "?" + urllib.parse.urlencode(
            {"action": "play_latest", "source": sub.get("source", ""), "url": sub["url"]})
        # realtime="false": still a channel, but played like a video (normal
        # seek bar and position, instead of live-TV time from the guide).
        m3u.append('#EXTINF:-1 tvg-id=%s tvg-name=%s tvg-logo=%s group-title=%s '
                   'realtime="false",%s' % (
            quoteattr(tvg), quoteattr(name), quoteattr(logo), quoteattr(args.group),
            re.sub(r"\s*,\s*", " ", name)))
        m3u.append(stream)

        xml.append('  <channel id=%s><display-name>%s</display-name>%s</channel>' % (
            quoteattr(tvg), escape(name),
            '<icon src=%s/>' % quoteattr(logo) if logo else ""))
        published = parse_time(video["published"])
        start = min(published, now)
        desc = "Uploaded %s\n\n%s" % (published.strftime("%a %d %b %Y"), video["desc"][:1500])
        programmes.append(
            '  <programme start="%s" stop="%s" channel=%s><title>%s</title>'
            '<desc>%s</desc><date>%s</date>%s</programme>' % (
                xmltv_time(start), stop, quoteattr(tvg), escape(video["title"]),
                escape(desc), published.strftime("%Y%m%d"),
                '<icon src=%s/>' % quoteattr(video["thumb"]) if video["thumb"] else ""))
    xml += programmes
    xml.append("</tv>")

    if subs and not latest_map:
        print("No channel could be loaded; keeping the previous files.", file=sys.stderr)
        return 1

    write_atomic(os.path.join(args.out, "youtube.m3u"), "\n".join(m3u) + "\n")
    write_atomic(os.path.join(args.out, "youtube-guide.xml"), "\n".join(xml) + "\n")
    write_atomic(os.path.join(args.profile, "latest.json"), json.dumps(latest_map, indent=1))
    write_atomic(cache_path, json.dumps(cache))
    print("YouTube guide: %d channel(s), %d up to date, %d with errors (%.0fs)"
          % (len(latest_map), ok, failed, time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
