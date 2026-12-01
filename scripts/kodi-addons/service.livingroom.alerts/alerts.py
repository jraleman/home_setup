"""Emergencies only: official warnings for the places we care about.

No Kodi imports here, so it runs on a computer too:

    python3 alerts.py            # prints what the TV would show right now

Sources (no API keys):

- US National Weather Service (api.weather.gov): the active warnings for a
  point, US places only. Only the events in WARNINGS are kept, everything
  else (watches, advisories, statements) is left out.
- USGS earthquakes (earthquake.usgs.gov): the M4.5+ feed of the last day,
  kept when it's at least MIN_MAGNITUDE and within QUAKE_MILES of a place.
"""
import json
import math
import time
from datetime import datetime, timedelta, timezone
from urllib.request import Request, urlopen

TIMEOUT = 15
UA = "livingroom-alerts/1.0 (Kodi add-on)"   # api.weather.gov wants a User-Agent

# name, latitude, longitude, US (National Weather Service covers it)
PLACES = (
    ("Tempe", 33.4255, -111.9400, True),
    ("Mayfield, KY", 36.7417, -88.6367, True),
    ("Panama City", 8.9936, -79.5197, False),
)

# National Weather Service events that count as an emergency.
WARNINGS = {
    "Tornado Warning",
    "Hurricane Warning",
    "Extreme Wind Warning",
    "Tsunami Warning",
    "Flash Flood Warning",       # includes Flash Flood Emergencies
    "Dust Storm Warning",
    "Extreme Heat Warning",
    "Excessive Heat Warning",    # its name before March 2025
}
# A warning the NWS tags as catastrophic is an "emergency".
EMERGENCY_TAGS = {"tornadoDamageThreat": "Tornado Emergency",
                  "flashFloodDamageThreat": "Flash Flood Emergency"}

MIN_MAGNITUDE = 5.0
QUAKE_MILES = 150
QUAKE_MAX_AGE = timedelta(hours=6)     # older quakes aren't news any more
QUAKE_FEED = "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_day.geojson"
NWS_ALERTS = "https://api.weather.gov/alerts/active?status=actual&message_type=alert,update&point=%.4f,%.4f"


def get_json(url):
    req = Request(url, headers={"User-Agent": UA, "Accept": "application/geo+json"})
    with urlopen(req, timeout=TIMEOUT) as r:
        return json.load(r)


def miles(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * 3958.8 * math.asin(math.sqrt(a))


def clock(dt):
    """'5:45 PM' in the Pi's own time zone (Phoenix)."""
    return dt.astimezone().strftime("%I:%M %p").lstrip("0")


def weather_alerts(name, lat, lon):
    """[{id, refs, heading, message}] for the warnings in WARNINGS at one point."""
    out = []
    for f in get_json(NWS_ALERTS % (lat, lon)).get("features", []):
        p = f.get("properties", {})
        event = p.get("event", "")
        if event not in WARNINGS:
            continue
        params = p.get("parameters") or {}
        for tag, title in EMERGENCY_TAGS.items():
            if any("CATASTROPHIC" in v.upper() for v in params.get(tag, [])):
                event = title
        until = p.get("ends") or p.get("expires")
        message = "Until %s" % clock(datetime.fromisoformat(until)) if until else ""
        area = (p.get("areaDesc") or "").split(";")[0].strip()
        if area:
            message += (" · " if message else "") + area
        out.append({
            "id": p.get("id") or f.get("id"),
            "refs": [r.get("identifier") for r in p.get("references") or []],
            "heading": "%s · %s" % (event, name),
            "message": message,
        })
    return out


def earthquakes(places=PLACES):
    """[{id, refs, heading, message}] for strong quakes near any place."""
    out = []
    now = datetime.now(timezone.utc)
    for f in get_json(QUAKE_FEED).get("features", []):
        p, geo = f.get("properties", {}), f.get("geometry", {}).get("coordinates", [])
        mag = p.get("mag") or 0
        if mag < MIN_MAGNITUDE or len(geo) < 2 or p.get("type") != "earthquake":
            continue
        when = datetime.fromtimestamp(p["time"] / 1000, timezone.utc)
        if now - when > QUAKE_MAX_AGE:
            continue
        lon, lat = geo[0], geo[1]
        near = min(((miles(lat, lon, plat, plon), name) for name, plat, plon, _ in places))
        if near[0] > QUAKE_MILES:
            continue
        out.append({
            "id": f.get("id"),
            "refs": [],
            "heading": "M%.1f earthquake · %s" % (mag, near[1]),
            "message": "%s · %s" % (clock(when), p.get("place") or "%d miles away" % near[0]),
        })
    return out


def current(log=print):
    """Every emergency right now. A source that fails is skipped (and logged)."""
    found = []
    for name, lat, lon, us in PLACES:
        if not us:
            continue
        try:
            found += weather_alerts(name, lat, lon)
        except Exception as exc:
            log("weather.gov failed for %s: %s" % (name, exc))
    try:
        found += earthquakes()
    except Exception as exc:
        log("USGS failed: %s" % exc)
    return found


if __name__ == "__main__":
    t = time.time()
    alerts = current()
    for a in alerts:
        print("%s\n    %s" % (a["heading"], a["message"]))
    print("%d emergencies (%.1f s)" % (len(alerts), time.time() - t))
