"""Draw a stand-in logo for each station (run on a computer).

    python3 make-logos.py [path/to/Bold.ttf]

Writes logos/<Radio Browser ID>.png: the station's name on the house navy,
with a rust bar. build-radio.py uses one only when the station's logo in
Radio Browser is missing or doesn't load. Needs Pillow and a bold font (Noto Sans or DejaVu Sans Bold
are found by themselves). Run it again after adding stations.
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "logos")
SIZE = 256
SS = 3
NAVY_TOP, NAVY_BOTTOM = (29, 47, 94), (16, 26, 56)
RUST = (224, 100, 46)
WHITE, MIST = (243, 245, 249), (163, 178, 207)
FONTS = ["/usr/share/fonts/noto/NotoSans-Bold.ttf",
         "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
         "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def wrap(draw, text, font, width):
    lines, line = [], ""
    for word in text.split():
        trial = (line + " " + word).strip()
        if draw.textlength(trial, font=font) <= width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + ([line] if line else [])


def draw(name, genre, path, font_path):
    s = SIZE * SS
    img = Image.new("RGB", (s, s))
    d = ImageDraw.Draw(img)
    for y in range(s):
        t = y / (s - 1)
        d.line([(0, y), (s, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(NAVY_TOP, NAVY_BOTTOM)))
    d.rectangle([0, s - 14 * SS, s, s], fill=RUST)
    pad = 22 * SS
    for size in (58, 50, 44, 38, 32, 28):          # the biggest that fits in three lines
        font = ImageFont.truetype(font_path, size * SS)
        lines = wrap(d, name, font, s - 2 * pad)
        if len(lines) <= 3 and all(d.textlength(l, font=font) <= s - 2 * pad for l in lines):
            break
    lh = font.size * 1.12
    y = (s - 14 * SS - lh * len(lines)) / 2 - 10 * SS
    for line in lines:
        d.text((pad, y), line, font=font, fill=WHITE)
        y += lh
    small = ImageFont.truetype(font_path, 20 * SS)
    d.text((pad, s - 14 * SS - 38 * SS), genre.upper(), font=small, fill=MIST)
    img = img.resize((SIZE, SIZE), Image.LANCZOS).quantize(256, method=Image.Quantize.MEDIANCUT)
    img.save(path, optimize=True)


def main():
    font_path = sys.argv[1] if len(sys.argv) > 1 else next((f for f in FONTS if os.path.exists(f)), None)
    if not font_path:
        sys.exit("No bold font found: pass the path of one (a .ttf).")
    with open(os.path.join(HERE, "stations.json"), encoding="utf-8") as fh:
        groups = json.load(fh)["groups"]
    os.makedirs(OUT, exist_ok=True)
    keep = set()
    for g in groups:
        for st in g["stations"]:
            keep.add(st["uuid"] + ".png")
            draw(st["name"], g["name"], os.path.join(OUT, st["uuid"] + ".png"), font_path)
    for f in os.listdir(OUT):
        if f.endswith(".png") and f not in keep:
            os.remove(os.path.join(OUT, f))
    print("wrote %d logos to %s" % (len(keep), OUT))


if __name__ == "__main__":
    main()
