"""Draw the "Good night" screens' pictures into skins/default/media/.

    python3 art.py      (needs Pillow; only to change the art, not on the Pi)

Three scenes, one picked at random each time (power.py):
  tv     a little TV in a nightcap yawns and falls asleep: layers of one size
         (TV_W x TV_H) stacked at the same spot, the skin fading between them:
         tv, eyes_open, eyes_closed, mouth_smile, mouth_yawn, mouth_sleep, cheeks
  moon   a sleepy crescent moon rises: moon, moon_eye_open, moon_eye_closed,
         moon_glow, cloud, shooting
  lamp   a little lamp pulls its own chain and dozes off (LAMP_W x LAMP_H
         layers): lamp, lamp_chain, lamp_light, lamp_eyes_open, lamp_eyes_closed,
         lamp_cheeks, warm
Shared: z, star, dot, sky, glow, white. Colours are the house's: rust (the couch),
navy (the TV), white (the walls).
"""
import math
import os

from PIL import Image, ImageDraw, ImageFilter

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skins", "default", "media")
S = 4                                   # drawn 4x, then scaled down: smooth edges
TV_W, TV_H = 560, 500

RUST, RUST_DEEP, RUST_HI = (224, 100, 46), (176, 68, 27), (243, 135, 79)
BLUSH = (255, 128, 150)
NIGHT, NIGHT_DEEP, VELVET = (11, 21, 48), (6, 12, 29), (20, 34, 74)
TEXT, MIST, PINK = (243, 245, 249), (163, 178, 207), (240, 120, 120)


def canvas(w=TV_W, h=TV_H):
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def save(im, name, w=TV_W, h=TV_H):
    im.resize((w, h), Image.LANCZOS).save(os.path.join(OUT, name))


def s(*v):
    return [x * S for x in v]


def bezier(p0, p1, p2, p3, n=40):
    out = []
    for i in range(n + 1):
        t = i / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
        out.append((S * (a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0]),
                    S * (a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1])))
    return out


def arc(d, cx, cy, rx, ry, a0, a1, width, fill):
    """A round-capped arc (angles in degrees, 0 = right, 90 = down)."""
    pts = [(S * (cx + rx * math.cos(math.radians(a))), S * (cy + ry * math.sin(math.radians(a))))
           for a in [a0 + (a1 - a0) * i / 30 for i in range(31)]]
    d.line(pts, fill=fill, width=width * S, joint="curve")
    for x, y in (pts[0], pts[-1]):
        r = width * S / 2
        d.ellipse([x - r, y - r, x + r, y + r], fill=fill)


def tv():
    im, d = canvas()
    # shadow on the floor
    d.ellipse(s(110, 462, 450, 490), fill=(0, 0, 0, 90))
    # legs
    d.rounded_rectangle(s(150, 420, 192, 470), radius=14 * S, fill=RUST_DEEP)
    d.rounded_rectangle(s(368, 420, 410, 470), radius=14 * S, fill=RUST_DEEP)
    # body, with a darker underside
    d.rounded_rectangle(s(50, 120, 510, 440), radius=78 * S, fill=RUST_DEEP)
    d.rounded_rectangle(s(50, 120, 510, 428), radius=78 * S, fill=RUST)
    # screen
    d.rounded_rectangle(s(96, 162, 464, 398), radius=52 * S, fill=VELVET)
    d.rounded_rectangle(s(106, 172, 454, 388), radius=46 * S, fill=NIGHT_DEEP)
    # a soft reflection on the glass
    d.rounded_rectangle(s(128, 188, 210, 200), radius=6 * S, fill=(255, 255, 255, 26))
    # nightcap: floppy, drooping to the right, with a pom-pom
    cap = bezier((118, 134), (120, -6), (430, -46), (528, 206)) + \
        bezier((528, 206), (500, 196), (470, 160), (444, 134))
    layer, ld = canvas()
    ld.polygon(cap, fill=MIST)
    for x in (250, 400):                     # two stripes, kept inside the cap
        ld.polygon(s(x, -10, x + 46, -10, x + 136, 240, x + 90, 240), fill=(126, 146, 190))
    mask = Image.new("L", layer.size, 0)
    ImageDraw.Draw(mask).polygon(cap, fill=255)
    im.paste(layer, (0, 0), mask)
    # brim
    d.rounded_rectangle(s(96, 118, 466, 152), radius=17 * S, fill=TEXT)
    d.ellipse(s(504, 184, 556, 236), fill=TEXT)
    save(im, "tv.png")


def eyes_open():
    im, d = canvas()
    for x in (218, 342):
        d.ellipse(s(x - 22, 254, x + 22, 300), fill=TEXT)
        d.ellipse(s(x - 9, 262, x + 5, 276), fill=NIGHT_DEEP)
    save(im, "eyes_open.png")


def eyes_closed():
    im, d = canvas()
    for x in (218, 342):
        arc(d, x, 272, 24, 16, 15, 165, 8, TEXT)     # a smile-shaped lid: asleep
    save(im, "eyes_closed.png")


def mouths():
    im, d = canvas()
    arc(d, 280, 312, 22, 14, 25, 155, 7, TEXT)
    save(im, "mouth_smile.png")
    im, d = canvas()
    d.ellipse(s(262, 304, 298, 352), fill=RUST_HI)
    d.ellipse(s(270, 326, 290, 348), fill=(200, 80, 60))
    save(im, "mouth_yawn.png")
    im, d = canvas()
    arc(d, 280, 316, 13, 9, 30, 150, 6, TEXT)        # a small, content smile
    save(im, "mouth_sleep.png")


def cheeks():
    im, d = canvas()
    for x in (174, 386):
        d.ellipse(s(x - 26, 304, x + 26, 324), fill=BLUSH + (200,))
    save(im, "cheeks.png")


def zed():
    w = h = 120
    im, d = canvas(w, h)
    pts = s(22, 24, 98, 24, 22, 96, 98, 96)
    d.line(list(zip(pts[0::2], pts[1::2])), fill=TEXT, width=16 * S, joint="curve")
    for x, y in zip(pts[0::2], pts[1::2]):
        d.ellipse([x - 8 * S, y - 8 * S, x + 8 * S, y + 8 * S], fill=TEXT)
    save(im, "z.png", w, h)


def star():
    w = h = 64
    im, d = canvas(w, h)
    c, r, k = 32, 30, 6
    d.polygon([(S * x, S * y) for x, y in
               [(c, c - r), (c + k, c - k), (c + r, c), (c + k, c + k),
                (c, c + r), (c - k, c + k), (c - r, c), (c - k, c - k)]], fill=TEXT)
    save(im, "star.png", w, h)


def dot():
    w = h = 32
    im, d = canvas(w, h)
    d.ellipse(s(2, 2, 30, 30), fill=TEXT)
    save(im, "dot.png", w, h)


def glow():
    w = h = 256
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([48, 48, 208, 208], fill=RUST + (110,))
    im.filter(ImageFilter.GaussianBlur(36)).save(os.path.join(OUT, "glow.png"))


def white():
    Image.new("RGBA", (8, 8), (255, 255, 255, 255)).save(os.path.join(OUT, "white.png"))


def background():
    w, h = 4, 270
    im = Image.new("RGB", (w, h))
    for y in range(h):
        t = y / (h - 1)
        c = tuple(round(NIGHT_DEEP[i] + (NIGHT[i] - NIGHT_DEEP[i]) * min(1, t * 1.4)) for i in range(3))
        for x in range(w):
            im.putpixel((x, y), c)
    im.save(os.path.join(OUT, "sky.png"))


# ---- moon --------------------------------------------------------------------------
MOON_W = MOON_H = 440
CREAM, CREAM_DEEP = (250, 232, 196), (238, 214, 170)


def moon():
    im, d = canvas(MOON_W, MOON_H)
    d.ellipse(s(50, 50, 390, 390), fill=CREAM)
    # a few soft craters
    for x, y, r in ((118, 140, 20), (82, 190, 10), (214, 362, 13)):
        d.ellipse(s(x - r, y - r, x + r, y + r), fill=CREAM_DEEP)     # solid: drawing replaces pixels
    cut = Image.new("L", im.size, 255)
    ImageDraw.Draw(cut).ellipse(s(150, -10, 470, 310), fill=0)
    alpha = Image.composite(im.getchannel("A"), Image.new("L", im.size, 0), cut)
    im.putalpha(alpha)
    d = ImageDraw.Draw(im)
    d.ellipse(s(96, 296, 136, 316), fill=(250, 170, 168))       # blush (solid, as above)
    save(im, "moon.png", MOON_W, MOON_H)
    im, d = canvas(MOON_W, MOON_H)
    d.ellipse(s(110, 236, 140, 270), fill=NIGHT)
    d.ellipse(s(118, 242, 128, 252), fill=TEXT)
    save(im, "moon_eye_open.png", MOON_W, MOON_H)
    im, d = canvas(MOON_W, MOON_H)
    arc(d, 125, 254, 18, 12, 15, 165, 7, NIGHT)
    arc(d, 160, 318, 14, 9, 30, 150, 6, NIGHT)                  # and a small smile
    save(im, "moon_eye_closed.png", MOON_W, MOON_H)


def moon_glow():
    w = h = 256
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse([56, 56, 200, 200], fill=CREAM + (120,))
    im.filter(ImageFilter.GaussianBlur(34)).save(os.path.join(OUT, "moon_glow.png"))


def cloud():
    w, h = 340, 150
    im, d = canvas(w, h)
    for x, y, r in ((90, 95, 50), (160, 70, 64), (240, 90, 52), (290, 108, 36), (50, 112, 34)):
        d.ellipse(s(x - r, y - r, x + r, y + r), fill=(205, 215, 238))
    d.rounded_rectangle(s(30, 96, 320, 142), radius=23 * S, fill=(205, 215, 238))
    save(im, "cloud.png", w, h)


def shooting():
    w, h = 320, 170
    im = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = 300, 12, 24, 150                         # tail (faint) to head
    for i in range(60):
        t = i / 59
        x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        r = 1.5 + 4.5 * t
        d.ellipse(s(x - r, y - r, x + r, y + r), fill=TEXT + (int(255 * t ** 1.6),))
    d.ellipse(s(x1 - 9, y1 - 9, x1 + 9, y1 + 9), fill=TEXT)
    save(im, "shooting.png", w, h)


# ---- lamp --------------------------------------------------------------------------
LAMP_W, LAMP_H = 440, 620
WARM = (255, 214, 140)


def lamp():
    im, d = canvas(LAMP_W, LAMP_H)
    d.ellipse(s(110, 586, 330, 612), fill=(0, 0, 0, 90))       # shadow
    d.rounded_rectangle(s(211, 280, 229, 570), radius=8 * S, fill=(150, 165, 200))
    d.rounded_rectangle(s(130, 552, 310, 598), radius=22 * S, fill=VELVET)
    d.rounded_rectangle(s(130, 552, 310, 590), radius=22 * S, fill=(37, 56, 110))
    d.ellipse(s(207, 64, 233, 90), fill=RUST_DEEP)             # finial
    shade = [(150, 86), (290, 86), (352, 292), (88, 292)]
    d.polygon(s(*sum(shade, ())), fill=RUST)
    for (xa, ya), (xb, yb) in zip(shade, shade[1:] + shade[:1]):
        d.line(s(xa, ya, xb, yb), fill=RUST, width=24 * S)       # rounder corners
    for x, y in shade:
        d.ellipse(s(x - 12, y - 12, x + 12, y + 12), fill=RUST)
    d.rounded_rectangle(s(78, 284, 362, 306), radius=11 * S, fill=RUST_DEEP)
    d.rounded_rectangle(s(150, 82, 290, 96), radius=7 * S, fill=RUST_HI)
    save(im, "lamp.png", LAMP_W, LAMP_H)
    im, d = canvas(LAMP_W, LAMP_H)                             # the pull chain
    d.line(s(320, 300, 320, 384), fill=(200, 208, 225), width=3 * S)
    d.ellipse(s(311, 380, 329, 398), fill=(214, 186, 120))
    save(im, "lamp_chain.png", LAMP_W, LAMP_H)
    # its light: a cone fading toward the floor, soft at the edges
    w, h = LAMP_W, LAMP_H
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).polygon([(100, 300), (340, 300), (410, 590), (30, 590)], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(12))
    fade = Image.new("L", (w, h), 0)
    for y in range(h):
        a = 0 if y < 296 else int(120 * (1 - (y - 296) / (h - 296)) ** 1.2)
        ImageDraw.Draw(fade).line([(0, y), (w, y)], fill=a)
    from PIL import ImageChops
    light = Image.new("RGBA", (w, h), (255, 200, 110, 0))
    light.putalpha(ImageChops.multiply(mask, fade))
    light.save(os.path.join(OUT, "lamp_light.png"))
    im, d = canvas(LAMP_W, LAMP_H)
    for x in (184, 256):
        d.ellipse(s(x - 13, 186, x + 13, 216), fill=NIGHT_DEEP)
        d.ellipse(s(x - 6, 191, x + 2, 199), fill=TEXT)
    arc(d, 220, 230, 14, 9, 25, 155, 6, NIGHT_DEEP)
    save(im, "lamp_eyes_open.png", LAMP_W, LAMP_H)
    im, d = canvas(LAMP_W, LAMP_H)
    for x in (184, 256):
        arc(d, x, 200, 16, 11, 15, 165, 6, NIGHT_DEEP)
    arc(d, 220, 236, 9, 6, 30, 150, 5, NIGHT_DEEP)
    save(im, "lamp_eyes_closed.png", LAMP_W, LAMP_H)
    im, d = canvas(LAMP_W, LAMP_H)
    for x in (150, 290):
        d.ellipse(s(x - 18, 222, x + 18, 236), fill=BLUSH + (210,))
    save(im, "lamp_cheeks.png", LAMP_W, LAMP_H)


def warm():
    w = h = 256
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse([40, 40, 216, 216], fill=WARM + (130,))
    im.filter(ImageFilter.GaussianBlur(38)).save(os.path.join(OUT, "warm.png"))


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    for f in (tv, eyes_open, eyes_closed, mouths, cheeks, zed, star, dot, glow, background,
              moon, moon_glow, cloud, shooting, lamp, warm, white):
        f()
    print("drawn into", OUT)
