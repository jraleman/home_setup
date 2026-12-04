"""Tell ad breaks from the programme in HLS playlists.

No Kodi imports, so it can be tried on a computer:

    python3 adbreaks.py <playlist.m3u8>...

Free streaming TV stitches its ads into the stream itself, so to Kodi it is
one long video. The playlists still give the ads away, each service in its
own way:

  Pluto TV          Programme segments come from /clip/ (shows, movies) or
                    /live/ (live feeds); everything else (ads, Pluto's own
                    promos) is a break.
  Wurl, Stirr, ...  #EXT-X-CUE-OUT ... #EXT-X-CUE-IN around the break
                    (SCTE-35 cues); Wurl also writes tag=ad on each segment.
  Amagi             Each segment's link says media_type=C for the programme,
                    something else (M) during a break. Some Amagi channels
                    hide the link; those can't be read.

Channels with none of these are never labelled.
"""
import re
import urllib.parse

def classify(uri, title=""):
    """True for an ad, False for the programme, None when the segment says nothing."""
    if "tag=ad" in title:
        return True
    if "tag=content" in title:
        return False
    parts = urllib.parse.urlsplit(uri)
    host = parts.netloc.lower()
    if "pluto" in host:
        return "/clip/" not in parts.path and "/live/" not in parts.path
    q = urllib.parse.parse_qs(parts.query)
    if "media_type" in q:
        return q["media_type"][0].upper() != "C"
    return None


def parse(text, base=""):
    """A media playlist as a dict:
        seq       media sequence number of the first segment
        target    target duration (s)
        vod       True when the playlist is complete (#EXT-X-ENDLIST)
        marked    True when anything in it tells ads from programme
        segments  [{"seq", "dur", "ad" (True/False/None), "uri"}]
    """
    seq = 0
    target = 6.0
    vod = False
    marked = False
    in_cue = False
    segs = []
    title = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#EXT-X-MEDIA-SEQUENCE:"):
            seq = int(float(line.split(":", 1)[1]))
        elif line.startswith("#EXT-X-TARGETDURATION:"):
            target = float(line.split(":", 1)[1])
        elif line.startswith("#EXT-X-ENDLIST"):
            vod = True
        elif line.startswith("#EXT-X-CUE-OUT"):      # also -CONT, a break already under way
            in_cue = marked = True
        elif line.startswith("#EXT-X-CUE-IN"):
            in_cue = False
            marked = True
        elif line.startswith("#EXTINF:"):
            body = line[8:]
            title = body.split(",", 1)[1] if "," in body else ""
            try:
                dur = float(body.split(",", 1)[0])
            except ValueError:
                dur = target
            segs.append({"dur": dur, "title": title})
        elif not line.startswith("#") and segs and "uri" not in segs[-1]:
            uri = urllib.parse.urljoin(base, line)
            s = segs[-1]
            ad = classify(uri, s.pop("title"))
            if in_cue:
                ad = True
            if ad is not None:
                marked = True
            s.update(seq=seq + len(segs) - 1, ad=ad, uri=uri)
    segs = [s for s in segs if "uri" in s]
    return {"seq": seq, "target": target, "vod": vod, "marked": marked, "segments": segs}


def variant(text, base):
    """The first variant of a master playlist, or None if this is already a media playlist."""
    if "#EXT-X-STREAM-INF" not in text:
        return None
    lines = [l.strip() for l in text.splitlines()]
    for i, line in enumerate(lines):
        if line.startswith("#EXT-X-STREAM-INF"):
            for nxt in lines[i + 1:]:
                if nxt and not nxt.startswith("#"):
                    return urllib.parse.urljoin(base, nxt)
    return None


def breaks(playlist):
    """A complete (VOD) playlist's ad breaks as [start, length] in seconds, and its length."""
    t = 0.0
    out = []
    for s in playlist["segments"]:
        if s["ad"]:
            if out and abs(out[-1][0] + out[-1][1] - t) < 0.01:
                out[-1][1] += s["dur"]
            else:
                out.append([t, s["dur"]])
        t += s["dur"]
    return [[round(a, 3), round(b, 3)] for a, b in out], round(t, 3)


def at(breaks_list, pos):
    """For a position (s) in a VOD stream: (in a break?, seconds left in it, seconds to the next one)."""
    for start, length in breaks_list:
        if start <= pos < start + length:
            return True, start + length - pos, None
        if start > pos:
            return False, None, start - pos
    return False, None, None


class Timeline:
    """A live channel's segments, laid out on the wall clock.

    Each fetch of the playlist is stamped with the time it was read. The
    newest segment ends about then ("the live edge"); every earlier one
    ends that much sooner. So each segment gets the wall-clock time at
    which it reached the edge, and a player that's N seconds behind the
    edge shows, now, the segment that reached the edge N seconds ago.
    """

    KEEP = 15 * 60          # forget segments older than this
    WINDOW = 90             # the live edge: the earliest it was seen over this long

    def __init__(self):
        self.segs = {}       # seq -> [start, dur, ad]   (start on the stream's own clock)
        self.edges = []      # (fetched_at, fetched_at - stream edge)

    def add(self, playlist, fetched_at):
        segs = playlist["segments"]
        if not segs:
            return
        known = [s for s in segs if s["seq"] in self.segs]
        if known:
            # carry the stream clock over from a segment seen before
            k = known[0]
            t0 = self.segs[k["seq"]][0] - sum(s["dur"] for s in segs[:segs.index(k)])
        else:
            # new or reset stream: put its edge where the clock says it is
            total = sum(s["dur"] for s in segs)
            t0 = fetched_at - self.offset() - total if self.edges else 0.0
        t = t0
        for s in segs:
            self.segs[s["seq"]] = [t, s["dur"], s["ad"]]
            t += s["dur"]
        self.edges.append((fetched_at, fetched_at - t))
        self.edges = [e for e in self.edges if e[0] > fetched_at - self.WINDOW]
        cutoff = t - self.KEEP
        for seq in [q for q, v in self.segs.items() if v[0] + v[1] < cutoff]:
            del self.segs[seq]

    def offset(self):
        """Wall clock minus stream clock at the live edge (the smallest seen lately)."""
        return min(o for _, o in self.edges)

    def edge(self, now):
        """The live edge, on the stream clock, at wall-clock time `now`."""
        return now - self.offset()

    def state(self, pos):
        """At a position on the stream clock: (in a break?, seconds left, seconds to the next break).

        Seconds left / to the next break are only what the playlist has
        shown so far (live playlists only reach a little ahead), else None.
        """
        rows = sorted(self.segs.values())
        cur = None
        for i, (start, dur, ad) in enumerate(rows):
            if start <= pos < start + dur:
                cur = i
                break
        if cur is None:
            return False, None, None
        if rows[cur][2]:
            end = rows[cur][0] + rows[cur][1]
            for start, dur, ad in rows[cur + 1:]:
                if not ad:
                    return True, end - pos, None
                end = start + dur
            return True, None, None
        for start, dur, ad in rows[cur + 1:]:
            if ad:
                return False, None, start - pos
        return False, None, None


if __name__ == "__main__":
    import sys
    for path in sys.argv[1:]:
        with open(path) as fh:
            p = parse(fh.read(), "https://example.invalid/")
        ads = "".join("A" if s["ad"] else ("." if s["ad"] is False else "?") for s in p["segments"])
        line = "%s: %s%s" % (path, "vod " if p["vod"] else "", ads or "-")
        if p["vod"]:
            b, total = breaks(p)
            line += "\n  %d breaks in %.0f s: %s" % (len(b), total, ", ".join("%.0f+%.0f" % (s, l) for s, l in b))
        print(line)
