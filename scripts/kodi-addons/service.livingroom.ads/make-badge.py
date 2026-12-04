"""Draw the AD badge the skin shows on the now-playing thumbnails (run on a computer).

    python3 make-badge.py [path/to/Bold.ttf]

Writes resources/media/ad-badge.png. Needs Pillow and a bold sans-serif font
(Noto Sans Bold or DejaVu Sans Bold are found by themselves). The web remote
draws the same badge in CSS (.now-ad in webinterface.livingroom/app.css).
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "resources", "media", "ad-badge.png")
SIZE = (144, 72)                 # 2:1; the skin shows it at 72x36 or 52x26
SS = 4                           # draw big, shrink: smooth edges
YELLOW = (245, 200, 76, 255)     # #f5c84c, not the red of "Live"
INK = (20, 28, 58, 255)          # #141c3a, the house navy
FONTS = ["/usr/share/fonts/noto/NotoSans-Bold.ttf",
         "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
         "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def main():
    font_path = sys.argv[1] if len(sys.argv) > 1 else next((f for f in FONTS if os.path.exists(f)), None)
    if not font_path:
        sys.exit("No bold font found: pass the path of one (a .ttf).")
    w, h = SIZE[0] * SS, SIZE[1] * SS
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pad = 3 * SS                                         # room for the soft shadow
    d.rounded_rectangle((pad, pad + SS, w - pad, h - pad + SS), radius=16 * SS, fill=(0, 0, 0, 90))
    d.rounded_rectangle((pad, pad, w - pad, h - pad - SS), radius=16 * SS, fill=YELLOW)
    font = ImageFont.truetype(font_path, 40 * SS)
    box = d.textbbox((0, 0), "AD", font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    x = (w - tw) / 2 - box[0]
    y = (h - pad - SS + pad - th) / 2 - box[1]
    d.text((x, y), "AD", font=font, fill=INK)
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    img.resize(SIZE, Image.LANCZOS).save(OUT, optimize=True)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
