"""Draw Break Time's textures and icon (run on a computer, from this folder).

    python3 make-art.py

Writes resources/skins/default/media/*.png and icon.png. Needs Pillow and
the DejaVu Sans Bold font. Running it again gives the same files.
"""
import os
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
MEDIA = os.path.join(HERE, "resources", "skins", "default", "media")
NIGHT = (18, 26, 56, 255)       # #121a38, the icon's background
SUN = (255, 213, 79, 255)       # #ffd54f, the chip and the AD badge's yellow
CREAM = (243, 245, 251, 255)
SS = 4                           # draw big, shrink: smooth edges
FONT = "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"


def rounded(path, w, h, radius):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), radius * SS, fill=(255, 255, 255, 255))
    big.resize((w, h), Image.LANCZOS).save(path)


# The moving background: two aurora fields, each shown at twice the screen's
# size and drifting slowly the other way (the window's Conditional
# animations), so the colours shift as they cross. Dark sky between the
# colours keeps white text easy to read anywhere on them.
AURORA_A = [(98, 44, 190), (176, 40, 120), (18, 128, 160), (36, 80, 200), (18, 150, 110)]
AURORA_B = [(120, 60, 210), (24, 150, 170), (190, 56, 110), (50, 70, 190)]
AURORA_BASE = (10, 12, 38)


def aurora(path, colours, seed, w=768, h=432, blobs=7):
    """Soft colour blobs on a night sky, blurred into one smooth field."""
    rnd = random.Random(seed)
    img = Image.new("RGB", (w, h), AURORA_BASE)
    for i in range(blobs):
        layer = Image.new("RGB", (w, h), colours[i % len(colours)])
        mask = Image.new("L", (w, h), 0)
        cx, cy = rnd.uniform(0, w), rnd.uniform(0, h)
        rx, ry = rnd.uniform(0.14, 0.26) * w, rnd.uniform(0.14, 0.26) * h * 1.2
        ImageDraw.Draw(mask).ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=int(rnd.uniform(170, 240)))
        img = Image.composite(layer, img, mask.filter(ImageFilter.GaussianBlur(min(w, h) * 0.10)))
    img = img.filter(ImageFilter.GaussianBlur(min(w, h) * 0.02))
    # a little grain against banding on the TV
    img = ImageChops.add(img, Image.effect_noise((w, h), 3).convert("RGB"), scale=1, offset=-128)
    img.save(path, optimize=True)


def vignette(path, w=480, h=270):
    """Clear in the middle, darker towards the edges and corners."""
    g = Image.radial_gradient("L").resize((w, h), Image.BILINEAR)    # 0 middle, 255 mid-edge
    alpha = g.point(lambda v: int(min(1.0, max(0.0, (v / 255 - 0.5) / 0.7)) ** 1.6 * 170))
    out = Image.new("RGBA", (w, h), (4, 6, 20, 0))
    out.putalpha(alpha)
    out.save(path, optimize=True)


def icon(path, size=512):
    s = size * SS
    big = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle((0, 0, s - 1, s - 1), s * 0.18, fill=NIGHT)
    # a TV with a question on it
    m = s * 0.16
    d.rounded_rectangle((m, s * 0.24, s - m, s * 0.78), s * 0.07, outline=CREAM, width=int(s * 0.035))
    d.line((s * 0.38, s * 0.10, s * 0.5, s * 0.22), fill=CREAM, width=int(s * 0.03))
    d.line((s * 0.62, s * 0.10, s * 0.5, s * 0.22), fill=CREAM, width=int(s * 0.03))
    font = ImageFont.truetype(FONT, int(s * 0.40))
    d.text((s * 0.5, s * 0.515), "?", font=font, fill=SUN, anchor="mm")
    d.rounded_rectangle((s * 0.34, s * 0.84, s * 0.66, s * 0.875), s * 0.02, fill=CREAM)
    big.resize((size, size), Image.LANCZOS).save(path)


if __name__ == "__main__":
    os.makedirs(MEDIA, exist_ok=True)
    Image.new("RGBA", (8, 8), (255, 255, 255, 255)).save(os.path.join(MEDIA, "white.png"))
    rounded(os.path.join(MEDIA, "card.png"), 96, 96, 30)      # border="40"
    rounded(os.path.join(MEDIA, "pill.png"), 72, 72, 36)      # border="36"
    rounded(os.path.join(MEDIA, "pill-s.png"), 52, 52, 26)    # border="26"
    rounded(os.path.join(MEDIA, "bar.png"), 14, 14, 7)        # border="7"
    rounded(os.path.join(MEDIA, "circle.png"), 128, 128, 64)
    aurora(os.path.join(MEDIA, "aurora-a.png"), AURORA_A, seed=7)
    aurora(os.path.join(MEDIA, "aurora-b.png"), AURORA_B, seed=23)
    vignette(os.path.join(MEDIA, "vignette.png"))
    icon(os.path.join(HERE, "icon.png"))
    print("art written")
