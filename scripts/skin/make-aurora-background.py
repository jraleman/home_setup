#!/usr/bin/env python3
"""Make a navy "aurora" background (1920x1080 JPEG) for Arctic Fuse 2.

Deep navy, with soft ribbons of blue and teal light across the top half,
like a northern-lights sky, and fine grain so the gradients don't band on a
TV. Kept dim so white text on top stays easy to read.

    python3 make-aurora-background.py [OUT.jpg] [--seed N]

Needs Pillow (pip install pillow). Different seeds give different skies.
"""
import argparse
import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

W, H = 1920, 1080


def lerp(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def base(top, bottom):
    """Vertical navy gradient, a little lighter towards the top-left."""
    im = Image.new("RGB", (W, H))
    px = im.load()
    for y in range(H):
        row = lerp(top, bottom, (y / (H - 1)) ** 0.8)
        for x in range(W):
            lift = max(0.0, 1 - math.hypot(x / W, y / H) / 1.1) * 10
            px[x, y] = tuple(min(255, int(c + lift)) for c in row)
    return im


def ribbon(rng, colour, y0, amp, width, glow):
    """One aurora band: a wavy line of light with vertical curtains under it."""
    phase = rng.uniform(0, math.tau)
    f1, f2 = rng.uniform(1.2, 2.2), rng.uniform(3, 5)
    pts = []
    for x in range(-50, W + 51, 6):
        t = x / W
        y = (y0 + amp * math.sin(t * math.tau * f1 + phase)
             + amp * 0.35 * math.sin(t * math.tau * f2 + phase * 1.7))
        pts.append((x, y))

    # Curtains: thin rays rising from the band's bright lower edge and fading
    # upwards, with uneven brightness. Squashing the layer vertically and
    # stretching it back blurs them up and down only: the streaky look.
    rays = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(rays)
    steps = 12
    for x, y in pts:
        k = (0.5 + 0.5 * math.sin(x / 23.0 + phase)) * (0.5 + 0.5 * math.sin(x / 71.0 - phase))
        k = k * rng.uniform(0.6, 1.0)
        length = width * (2.0 + 5.0 * k)
        base_y = y + width * 0.4
        for i in range(steps):           # brightest at the bottom, fading up
            f = (1 - i / steps) ** 1.6
            c = tuple(int(v * (0.15 + 0.85 * k) * f) for v in colour)
            y1 = base_y - length * i / steps
            d.line([(x, y1), (x, y1 - length / steps - 1)], fill=c, width=4)
    rays = rays.resize((W, H // 10), Image.BILINEAR).resize((W, H), Image.BICUBIC)
    rays = rays.filter(ImageFilter.GaussianBlur(6))

    band = Image.new("RGB", (W, H))
    ImageDraw.Draw(band).line(pts, fill=tuple(int(v * 0.8) for v in colour), width=width)
    band = band.filter(ImageFilter.GaussianBlur(glow))
    return ImageChops.screen(rays, band)


def stars(rng, n=140):
    """Sparse, faint stars in the upper sky."""
    layer = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(layer)
    for _ in range(n):
        x, y = rng.uniform(0, W), rng.uniform(0, H * 0.6) ** 1.0
        b = int(rng.uniform(50, 150) * (1 - y / (H * 0.6)) ** 0.5)
        r = rng.choice((0.6, 0.8, 1.0, 1.4))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(b, b, min(255, b + 20)))
    return layer.filter(ImageFilter.GaussianBlur(0.6))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", nargs="?", default="aurora_navy.jpg")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    rng = random.Random(args.seed)

    im = base(top=(14, 26, 56), bottom=(5, 9, 22))     # navy, from the cushions
    bands = [  # colour, centre line, wave height, thickness, softness
        ((34, 84, 160), 230, 70, 46, 38),   # blue
        ((20, 118, 150), 300, 55, 26, 26),  # teal
        ((58, 66, 150), 170, 50, 22, 30),   # blue-violet
        ((40, 130, 185), 350, 40, 10, 12),  # thin bright edge
    ]
    im = ImageChops.screen(im, stars(rng))
    for colour, y0, amp, width, glow in bands:
        im = ImageChops.screen(im, ribbon(rng, colour, y0, amp, width, glow))

    # gentle vignette so the edges and bottom stay dark behind the rows
    vig = Image.new("L", (W, H))
    vd = ImageDraw.Draw(vig)
    for i in range(60):
        t = i / 59
        vd.ellipse([-W * 0.25 + t * W * 0.25, -H * 0.35 + t * H * 0.3,
                    W * 1.25 - t * W * 0.25, H * 1.15 - t * H * 0.3],
                   fill=int(255 * (0.55 + 0.45 * t)))
    vig = vig.filter(ImageFilter.GaussianBlur(120))
    im = ImageChops.multiply(im, Image.merge("RGB", (vig, vig, vig)))

    # keep it dim: the skin draws white text on top
    im = im.point(lambda v: int(v * 0.82))

    # fine grain against banding
    noise = Image.effect_noise((W, H), 6).convert("RGB")
    im = Image.blend(im, ImageChops.add(im, noise, scale=1.0, offset=-128), 0.5)

    im.save(args.out, quality=92, optimize=True, progressive=True)
    print("wrote", args.out)


if __name__ == "__main__":
    main()
