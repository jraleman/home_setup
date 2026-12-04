"""Draw Break Time's textures and icon (run on a computer, from this folder).

    python3 make-art.py

Writes resources/skins/default/media/*.png and icon.png. Needs Pillow and
the DejaVu Sans Bold font. Running it again gives the same files.
"""
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
MEDIA = os.path.join(HERE, "resources", "skins", "default", "media")
NIGHT = (18, 26, 56, 255)       # #121a38, the overlay's background
SUN = (255, 213, 79, 255)       # #ffd54f, the chip and the AD badge's yellow
CREAM = (243, 245, 251, 255)
SS = 4                           # draw big, shrink: smooth edges
FONT = "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"


def rounded(path, w, h, radius):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    ImageDraw.Draw(big).rounded_rectangle((0, 0, w * SS - 1, h * SS - 1), radius * SS, fill=(255, 255, 255, 255))
    big.resize((w, h), Image.LANCZOS).save(path)


def glow(path, size=512):
    """A soft white blob, transparent at the edges: tinted by the window."""
    img = Image.new("L", (size, size), 0)
    ImageDraw.Draw(img).ellipse((size * 0.22, size * 0.22, size * 0.78, size * 0.78), fill=255)
    img = img.filter(ImageFilter.GaussianBlur(size * 0.12))
    out = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    out.putalpha(img)
    out.save(path)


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
    rounded(os.path.join(MEDIA, "bar.png"), 14, 14, 7)        # border="7"
    rounded(os.path.join(MEDIA, "circle.png"), 128, 128, 64)
    glow(os.path.join(MEDIA, "glow.png"))
    icon(os.path.join(HERE, "icon.png"))
    print("art written")
