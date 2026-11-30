#!/usr/bin/env python3
"""Turn the house crest (a JPEG on a cream background) into Kodi artwork.

Cuts the crest out of its background (a transparent PNG), adds an outline so
its navy edge doesn't vanish on a navy or dark screen, and writes:

    logo-white.png    the crest with a white outline, for dark themes (this setup)
    logo-black.png    the crest with a black outline, for light themes
    icon-white.png    256x256 square versions of the two, for icons
    icon-black.png
    splash.png        1920x1080 Kodi start-up screen: the crest on navy

    python3 make-logo.py [LOGO.jpg] [OUT_DIR]

Defaults: files/logo.jpg and files/ at the top of the repository. Needs Pillow
(pip install pillow).
"""
import argparse
import os
from collections import deque

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
NAVY_TOP, NAVY_BOTTOM = (16, 30, 62), (7, 14, 32)   # same navy as the Weather tile


def background_mask(im, tol=60):
    """Pixels joined to the image's edge that are close to the corner colour.

    A flood fill from the border, so the cream inside the crest (the diagonal
    band, the gaps between the roots) stays put.
    """
    w, h = im.size
    px = im.load()
    bg = tuple(sum(c) // 4 for c in zip(px[0, 0], px[w - 1, 0], px[0, h - 1], px[w - 1, h - 1]))
    near = lambda p: sum((a - b) ** 2 for a, b in zip(p, bg)) <= tol * tol
    mask = Image.new("L", (w, h), 0)
    m = mask.load()
    todo = deque((x, y) for x in range(w) for y in (0, h - 1))
    todo.extend((x, y) for y in range(h) for x in (0, w - 1))
    while todo:
        x, y = todo.popleft()
        if m[x, y] or not near(px[x, y]):
            continue
        m[x, y] = 255
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < w and 0 <= ny < h and not m[nx, ny]:
                todo.append((nx, ny))
    return mask, bg


def cut_out(im):
    """The crest on transparency, with soft (anti-aliased) edges."""
    im = im.convert("RGB")
    bg_mask, bg = background_mask(im)
    # Alpha: 0 on the background, 255 inside. In a thin band along the edge,
    # unmix the cream: alpha from how far the pixel is from the background,
    # and the colour with the cream taken back out ("colour to alpha").
    inside = ImageChops.invert(bg_mask)
    edge = ImageChops.subtract(inside.filter(ImageFilter.MaxFilter(5)),
                               inside.filter(ImageFilter.MinFilter(5)))
    out = im.convert("RGBA")
    px, e, ins = out.load(), edge.load(), inside.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            if not ins[x, y] and not e[x, y]:
                px[x, y] = (0, 0, 0, 0)
            elif e[x, y]:
                r, g, b, _ = px[x, y]
                a = max(abs(r - bg[0]), abs(g - bg[1]), abs(b - bg[2])) / max(bg)
                a = min(1.0, a * 1.15)
                if a < 0.03:
                    px[x, y] = (0, 0, 0, 0)
                    continue
                un = [min(255, max(0, round((c - (1 - a) * k) / a))) for c, k in zip((r, g, b), bg)]
                px[x, y] = (*un, round(a * 255))
    return out.crop(out.getbbox())


def outlined(crest, colour, width):
    """The crest on a slightly bigger silhouette of itself in `colour`."""
    pad = width + 4
    w, h = crest.size
    canvas = Image.new("RGBA", (w + 2 * pad, h + 2 * pad), (0, 0, 0, 0))
    alpha = Image.new("L", canvas.size, 0)
    alpha.paste(crest.getchannel("A"), (pad, pad))
    # Grow the silhouette in steps of 2 px (a round-ish outline), then soften it.
    ring = alpha
    for _ in range(width // 2):
        ring = ring.filter(ImageFilter.MaxFilter(5))
    ring = ring.filter(ImageFilter.GaussianBlur(1))
    canvas.paste(Image.new("RGBA", canvas.size, (*colour, 255)), (0, 0), ring)
    canvas.alpha_composite(crest, (pad, pad))
    return canvas


def square(im, size, margin=0.04):
    """`im` fitted into a transparent size x size square."""
    out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    inner = round(size * (1 - 2 * margin))
    fit = im.copy()
    fit.thumbnail((inner, inner), Image.LANCZOS)
    out.alpha_composite(fit, ((size - fit.width) // 2, (size - fit.height) // 2))
    return out


def splash(crest, size=(1920, 1080)):
    """Kodi's start-up screen: a navy gradient with the crest in the middle."""
    w, h = size
    im = Image.new("RGB", size)
    d = ImageDraw.Draw(im)
    for y in range(h):
        t = y / (h - 1)
        d.line([(0, y), (w, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(NAVY_TOP, NAVY_BOTTOM)))
    fit = crest.copy()
    fit.thumbnail((h * 0.5, h * 0.5), Image.LANCZOS)
    im.paste(fit, ((w - fit.width) // 2, (h - fit.height) // 2), fit)
    return im


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("logo", nargs="?", default=os.path.join(ROOT, "files", "logo.jpg"))
    ap.add_argument("out_dir", nargs="?", default=os.path.join(ROOT, "files"))
    args = ap.parse_args()

    crest = cut_out(Image.open(args.logo))
    line = max(6, round(crest.width * 0.022))      # about 2% of the crest's width
    os.makedirs(args.out_dir, exist_ok=True)
    for name, colour in (("white", (255, 255, 255)), ("black", (0, 0, 0))):
        logo = outlined(crest, colour, line)
        logo.save(os.path.join(args.out_dir, "logo-%s.png" % name), optimize=True)
        square(logo, 256).save(os.path.join(args.out_dir, "icon-%s.png" % name), optimize=True)
        print("wrote logo-%s.png, icon-%s.png (%dx%d)" % (name, name, *logo.size))
    splash(outlined(crest, (255, 255, 255), line)).save(os.path.join(args.out_dir, "splash.png"), optimize=True)
    print("wrote splash.png (1920x1080) in", args.out_dir)


if __name__ == "__main__":
    main()
