"""Put the itch.io rows on the Games menu item of Arctic Fuse 2's side menu (run on the Pi).

    python3 games-menu.py [--source]

Games gets, top to bottom:

    Homebrew           plugin://plugin.program.itchio/?row=homebrew
    Play in browser    plugin://plugin.program.itchio/?row=browser
    (its other rows, e.g. your game sources, as they were)
    Browse             All games and itch.io tiles (plugin.program.browsetile)

Games on this TV and games you own come first in the two itch.io rows, so
there are no Ready to play or My library rows (Arctic Fuse 2 shows a
"No Results" card in an empty row; the itch.io tile has both as folders).
Older itch.io rows are replaced. The rows read again when the add-on
downloads or removes a game (Home's ItchIO.Reload property). Running it
again changes nothing more. Apply the menu with:

    kodi-send --action="RunScript(script.skinvariables,action=buildtemplate,force)"

--source also adds /storage/emulators/itch.io/ to Kodi's Games sources
(sources.xml), so downloaded games are in All games too. Kodi reads that file
when it starts: run it with Kodi stopped (systemctl stop kodi), then start it.
"""
import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET

MENU = ("/storage/.kodi/userdata/addon_data/script.skinvariables/nodes/"
        "skin.arctic.fuse.2/skinvariables-shortcut-sidemenu.json")
SOURCES = "/storage/.kodi/userdata/sources.xml"
FOLDER = "/storage/emulators/itch.io/"
RELOAD = "&reload=$INFO[Window(Home).Property(ItchIO.Reload)]"
ROWS = [("Homebrew", "homebrew"), ("Play in browser", "browser")]


def is_games(item):
    paths = [w.get("path", "") for w in item.get("widgets", [])]
    return (item.get("label") in ("$LOCALIZE[15016]", "Games") or "gamepad" in item.get("icon", "")
            or any("screen=games" in p or p.startswith("sources://games") for p in paths))


def menu(path):
    with open(path, encoding="utf-8") as fh:
        items = json.load(fh)
    games = next((m for m in items if is_games(m)), None)
    if games is None:
        sys.exit("no Games item in %s: add it first (part 02, Set up the home menu)" % path)
    ours = [{"label": label, "path": "plugin://plugin.program.itchio/?row=" + row + RELOAD,
             "widget_style": "Landscape", "target": "programs", "guid": "guid-itchio-" + row}
            for label, row in ROWS]
    others = [w for w in games.get("widgets", [])
              if "plugin.program.itchio" not in w.get("path", "") and "browsetile" not in w.get("path", "")]
    browse = {"label": "Browse", "path": "plugin://plugin.program.browsetile/?screen=games,itchio",
              "widget_style": "Banner", "target": "videos", "guid": "guid-browse-games"}
    games["widgets"] = ours + others + [browse]
    games["path"], games["target"] = "Action(Right)", ""     # OK moves into the rows
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        json.dump(items, fh, indent=4, ensure_ascii=False)
    os.replace(path + ".tmp", path)
    for w in games["widgets"]:
        print("%-16s %s" % (w["label"], w["path"]))


def source(path, folder=FOLDER):
    try:
        tree = ET.parse(path)
        root = tree.getroot()
    except (OSError, ET.ParseError):
        root = ET.Element("sources")
        tree = ET.ElementTree(root)
    games = root.find("games")
    if games is None:
        games = ET.SubElement(root, "games")
        ET.SubElement(games, "default", pathversion="1")
    for s in games.findall("source"):
        if (s.findtext("path") or "").rstrip("/") == folder.rstrip("/"):
            print("the Games source is already there")
            return
    s = ET.SubElement(games, "source")
    ET.SubElement(s, "name").text = "itch.io"
    ET.SubElement(s, "path", pathversion="1").text = folder
    ET.SubElement(s, "allowsharing").text = "true"
    os.makedirs(folder, exist_ok=True)
    ET.indent(tree, "    ")
    tree.write(path + ".tmp", encoding="utf-8", xml_declaration=True)
    os.replace(path + ".tmp", path)
    print("added the Games source %s (Kodi reads it when it starts)" % folder)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--menu", default=MENU)
    ap.add_argument("--source", action="store_true", help="also add the itch.io folder as a Games source")
    ap.add_argument("--sources", default=SOURCES)
    ap.add_argument("--folder", default=FOLDER, help="the folder the add-on downloads ROMs to")
    args = ap.parse_args()
    menu(args.menu)
    if args.source:
        source(args.sources, args.folder.rstrip("/") + "/")


if __name__ == "__main__":
    main()
