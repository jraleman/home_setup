#!/usr/bin/env python3
"""Turn YouTube channels into Live TV channels.

Two kinds of channels, both written for IPTV Simple Client:

- **Subscriptions:** every YouTube channel you follow in Grayjay (its
  subscriptions.json), in the group "YouTube". The guide shows the newest
  upload (Shorts and live streams left out).
- **Live channels:** the channels listed in <out>/youtube-channels.json, in
  the groups named there (e.g. "Panamá"). Meant for broadcasters that
  stream their newscasts and events live on YouTube. When the channel is live,
  the guide shows "🔴 EN VIVO: <title>"; otherwise its most recent broadcast.
  With "match", the channel follows the live stream whose title contains that
  text, for YouTube channels running several marathons at once (e.g. a
  "Phineas and Ferb TV" from Disney Channel Animation's live Phineas and Ferb
  episodes); when none is live, the newest matching upload.

Output:

  <out>/youtube.m3u         one channel each, stream URL never changes
  <out>/youtube-guide.xml   what's "on now" for each channel

and <grayjay profile>/latest.json, which the add-on's play_latest action reads
(patch grayjay-kodi-03), so selecting a channel plays what the guide shows.
For live channels the action also checks for a live stream when you press
play, so it doesn't depend on the guide being up to date.

Uses YouTube's public pages and RSS feeds (no API key) and only the Python
standard library. A channel that fails keeps its last known video.
"""
import argparse
import html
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
YOUTUBE_SOURCE = "35ae969a-a7db-11ed-afa1-0242ac120002"  # Grayjay's official YouTube source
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
# "🔴 LIVE! …", "EN VIVO | …", "🔴DIRECTO: …" at the start; "| Disney Channel" at the end
LIVE_PREFIX = re.compile(r"^[\W_]*(?:EN VIVO|EN DIRECTO|DIRECTO|LIVE(?: 24/7)?)\b[\W_]*", re.I)
TITLE_TAIL = re.compile(r"\s*\|[^|]*\b(?:Channel|Disney|Network|Oficial|Official)\b[^|]*$", re.I)
META = re.compile(r'<meta (?:name|property)="(title|og:image|og:description)" content="([^"]*)"')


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


def page_meta(page):
    return {k: html.unescape(v) for k, v in META.findall(page)}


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


def channel_logo(cid, known):
    """The channel's avatar (from its page), cached."""
    if cid not in known:
        page = fetch("https://www.youtube.com/channel/" + cid).decode("utf-8", "replace")
        known[cid] = page_meta(page).get("og:image", "")
    return known[cid]


def player_response(page):
    """The ytInitialPlayerResponse JSON a YouTube watch or /live page embeds."""
    m = re.search(r"ytInitialPlayerResponse\s*=\s*(\{.+?\})\s*;\s*(?:var |</script>)", page)
    try:
        return json.loads(m.group(1)) if m else {}
    except ValueError:
        return {}


def live_now(cid):
    """The channel's current live stream, or None. YouTube's /live page shows
    the live video when there is one. Its player data says whether it's on air
    (isLive, status OK) or only scheduled (isUpcoming, LIVE_STREAM_OFFLINE)."""
    page = fetch("https://www.youtube.com/channel/%s/live" % cid).decode("utf-8", "replace")
    pr = player_response(page)
    vd = pr.get("videoDetails") or {}
    if not (vd.get("isLive") and (pr.get("playabilityStatus") or {}).get("status") == "OK"):
        return None
    vid = vd["videoId"]
    return {
        "url": "https://www.youtube.com/watch?v=" + vid,
        "title": vd.get("title", ""),
        "published": datetime.now(timezone.utc).isoformat(),
        "thumb": "https://i.ytimg.com/vi/%s/hqdefault_live.jpg" % vid,
        "desc": vd.get("shortDescription", ""),
        "live": True,
    }


def _walk(o, key):
    """Every value stored under `key` anywhere in a nested JSON structure."""
    if isinstance(o, dict):
        for k, v in o.items():
            if k == key:
                yield v
            yield from _walk(v, key)
    elif isinstance(o, list):
        for v in o:
            yield from _walk(v, key)


def live_matching(cid, match):
    """A live stream on the channel whose title contains `match` (case
    ignored), from its Live tab, or None. For channels that run several
    marathons at once (e.g. Disney Channel Animation)."""
    page = fetch("https://www.youtube.com/channel/%s/streams" % cid).decode("utf-8", "replace")
    m = re.search(r"var ytInitialData\s*=\s*(\{.+?\});</script>", page)
    data = json.loads(m.group(1)) if m else {}
    for item in _walk(data, "lockupViewModel"):
        title = (((item.get("metadata") or {}).get("lockupMetadataViewModel") or {})
                 .get("title") or {}).get("content", "")
        live = any(b.get("badgeStyle") == "THUMBNAIL_OVERLAY_BADGE_STYLE_LIVE"
                   for b in _walk(item.get("contentImage") or {}, "thumbnailBadgeViewModel"))
        vid = item.get("contentId", "")
        if live and vid and match.lower() in title.lower():
            return {
                "url": "https://www.youtube.com/watch?v=" + vid,
                "title": title.strip(),
                "published": datetime.now(timezone.utc).isoformat(),
                "thumb": "https://i.ytimg.com/vi/%s/hqdefault_live.jpg" % vid,
                "desc": "",
                "live": True,
            }
    return None


def newest_upload(cid, with_streams=False, match=None):
    """Newest upload, no Shorts. Normally from the uploads-without-Shorts-or-
    streams feed (UULF…). with_streams: from the channel feed, which also has
    past live streams (a broadcaster's newscasts usually are)."""
    feeds = ["https://www.youtube.com/feeds/videos.xml?channel_id=" + cid]
    if not with_streams:
        feeds.insert(0, "https://www.youtube.com/feeds/videos.xml?playlist_id=UULF" + cid[2:])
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
            if match and match.lower() not in e.findtext("a:title", "", NS).lower():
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
                    "live": False,
                }
        if best:
            return best
    if match:
        found = search_channel(cid, match)
        if found:
            return found
    raise err or ValueError("no uploads")


def _seconds(length):
    """'1:02:03' or '19:39' -> seconds; 0 if unknown (live, upcoming)."""
    try:
        s = 0
        for part in length.split(":"):
            s = s * 60 + int(part)
        return s
    except ValueError:
        return 0


def search_channel(cid, match):
    """The top video for `match` from the channel's own search, or None. For a
    show that a busy channel uploads too rarely to be in its RSS feed (only the
    15 newest), e.g. Smiling Friends on Adult Swim. Shorts and live streams are
    skipped. YouTube's search doesn't give an exact date, so "published" is
    left empty."""
    page = fetch("https://www.youtube.com/channel/%s/search?query=%s"
                 % (cid, urllib.parse.quote(match))).decode("utf-8", "replace")
    m = re.search(r"var ytInitialData\s*=\s*(\{.+?\});</script>", page)
    data = json.loads(m.group(1)) if m else {}
    for v in _walk(data, "videoRenderer"):
        vid = v.get("videoId", "")
        title = "".join(r.get("text", "") for r in (v.get("title") or {}).get("runs", []))
        url = (((v.get("navigationEndpoint") or {}).get("commandMetadata") or {})
               .get("webCommandMetadata") or {}).get("url", "")
        if (not vid or "/shorts/" in url or match.lower() not in title.lower()
                or _seconds((v.get("lengthText") or {}).get("simpleText", "")) < 60):
            continue
        desc = "".join(r.get("text", "") for s in v.get("detailedMetadataSnippets") or []
                       for r in (s.get("snippetText") or {}).get("runs", []))
        return {
            "url": "https://www.youtube.com/watch?v=" + vid,
            "title": title.strip(),
            "published": "",
            "thumb": "https://i.ytimg.com/vi/%s/hqdefault.jpg" % vid,
            "desc": desc,
            "live": False,
        }
    return None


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
    ap.add_argument("--group", default="YouTube", help="group for subscriptions")
    ap.add_argument("--channels", help="live channels file (default: <out>/youtube-channels.json)")
    args = ap.parse_args()

    # Live channels first (in the file's order), then subscriptions A-Z.
    items = []
    conf = load_json(args.channels or os.path.join(args.out, "youtube-channels.json"), {})
    for g in conf.get("groups", []):
        for c in g.get("channels", []):
            items.append({"name": c["name"], "url": c["url"], "group": g["name"],
                          "source": YOUTUBE_SOURCE, "thumbnail": c.get("logo", ""),
                          "live": True, "match": c.get("match", ""),
                          "label": g.get("live_label", "EN VIVO")})
    subs = load_json(os.path.join(args.profile, "subscriptions.json"), [])
    subs = [s for s in subs
            if "youtube.com" in s.get("url", "") or "youtu.be" in s.get("url", "")]
    for s in sorted(subs, key=lambda s: s.get("name", "").lower()):
        items.append({"name": s.get("name") or s["url"], "url": s["url"], "group": args.group,
                      "source": s.get("source", YOUTUBE_SOURCE),
                      "thumbnail": s.get("thumbnail", ""), "live": False, "match": "",
                      "label": "LIVE"})

    cache_path = os.path.join(args.out, "youtube-cache.json")
    cache = load_json(cache_path, {})
    for k in ("ids", "latest", "logos"):
        cache.setdefault(k, {})

    def key(item, cid):  # one channel can feed several Live TV channels
        return cid + ("|" + item["match"] if item["match"] else "")

    def work(item):
        try:
            cid = channel_id(item["url"], cache["ids"])
        except Exception as exc:
            return item, None, None, "channel lookup failed: %s" % exc
        try:
            if item["live"] and not item["match"] and not item["thumbnail"]:
                item["thumbnail"] = channel_logo(cid, cache["logos"])
            if item["match"]:
                video = live_matching(cid, item["match"]) \
                    or newest_upload(cid, with_streams=True, match=item["match"])
            else:
                video = (live_now(cid) if item["live"] else None) \
                    or newest_upload(cid, with_streams=item["live"])
            if item["match"] and not item["thumbnail"]:
                # show artwork rather than the broadcaster's avatar; kept stable
                # between runs so the channel logo doesn't keep changing
                k = key(item, cid)
                cache["logos"].setdefault(k, video["thumb"].replace("hqdefault_live", "hqdefault"))
                item["thumbnail"] = cache["logos"][k]
            return item, cid, video, None
        except Exception as exc:
            return item, cid, cache["latest"].get(key(item, cid)), "feed failed: %s" % exc

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(work, items))

    now = datetime.now(timezone.utc)
    stop = xmltv_time(now + timedelta(days=2))
    m3u = ["#EXTM3U"]
    xml = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<tv generator-info-name="build-youtube-guide">']
    programmes = []
    latest_map = {}
    seen = set()
    ok = failed = live = 0
    for item, cid, video, err in results:
        name = item["name"]
        if err:
            print("  %s: %s" % (name, err), file=sys.stderr)
        if not cid or not video:
            failed += 1
            continue
        k = key(item, cid)
        if k in seen:  # a live channel you also subscribe to: list it once
            continue
        seen.add(k)
        ok += 1 if not err else 0
        failed += 1 if err else 0
        live += 1 if video.get("live") else 0
        cache["ids"][item["url"]] = cid
        if not video.get("live"):
            cache["latest"][k] = video
        latest_map[item["url"] + ("#" + item["match"] if item["match"] else "")] = {"url": video["url"], "title": video["title"],
                                   "thumb": video["thumb"], "channel": name,
                                   "live": bool(video.get("live"))}

        tvg = "yt." + cid + ("." + re.sub(r"\W+", "", item["match"]).lower() if item["match"] else "")
        logo = item["thumbnail"]
        params = {"action": "play_latest", "source": item["source"], "url": item["url"]}
        if item["live"]:
            params["live"] = "1"
        if item["match"]:
            params["match"] = item["match"]
        stream = PLUGIN + "?" + urllib.parse.urlencode(params)
        # realtime="false": still a channel, but played like a video (normal
        # seek bar and position, instead of live-TV time from the guide).
        m3u.append('#EXTINF:-1 tvg-id=%s tvg-name=%s tvg-logo=%s group-title=%s '
                   'realtime="false",%s' % (
            quoteattr(tvg), quoteattr(name), quoteattr(logo), quoteattr(item["group"]),
            re.sub(r"\s*,\s*", " ", name)))
        m3u.append(stream)

        xml.append('  <channel id=%s><display-name>%s</display-name>%s</channel>' % (
            quoteattr(tvg), escape(name),
            '<icon src=%s/>' % quoteattr(logo) if logo else ""))
        if video.get("live"):
            clean = LIVE_PREFIX.sub("", video["title"])
            clean = TITLE_TAIL.sub("", clean.replace("\u200b", "")).strip()
            title = "🔴 %s: %s" % (item["label"], clean)
            start, end = now - timedelta(minutes=30), xmltv_time(now + timedelta(hours=2))
            desc = video["desc"][:1500]
            date = now
        else:
            published = parse_time(video["published"])
            # a past stream's title often still starts with 🔴; only live gets the dot
            title = video["title"].replace("🔴", "").strip()
            start, end, date = min(published, now), stop, published
            desc = video["desc"][:1500]
            if video["published"]:  # empty when found by search_channel
                desc = "Uploaded %s\n\n%s" % (published.strftime("%a %d %b %Y"), desc)
        programmes.append(
            '  <programme start="%s" stop="%s" channel=%s><title>%s</title>'
            '<desc>%s</desc><date>%s</date>%s</programme>' % (
                xmltv_time(start), end, quoteattr(tvg), escape(title),
                escape(desc), date.strftime("%Y%m%d"),
                '<icon src=%s/>' % quoteattr(video["thumb"]) if video["thumb"] else ""))
    xml += programmes
    xml.append("</tv>")

    if items and not latest_map:
        print("No channel could be loaded; keeping the previous files.", file=sys.stderr)
        return 1

    write_atomic(os.path.join(args.out, "youtube.m3u"), "\n".join(m3u) + "\n")
    write_atomic(os.path.join(args.out, "youtube-guide.xml"), "\n".join(xml) + "\n")
    write_atomic(os.path.join(args.profile, "latest.json"), json.dumps(latest_map, indent=1))
    write_atomic(cache_path, json.dumps(cache))
    print("YouTube guide: %d channel(s), %d live now, %d up to date, %d with errors (%.0fs)"
          % (len(latest_map), live, ok, failed, time.time() - t0))
    return 0


if __name__ == "__main__":
    sys.exit(main())
