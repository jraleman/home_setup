"""Draw the chat's textures and icons (run on a computer, from this folder).

    python3 make-art.py

Writes the TV panel's textures (resources/skins/default/media/) and the
icons of both chat add-ons. Needs Pillow; the critter pictures (Twemoji,
CC-BY 4.0) must already be in resources/skins/default/media/art/ (see the
README). Running it again gives the same files.
"""
import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
MEDIA = os.path.join(HERE, "resources", "skins", "default", "media")
WEB = os.path.join(HERE, "..", "webinterface.livingroom.chat")

NIGHT = (18, 26, 56, 255)      # #121a38, the page's background
PEACH = (255, 198, 160, 255)   # the fox's pastel
INK = (20, 28, 58, 255)
SS = 4                          # draw big, shrink: smooth edges


def smooth(img, size):
    return img.resize(size, Image.LANCZOS)


def white(path):
    Image.new("RGBA", (8, 8), (255, 255, 255, 255)).save(path)


def card(path, size=96, radius=30):
    """A white rounded rectangle; the window stretches it (border="32")."""
    big = Image.new("RGBA", (size * SS, size * SS), (0, 0, 0, 0))
    ImageDraw.Draw(big).rounded_rectangle((0, 0, size * SS - 1, size * SS - 1),
                                          radius * SS, fill=(255, 255, 255, 255))
    smooth(big, (size, size)).save(path)


def circle(path, size=128):
    big = Image.new("RGBA", (size * SS, size * SS), (0, 0, 0, 0))
    ImageDraw.Draw(big).ellipse((0, 0, size * SS - 1, size * SS - 1), fill=(255, 255, 255, 255))
    smooth(big, (size, size)).save(path)


def shadow(path, width=48, height=8):
    """Soft shadow on the panel's left edge: clear on the left, darker to the right."""
    img = Image.new("RGBA", (width, height))
    for x in range(width):
        a = int(150 * (x / (width - 1)) ** 2)
        for y in range(height):
            img.putpixel((x, y), (0, 0, 0, a))
    img.save(path)


def stitches(draw, box, radius, colour, dash, gap, width):
    """A dashed line just inside a rounded rectangle, like stitching on felt."""
    x0, y0, x1, y1 = box
    # straight edges
    for (a, b, fixed, horizontal) in ((x0 + radius, x1 - radius, y0, True),
                                      (x0 + radius, x1 - radius, y1, True),
                                      (y0 + radius, y1 - radius, x0, False),
                                      (y0 + radius, y1 - radius, x1, False)):
        p = a
        while p < b:
            q = min(p + dash, b)
            seg = (p, fixed, q, fixed) if horizontal else (fixed, p, fixed, q)
            draw.line(seg, fill=colour, width=width)
            p = q + gap
    # corners: short arcs
    import math
    for cx, cy, start in ((x0 + radius, y0 + radius, 180), (x1 - radius, y0 + radius, 270),
                          (x1 - radius, y1 - radius, 0), (x0 + radius, y1 - radius, 90)):
        arc_len = math.pi * radius / 2
        steps = max(1, int(arc_len // (dash + gap)))
        for i in range(steps):
            s = start + 90 * i / steps
            e = s + 90 * dash / (dash + gap) / steps
            draw.arc((cx - radius, cy - radius, cx + radius, cy + radius), s, e, fill=colour, width=width)


def icon(path, size, cat_png):
    """A peach felt speech bubble with a stitched edge and a cat, on navy."""
    S = size * SS
    img = Image.new("RGBA", (S, S), NIGHT)
    d = ImageDraw.Draw(img)
    m = int(S * 0.14)
    box = (m, m, S - m, int(S * 0.78))
    r = int(S * 0.2)
    # tail, then the bubble over it
    d.polygon([(int(S * 0.28), box[3] - r // 2), (int(S * 0.24), int(S * 0.9)), (int(S * 0.48), box[3] - 2)], fill=PEACH)
    d.rounded_rectangle(box, r, fill=PEACH)
    inset = int(S * 0.035)
    stitches(d, (box[0] + inset, box[1] + inset, box[2] - inset, box[3] - inset), r - inset,
             (20, 28, 58, 90), dash=int(S * 0.035), gap=int(S * 0.025), width=max(2, int(S * 0.012)))
    cat = Image.open(cat_png).convert("RGBA")
    cs = int(S * 0.4)
    cat = cat.resize((cs, cs), Image.LANCZOS)
    img.alpha_composite(cat, ((S - cs) // 2, (box[1] + box[3] - cs) // 2))
    smooth(img, (size, size)).save(path)


if __name__ == "__main__":
    white(os.path.join(MEDIA, "white.png"))
    card(os.path.join(MEDIA, "card.png"))
    circle(os.path.join(MEDIA, "circle.png"))
    shadow(os.path.join(MEDIA, "shadow.png"))
    cat = os.path.join(MEDIA, "art", "1f431.png")
    icon(os.path.join(HERE, "icon.png"), 256, cat)
    icon(os.path.join(WEB, "icon.png"), 512, cat)
    icon(os.path.join(WEB, "icon-192.png"), 192, cat)
    print("done")
