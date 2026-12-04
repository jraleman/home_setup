"""Put the AD badge on Arctic Fuse 2's now-playing thumbnails.

Two places show what's playing as a picture:
  - the Now playing tile in Options (its round thumbnail), and
  - the small video window in the bottom-right corner while you browse.

The badge shows while Window(Home).Property(LivingRoom.Ad) is set (by
service.py). Skin updates replace the skin's files, so the service runs
ensure() at start-up and every hour: it patches whichever file lost the
badge, keeping the skin's own file next to it as <file>.orig-livingroom-ads.
No Kodi imports, so it can be tried on a copy of the skin:

    python3 skinpatch.py <skin folder>            # patch
    python3 skinpatch.py <skin folder> remove     # put the skin's files back

On the TV (removing also needs the service disabled, or it patches again):

    kodi-send --action="RunScript(special://home/addons/service.livingroom.ads/skinpatch.py,remove)"
"""
import os
import re
import sys

MARK = "<!-- livingroom-ads -->"
BADGE = "special://home/addons/service.livingroom.ads/resources/media/ad-badge.png"
VISIBLE = "!String.IsEmpty(Window(Home).Property(LivingRoom.Ad))"
ORIG = ".orig-livingroom-ads"
SKIN = "special://home/addons/skin.arctic.fuse.2"


def _badge(indent, left_or_right, x, y, w, h):
    pad = " " * indent
    return ("\n" + pad + '<control type="image">' + MARK +
            "\n" + pad + "    <%s>%d</%s>" % (left_or_right, x, left_or_right) +
            "\n" + pad + "    <top>%d</top>" % y +
            "\n" + pad + "    <width>%d</width>" % w +
            "\n" + pad + "    <height>%d</height>" % h +
            "\n" + pad + "    <texture>%s</texture>" % BADGE +
            "\n" + pad + "    <visible>%s</visible>" % VISIBLE +
            "\n" + pad + "</control>")


def _include_block(xml, name):
    """(start, end) of <include name="..."> ... its own </include>."""
    start = xml.find('<include name="%s">' % name)
    if start < 0:
        return None
    depth = 0
    for m in re.finditer(r"<include\b[^>]*?(/?)>|</include>", xml[start:]):
        if m.group(0) == "</include>":
            depth -= 1
            if depth == 0:
                return start, start + m.end()
        elif not m.group(1):
            depth += 1
    return None


def tile(xml):
    """The Now playing tile: wrap it in a group (which takes the layout's
    position, the tile's <nested />) and draw the badge last, over the
    bottom of its round thumbnail (50 px, centred 60 px from the right,
    65 px from the top)."""
    span = _include_block(xml, "ButtonMenu_NowPlayingClock")
    if not span:
        return None
    block = xml[span[0]:span[1]]
    head = '<include name="ButtonMenu_NowPlayingClock">'
    body = block[len(head):-len("</include>")]
    if body.count("<nested />") != 1:
        return None
    body = re.sub(r"\n[ \t]*<nested />", "", body, count=1)
    new = (head + "\n        <control type=\"group\">" + MARK + "\n            <nested />" +
           body.rstrip() + _badge(8, "right", 34, 78, 52, 26) +
           "\n        </control>\n    </include>")
    return xml[:span[0]] + new + xml[span[1]:]


def pip(xml):
    """The video window: the badge in its top-left corner."""
    m = re.search(r'<control type="videowindow">\s*<top>5</top>\s*<bottom>5</bottom>\s*</control>', xml)
    if not m:
        return None
    return xml[:m.end()] + _badge(20, "left", 14, 19, 72, 36) + xml[m.end():]


PATCHES = [("1080i/Includes_ButtonMenu.xml", tile),
           ("1080i/Custom_1124_Dialog_PIP.xml", pip)]


def _write(path, text):
    tmp = path + ".tmp-livingroom-ads"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)


def ensure(skin, log=print):
    """Patch whatever lacks the badge. Returns the files changed."""
    changed = []
    for rel, fn in PATCHES:
        path = os.path.join(skin, rel)
        try:
            with open(path, encoding="utf-8") as fh:
                xml = fh.read()
        except OSError as exc:
            log("can't read %s: %s" % (rel, exc))
            continue
        if MARK in xml:
            continue
        new = fn(xml)
        if not new:
            log("%s has changed: the AD badge doesn't fit it any more, left as it is" % rel)
            continue
        _write(path + ORIG, xml)
        _write(path, new)
        changed.append(rel)
    return changed


def remove(skin, log=print):
    """Put the skin's own files back. Returns the files changed."""
    changed = []
    for rel, _ in PATCHES:
        path = os.path.join(skin, rel)
        try:
            with open(path, encoding="utf-8") as fh:
                patched = MARK in fh.read()
        except OSError:
            continue
        if patched and os.path.exists(path + ORIG):
            os.replace(path + ORIG, path)
            changed.append(rel)
    return changed


if __name__ == "__main__":
    if sys.argv and sys.argv[0].endswith("skinpatch.py") and len(sys.argv) > 1 and os.path.isdir(sys.argv[1]):
        done = (remove if sys.argv[2:] == ["remove"] else ensure)(sys.argv[1])
        print("changed:", ", ".join(done) or "nothing")
    else:
        # RunScript(.../skinpatch.py[,remove]) inside Kodi
        import xbmc
        import xbmcvfs
        skin = xbmcvfs.translatePath(SKIN)
        say = lambda m: xbmc.log("[ads] %s" % m, xbmc.LOGINFO)
        done = (remove if "remove" in sys.argv[1:] else ensure)(skin, say)
        say("skin files changed: %s" % (", ".join(done) or "none"))
        if done and not xbmc.getCondVisibility("Player.HasMedia"):
            xbmc.executebuiltin("ReloadSkin()")
