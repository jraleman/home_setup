#!/usr/bin/env python3
"""Build an IPTV playlist + merged XMLTV guide for IPTV Simple Client.

The iptv-org playlist has no programme guide, and its tvg-ids don't match any
free guide. This script downloads the playlist and several free guides, matches
channels to guide entries (Pluto TV by its channel ID in the stream URL, the
rest by channel name), and writes:

    <out>/playlist.m3u   the playlist, with tvg-ids pointing at the guide
    <out>/guide.xml.gz   one guide with only the channels that matched

If <out>/favourites.json exists, the channels it lists are also put in extra
groups (e.g. "★ Sports") and moved to the top of the playlist, in its order.
Names and stream URLs stay the same, so Kodi keeps them as the same channels.

Point IPTV Simple Client at both files (local paths) and run this daily.
Only the Python standard library is used, so it runs on LibreELEC as-is.
If a download fails, that guide is skipped; if everything fails, the previous
output is kept.

    python3 build-guide.py [--out DIR] [--playlist URL] [--favourites FILE] [--cache DIR]
"""
import argparse
import gzip
import json
import io
import os
import re
import sys
import tempfile
import time
import urllib.request
import xml.etree.ElementTree as ET

PLAYLIST_URL = "https://iptv-org.github.io/iptv/countries/us.m3u"

# (key, url). Order is the priority for name matches.
GUIDES = [
    ("pluto", "https://i.mjh.nz/PlutoTV/us.xml.gz"),
    ("samsung", "https://i.mjh.nz/SamsungTVPlus/us.xml.gz"),
    ("roku", "https://i.mjh.nz/Roku/all.xml.gz"),
    ("epgtalk", "https://raw.githubusercontent.com/acidjesuz/EPGTalk/master/US_guide.xml.gz"),
]

# Stream URL prefixes that tell us which service a channel comes from.
SERVICE_HINTS = [(re.compile(r"jmp2\.uk/plu-"), "pluto"),
                 (re.compile(r"jmp2\.uk/rok-"), "roku"),
                 (re.compile(r"jmp2\.uk/sam-"), "samsung")]
PLUTO_ID = re.compile(r"jmp2\.uk/plu-([0-9a-f]{24})")
EXTINF = re.compile(r'^#EXTINF:(?P<attrs>[^,]*),(?P<name>.*)$')
TVG_ID = re.compile(r'tvg-id="[^"]*"')
GROUP_TITLE = re.compile(r'group-title="([^"]*)"')

UA = "Mozilla/5.0 (X11; Linux aarch64) iptv-guide-builder"


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def fetch(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    return data


def norm(name):
    """Loose channel-name key: lower-case, no punctuation, no (...)/[...] tags."""
    name = re.sub(r"\s*[\(\[][^\)\]]*[\)\]]", "", name)
    name = name.lower().replace("&", "and").replace("+", "plus")
    return re.sub(r"[^a-z0-9]", "", name)


def read_channels(xml_bytes):
    """Return {channel_id: [display names]} from an XMLTV document."""
    chans = {}
    for _, el in ET.iterparse(io.BytesIO(xml_bytes), events=("end",)):
        if el.tag == "channel":
            chans[el.get("id")] = [d.text or "" for d in el.findall("display-name")]
            el.clear()
        elif el.tag == "programme":
            el.clear()
    return chans


def parse_playlist(text):
    """Return a list of [extinf_line, name, url, other_lines] entries."""
    lines = text.splitlines()
    header = lines[0] if lines and lines[0].startswith("#EXTM3U") else "#EXTM3U"
    entries, cur = [], None
    for line in lines[1:] if lines and lines[0].startswith("#EXTM3U") else lines:
        m = EXTINF.match(line)
        if m:
            cur = [line, m.group("name").strip(), None, []]
        elif cur is not None and line and not line.startswith("#"):
            cur[2] = line.strip()
            entries.append(cur)
            cur = None
        elif cur is not None:
            cur[3].append(line)
    return header, entries


def apply_favourites(rows, path):
    """Tag the channels listed in favourites.json with extra groups and move
    them to the top, in the file's order. rows: [extinf, extra, url, name].

    favourites.json:
      {"prefix": "★ ",
       "groups": [{"name": "Sports", "channels": ["Fox Sports 1 (720p)", ...]}]}

    Channels are matched by their exact playlist name first, then loosely
    (ignoring case, punctuation and "(720p)"-style tags)."""
    try:
        with open(path, encoding="utf-8") as f:
            fav = json.load(f)
    except FileNotFoundError:
        return rows
    except ValueError as exc:
        log("favourites: %s is not valid JSON (%s), skipped" % (path, exc))
        return rows
    prefix = fav.get("prefix", "★ ")
    exact, loose = {}, {}
    for i, r in enumerate(rows):
        exact.setdefault(r[3], i)
        loose.setdefault(norm(r[3]), i)
    picked = []
    for group in fav.get("groups", []):
        gname = prefix + group["name"]
        for want in group.get("channels", []):
            i = exact.get(want, loose.get(norm(want)))
            if i is None:
                log("favourites: no channel named %r (group %s)" % (want, group["name"]))
                continue
            extinf = rows[i][0]
            m = GROUP_TITLE.search(extinf)
            if m:
                groups = [g for g in m.group(1).split(";") if g]
                if gname not in groups:
                    groups.append(gname)
                extinf = extinf[:m.start(1)] + ";".join(groups) + extinf[m.end(1):]
            else:
                extinf = extinf.replace("#EXTINF:-1", '#EXTINF:-1 group-title="%s"' % gname, 1)
            rows[i][0] = extinf
            if i not in picked:
                picked.append(i)
    log("favourites: %d channels in %d groups" % (len(picked), len(fav.get("groups", []))))
    first = set(picked)
    return [rows[i] for i in picked] + [r for i, r in enumerate(rows) if i not in first]


def atomic_write(path, data):
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".tmp-")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default="/storage/iptv")
    ap.add_argument("--playlist", default=PLAYLIST_URL)
    ap.add_argument("--favourites", help="favourites file (default: <out>/favourites.json)")
    ap.add_argument("--cache", help="read <key>.xml.gz / playlist.m3u from here instead of downloading (testing)")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    # 1. Playlist
    if args.cache:
        pl_text = open(os.path.join(args.cache, "us.m3u"), encoding="utf-8").read()
    else:
        pl_text = fetch(args.playlist).decode("utf-8", "replace")
    header, entries = parse_playlist(pl_text)
    if len(entries) < 10:
        sys.exit("playlist looks broken (%d channels), keeping the old files" % len(entries))
    log("playlist: %d channels" % len(entries))

    # 2. Guides: channel lists
    guides = {}  # key -> (xml bytes, {id: names})
    for key, url in GUIDES:
        try:
            if args.cache:
                raw = open(os.path.join(args.cache, key + ".xml.gz"), "rb").read()
                raw = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
            else:
                raw = fetch(url)
            chans = read_channels(raw)
            if not chans:
                raise ValueError("no channels")
            guides[key] = (raw, chans)
            log("guide %-8s %5d channels" % (key, len(chans)))
        except Exception as exc:  # one broken guide shouldn't stop the rest
            log("guide %-8s skipped: %s" % (key, exc))
    if not guides:
        sys.exit("no guide could be loaded, keeping the old files")

    by_name = {}  # key -> {normalised name: channel id}
    for key, (_, chans) in guides.items():
        idx = {}
        for cid, names in chans.items():
            for n in names:
                idx.setdefault(norm(n), cid)
        by_name[key] = idx

    # 3. Match playlist channels to guide channels
    used = {}      # (guide key, channel id) -> new id
    matched = {"id": 0, "name": 0}
    rows = []
    for extinf, name, url, extra in entries:
        hit = None
        m = PLUTO_ID.search(url)
        if m and "pluto" in guides and m.group(1) in guides["pluto"][1]:
            hit = ("pluto", m.group(1)); matched["id"] += 1
        else:
            order = [k for k, _ in GUIDES if k in guides]
            for rx, svc in SERVICE_HINTS:  # prefer the channel's own service
                if rx.search(url) and svc in order:
                    order.remove(svc); order.insert(0, svc)
            key_name = norm(name)
            for k in order:
                cid = by_name[k].get(key_name)
                if cid:
                    hit = (k, cid); matched["name"] += 1
                    break
        if hit:
            new_id = used.setdefault(hit, "%s.%s" % hit)
            if TVG_ID.search(extinf):
                extinf = TVG_ID.sub('tvg-id="%s"' % new_id, extinf, count=1)
            else:
                extinf = extinf.replace("#EXTINF:-1", '#EXTINF:-1 tvg-id="%s"' % new_id, 1)
        rows.append([extinf, extra, url, name])
    total = matched["id"] + matched["name"]
    log("matched %d of %d channels (%d by Pluto ID, %d by name)"
        % (total, len(entries), matched["id"], matched["name"]))

    rows = apply_favourites(rows, args.favourites or os.path.join(args.out, "favourites.json"))
    out_lines = [header]
    for extinf, extra, url, _ in rows:
        out_lines.append(extinf)
        out_lines.extend(extra)
        out_lines.append(url)

    # 4. Merged guide with only the used channels, ids renamed
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        gz.write(b'<?xml version="1.0" encoding="UTF-8"?>\n<tv generator-info-name="iptv-guide-builder">\n')
        progs = 0
        wanted = {}
        for (k, cid), new_id in used.items():
            wanted.setdefault(k, {})[cid] = new_id
        for key in wanted:  # channels first, as XMLTV expects
            for _, el in ET.iterparse(io.BytesIO(guides[key][0]), events=("end",)):
                if el.tag == "channel":
                    if el.get("id") in wanted[key]:
                        el.set("id", wanted[key][el.get("id")])
                        el.tail = "\n"
                        gz.write(ET.tostring(el, encoding="utf-8"))
                    el.clear()
                elif el.tag == "programme":
                    el.clear()
        for key in wanted:
            for _, el in ET.iterparse(io.BytesIO(guides[key][0]), events=("end",)):
                if el.tag == "programme":
                    if el.get("channel") in wanted[key]:
                        el.set("channel", wanted[key][el.get("channel")])
                        el.tail = "\n"
                        gz.write(ET.tostring(el, encoding="utf-8"))
                        progs += 1
                    el.clear()
        gz.write(b"</tv>\n")
    log("guide: %d channels, %d programmes" % (len(used), progs))

    # 5. Write both files only now that everything worked
    atomic_write(os.path.join(args.out, "guide.xml.gz"), buf.getvalue())
    atomic_write(os.path.join(args.out, "playlist.m3u"), ("\n".join(out_lines) + "\n").encode("utf-8"))
    log("wrote %s/playlist.m3u and %s/guide.xml.gz" % (args.out, args.out))


if __name__ == "__main__":
    main()
