#!/usr/bin/env python3
"""Build the Music section's radio stations: a playlist for IPTV Simple Client.

    python3 build-radio.py [--stations stations.json] [--out radio.m3u] [--logos DIR] [--cache DIR]

stations.json lists the stations by genre, each by its Radio Browser ID
(radio-browser.info, a free directory of internet radio). For each one this:

  1. asks Radio Browser for its current stream address and logo (stations
     move their streams now and then; the ID stays the same),
  2. checks that the stream plays (a few seconds of audio),
  3. writes it to radio.m3u, marked radio="true", with the genre as its
     group, so each genre is a channel group under Kodi's Radio. A station
     whose logo is missing or doesn't load gets logos/<ID>.png (make-logos.py).

A station that doesn't answer keeps its place for 3 days with its last
working address (streams have bad hours); after that it's left out until it
comes back. If Radio Browser can't be reached, the last addresses it gave
are used. If no station at all plays, the previous playlist is kept.

Standard library only, so it runs on LibreELEC unchanged.
"""
import argparse
import json
import os
import socket
import ssl
import sys
import time
import urllib.parse
import urllib.request
import concurrent.futures

HERE = os.path.dirname(os.path.abspath(__file__))
API_HOSTS = ["de1.api.radio-browser.info", "de2.api.radio-browser.info", "fi1.api.radio-browser.info"]
UA = "home-setup-radio/1.0"           # Radio Browser asks for a name that says what's asking
GRACE = 3 * 24 * 3600                 # keep a silent station this long
MIN_BYTES = 4096                      # this much audio counts as playing


def log(msg):
    print(msg, flush=True)


def lookup(uuids):
    """{uuid: Radio Browser record} for the stations, from the first server that answers."""
    for host in API_HOSTS:
        url = "https://%s/json/stations/byuuid?%s" % (host, urllib.parse.urlencode({"uuids": ",".join(uuids)}))
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=20) as r:
                return {s["stationuuid"]: s for s in json.load(r)}
        except (OSError, ValueError) as exc:
            log("Radio Browser %s: %s" % (host, exc))
    return None


def plays(url, timeout=8, hops=4):
    """Does the stream send audio? Speaks just enough HTTP to also accept the
    old SHOUTcast servers that answer "ICY 200 OK" (urllib refuses those)."""
    for _ in range(hops):
        u = urllib.parse.urlsplit(url)
        port = u.port or (443 if u.scheme == "https" else 80)
        path = (u.path or "/") + ("?" + u.query if u.query else "")
        try:
            sock = socket.create_connection((u.hostname, port), timeout=timeout)
            if u.scheme == "https":
                sock = ssl.create_default_context().wrap_socket(sock, server_hostname=u.hostname)
            with sock:
                sock.sendall(("GET %s HTTP/1.0\r\nHost: %s\r\nUser-Agent: %s\r\nIcy-MetaData: 0\r\n\r\n"
                              % (path, u.netloc, UA)).encode())
                data = b""
                deadline = time.time() + timeout
                while b"\r\n\r\n" not in data and time.time() < deadline and len(data) < 65536:
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    data += chunk
                head, _, body = data.partition(b"\r\n\r\n")
                lines = head.decode("latin-1").split("\r\n")
                status = lines[0].split()
                headers = {k.strip().lower(): v.strip() for k, _, v in (l.partition(":") for l in lines[1:])}
                if len(status) < 2:
                    return False
                if status[1] in ("301", "302", "303", "307", "308") and headers.get("location"):
                    url = urllib.parse.urljoin(url, headers["location"])
                    continue
                if status[1] != "200" or headers.get("content-type", "").startswith("text/html"):
                    return False
                while len(body) < MIN_BYTES and time.time() < deadline:
                    chunk = sock.recv(8192)
                    if not chunk:
                        break
                    body += chunk
                return len(body) >= MIN_BYTES
        except (OSError, ValueError):
            return False
    return False


def logo_loads(url):
    """Does the logo address give a picture? (Some stations' logos are gone or refuse Kodi.)"""
    if not url or not url.startswith("http"):
        return bool(url) and os.path.exists(url)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Kodi/21 " + UA})
        with urllib.request.urlopen(req, timeout=8) as r:
            return r.headers.get("Content-Type", "").startswith("image/") and len(r.read(65536)) > 200
    except (OSError, ValueError):
        return False


def m3u_attr(text):
    return str(text).replace('"', "'").replace("\n", " ").strip()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stations", default=os.path.join(HERE, "stations.json"))
    ap.add_argument("--out", default="radio.m3u")
    ap.add_argument("--logos", default=None, help="stand-in logos (default: logos/ next to --stations)")
    ap.add_argument("--cache", default=None, help="folder for radio-cache.json (default: next to --out)")
    args = ap.parse_args()

    with open(args.stations, encoding="utf-8") as fh:
        groups = json.load(fh)["groups"]
    cache_path = os.path.join(args.cache or os.path.dirname(os.path.abspath(args.out)), "radio-cache.json")
    try:
        with open(cache_path) as fh:
            cache = json.load(fh)
    except (OSError, ValueError):
        cache = {}

    logos = args.logos or os.path.join(os.path.dirname(os.path.abspath(args.stations)), "logos")
    wanted = [s["uuid"] for g in groups for s in g["stations"]]
    found = lookup(wanted)
    if found is None:
        log("Radio Browser unreachable: using the last addresses it gave")
        found = {}
    jobs = {}
    for g in groups:
        for s in g["stations"]:
            rec = found.get(s["uuid"])
            old = cache.get(s["uuid"], {})
            url = (rec or {}).get("url_resolved") or (rec or {}).get("url") or old.get("url")
            logo = s.get("logo") or (rec or {}).get("favicon") or old.get("logo", "")
            if not rec and s["uuid"] not in cache:
                log("%s: not in Radio Browser (wrong ID?)" % s["name"])
            jobs[s["uuid"]] = (s, url, logo)

    def check(item):
        s, url, logo = item
        return bool(url) and (plays(url) or plays(url))   # a second try for a slow start
    with concurrent.futures.ThreadPoolExecutor(8) as ex:
        ok = dict(zip(jobs, ex.map(check, jobs.values())))
        good_logo = dict(zip(jobs, ex.map(lambda item: logo_loads(item[2]), jobs.values())))
    for uuid, (s, url, logo) in jobs.items():
        stand_in = os.path.join(logos, uuid + ".png")
        if not good_logo[uuid] and os.path.exists(stand_in):
            jobs[uuid] = (s, url, stand_in)

    now = time.time()
    lines = ["#EXTM3U"]
    count = kept = 0
    for g in groups:
        for s in g["stations"]:
            st, url, logo = jobs[s["uuid"]]
            old = cache.get(s["uuid"], {})
            if ok[s["uuid"]]:
                cache[s["uuid"]] = {"url": url, "logo": logo, "ok": now}
            elif old.get("ok", 0) > now - GRACE:
                url, logo = old["url"], old.get("logo", logo)
                kept += 1
                log("%s: doesn't answer, kept (last played %s)" % (s["name"], time.strftime("%Y-%m-%d", time.localtime(old["ok"]))))
            else:
                log("%s: doesn't play, left out" % s["name"])
                continue
            lines.append('#EXTINF:-1 tvg-id="rb.%s" tvg-name="%s" tvg-logo="%s" group-title="%s" radio="true",%s'
                         % (s["uuid"], m3u_attr(s["name"]), m3u_attr(logo), m3u_attr(g["name"]), s["name"]))
            lines.append(url)
            count += 1

    if not any(ok.values()):
        log("No station played (is the network down?): the previous playlist stays")
        return 1
    tmp = args.out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    os.replace(tmp, args.out)
    with open(cache_path + ".tmp", "w") as fh:
        json.dump(cache, fh, indent=1)
    os.replace(cache_path + ".tmp", cache_path)
    log("%d stations in %d genres (%d kept from earlier, %d left out) -> %s"
        % (count, len(groups), kept, len(wanted) - count, args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
