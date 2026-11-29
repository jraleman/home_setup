#!/usr/bin/env python3
"""Build an IPTV playlist + merged XMLTV guide for IPTV Simple Client.

The iptv-org playlist has no programme guide, and its tvg-ids don't match any
free guide. This script downloads the playlist and several free guides, matches
channels to guide entries (Pluto TV by its channel ID in the stream URL, the
rest by channel name), and writes:

    <out>/playlist.m3u   the playlist, with tvg-ids pointing at the guide
    <out>/guide.xml.gz   one guide with only the channels that matched

With --pluto-all, every Pluto TV channel the iptv-org list is missing is
added too (Pluto's official streams, grouped by Pluto's own categories).

If <out>/favourites.json exists, the channels it lists are also put in extra
groups (e.g. "★ Sports") and moved to the top of the playlist, in its order.
Names and stream URLs stay the same, so Kodi keeps them as the same channels.

Point IPTV Simple Client at both files (local paths) and run this daily.
Only the Python standard library is used, so it runs on LibreELEC as-is.
If a download fails, that guide is skipped; if everything fails, the previous
output is kept.

    python3 build-guide.py [--out DIR] [--playlist URL] [--pluto-all] [--favourites FILE] [--cache DIR]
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
PLUTO_CHANNELS = "https://api.pluto.tv/v2/channels.json"  # Pluto's public lineup (US)
PLUTO_SKIP = re.compile(r"\btest", re.I)  # Pluto's own test channels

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


def add_pluto(rows, used, guides):
    """Append every Pluto TV channel that isn't in the playlist yet, with its
    official stream (jmp2.uk/plu-<id>), logo, guide and Pluto's category as
    its group. Returns how many were added."""
    have = {m.group(1) for r in rows for m in [PLUTO_ID.search(r[2])] if m}
    try:
        lineup = json.loads(fetch(PLUTO_CHANNELS, timeout=60))
    except Exception as exc:
        log("pluto: lineup not loaded (%s), skipped" % exc)
        return 0
    # iptv-org sometimes lists a Pluto channel under an ID Pluto no longer
    # uses (the stream fails). Point those at the current ID, matched by name.
    current = {c.get("_id") for c in lineup}
    by_name = {norm(c.get("name", "")): c.get("_id") for c in lineup}
    fixed = 0
    for r in rows:
        m = PLUTO_ID.search(r[2])
        if m and m.group(1) not in current and by_name.get(norm(r[3])) not in (None, m.group(1)):
            new = by_name[norm(r[3])]
            r[2] = "https://jmp2.uk/plu-%s.m3u8" % new
            have.discard(m.group(1))
            have.add(new)
            fixed += 1
    if fixed:
        log("pluto: updated %d outdated channel IDs" % fixed)
    # ...and sometimes under an old name (a Pluto ID can be reused for a new
    # channel). Pluto's current name wins, so favourites can find it.
    names = {c.get("_id"): c.get("name", "") for c in lineup}
    renamed = 0
    for r in rows:
        m = PLUTO_ID.search(r[2])
        new = names.get(m.group(1)) if m else None
        if new and norm(new) != norm(r[3]):
            r[0] = r[0][:r[0].rindex(",") + 1] + new
            r[3] = new
            renamed += 1
    if renamed:
        log("pluto: renamed %d channels to Pluto's current names" % renamed)
    added = 0
    for ch in sorted(lineup, key=lambda c: c.get("number", 0)):
        cid, name, cat = ch.get("_id", ""), ch.get("name", ""), ch.get("category", "")
        if not cid or cid in have or PLUTO_SKIP.search(cat) or PLUTO_SKIP.search(name):
            continue
        attrs = ""
        if "pluto" in guides and cid in guides["pluto"][1]:
            attrs += ' tvg-id="%s"' % used.setdefault(("pluto", cid), "pluto." + cid)
        logo = (ch.get("colorLogoPNG") or {}).get("path", "")
        if logo:
            attrs += ' tvg-logo="%s"' % logo
        if cat:
            attrs += ' group-title="%s"' % cat.replace('"', "'")
        rows.append(["#EXTINF:-1%s,%s" % (attrs, name), [],
                     "https://jmp2.uk/plu-%s.m3u8" % cid, name])
        have.add(cid)
        added += 1
    log("pluto: added %d channels (%d in Pluto's lineup)" % (added, len(lineup)))
    return added


def apply_favourites(rows, path, used, guides):
    """Tag the channels listed in favourites.json with extra groups and move
    them to the top, in the file's order. rows: [extinf, extra, url, name].

    favourites.json:
      {"prefix": "★ ",
       "groups": [{"name": "Sports", "channels": ["Fox Sports 1 (720p)", ...]}]}

    A channel is a playlist name: matched by its exact name first, then
    loosely (ignoring case, punctuation and "(720p)"-style tags). It can also
    be a channel the playlist doesn't have, added to it:
      {"name": "Law & Order", "pluto": "<Pluto TV channel id>"}  (with its guide)
      {"name": "Some channel", "url": "https://.../index.m3u8"}"""
    try:
        with open(path, encoding="utf-8") as f:
            fav = json.load(f)
    except FileNotFoundError:
        return rows
    except ValueError as exc:
        log("favourites: %s is not valid JSON (%s), skipped" % (path, exc))
        return rows
    prefix = fav.get("prefix", "★ ")
    exact, loose, by_pluto = {}, {}, {}
    for i, r in enumerate(rows):
        exact.setdefault(r[3], i)
        loose.setdefault(norm(r[3]), i)
        m = PLUTO_ID.search(r[2])
        if m:
            by_pluto.setdefault(m.group(1), i)
    picked = []
    for group in fav.get("groups", []):
        gname = prefix + group["name"]
        for want in group.get("channels", []):
            if isinstance(want, dict) and want.get("pluto") in by_pluto:
                want = rows[by_pluto[want["pluto"]]][3]  # already there (e.g. --pluto-all)
            if isinstance(want, dict):  # a channel the playlist doesn't have
                url, tvg = want.get("url"), ""
                if want.get("pluto"):
                    url = url or "https://jmp2.uk/plu-%s.m3u8" % want["pluto"]
                    if "pluto" in guides and want["pluto"] in guides["pluto"][1]:
                        tvg = used.setdefault(("pluto", want["pluto"]), "pluto." + want["pluto"])
                if not url:
                    log("favourites: %r has no url or pluto id" % want.get("name"))
                    continue
                attrs = ' tvg-id="%s"' % tvg if tvg else ""
                if want.get("logo"):
                    attrs += ' tvg-logo="%s"' % want["logo"]
                rows.append(['#EXTINF:-1%s group-title="%s",%s' % (attrs, gname, want["name"]),
                             [], url, want["name"]])
                picked.append(len(rows) - 1)
                continue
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
    ap.add_argument("--pluto-all", action="store_true",
                    help="also add every Pluto TV channel the playlist is missing")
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

    if args.pluto_all:
        add_pluto(rows, used, guides)
    rows = apply_favourites(rows, args.favourites or os.path.join(args.out, "favourites.json"),
                            used, guides)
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
