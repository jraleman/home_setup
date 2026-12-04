"""Add (or update) the Music item in Arctic Fuse 2's side menu (run on the Pi).

    python3 music-menu.py [--client 3] [--stations /storage/iptv/radio-stations.json]

One row per genre in the stations list (Kodi's radio channel groups, from
the Radio instance of IPTV Simple Client, PVR client --client), then the
Plena mixes from YouTube (the Plena group of the YouTube instance, client 2)
and a Browse tile for all stations. Like the other items, OK moves into the
rows (Action(Right)). Running it again replaces the Music item, so changing
the genres is: edit the stations, run this, apply the menu:

    kodi-send --action="RunScript(script.skinvariables,action=buildtemplate,force)"
"""
import argparse
import json
import os
import urllib.parse

MENU = ("/storage/.kodi/userdata/addon_data/script.skinvariables/nodes/"
        "skin.arctic.fuse.2/skinvariables-shortcut-sidemenu.json")
GUID = "guid-music"


def group_path(kind, name, client):
    # the way Kodi writes them: pvr://channels/radio/<group>@<client>/
    return "pvr://channels/%s/%s@%d/" % (kind, urllib.parse.quote(name, safe="!()*'~"), client)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--client", type=int, default=3, help="PVR client ID of the Radio instance")
    ap.add_argument("--youtube-client", type=int, default=2, help="PVR client ID of the YouTube instance")
    ap.add_argument("--stations", default="/storage/iptv/radio-stations.json")
    ap.add_argument("--menu", default=MENU)
    args = ap.parse_args()

    with open(args.stations, encoding="utf-8") as fh:
        genres = [g["name"] for g in json.load(fh)["groups"]]
    rows = [{"label": g, "path": group_path("radio", g, args.client), "widget_style": "Square",
             "target": "radiochannels", "guid": "guid-music-%d" % i} for i, g in enumerate(genres)]
    rows.append({"label": "Plena mixes", "path": group_path("tv", "Plena", args.youtube_client),
                 "widget_style": "Landscape", "target": "tvguide", "guid": "guid-music-plena"})
    rows.append({"label": "Browse", "path": "plugin://plugin.program.browsetile/?screen=radio",
                 "widget_style": "Banner", "target": "videos", "guid": "guid-browse-radio"})
    item = {"label": "$LOCALIZE[2]", "icon": "special://skin/extras/icons/music.png",
            "path": "Action(Right)", "target": "", "guid": GUID, "widgets": rows}

    with open(args.menu, encoding="utf-8") as fh:
        menu = json.load(fh)
    at = next((i for i, m in enumerate(menu) if m.get("guid") == GUID), None)
    if at is None:
        menu.append(item)            # last, after Movies
    else:
        menu[at] = item
    with open(args.menu + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(menu, fh, indent=4, ensure_ascii=False)
    os.replace(args.menu + ".tmp", args.menu)
    for r in rows:
        print("%-16s %s" % (r["label"], r["path"]))


if __name__ == "__main__":
    main()
