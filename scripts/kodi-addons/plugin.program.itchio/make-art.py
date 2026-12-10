"""Draw the add-on's icon (icon.png, 512x512): a gamepad on a shelf, in the
house navy and rust. Not itch.io's logo. Needs Pillow:  python3 make-art.py"""
from PIL import Image, ImageDraw

S = 512
NAVY_TOP, NAVY_BOTTOM = (16, 30, 62), (7, 14, 32)
RUST, MIST, WHITE = (230, 92, 46), (200, 210, 230), (243, 245, 251)


def main():
    big = S * 4                               # drawn large, then scaled down: smooth edges
    img = Image.new("RGB", (big, big))
    d = ImageDraw.Draw(img)
    for y in range(big):
        t = y / (big - 1)
        d.line([(0, y), (big, y)], fill=tuple(round(a + (b - a) * t) for a, b in zip(NAVY_TOP, NAVY_BOTTOM)))
    u = big / 512
    # the shelf
    d.rounded_rectangle([64 * u, 360 * u, 448 * u, 384 * u], 10 * u, fill=RUST)
    d.rectangle([92 * u, 384 * u, 112 * u, 430 * u], fill=RUST)
    d.rectangle([400 * u, 384 * u, 420 * u, 430 * u], fill=RUST)
    # the gamepad on it
    d.rounded_rectangle([96 * u, 196 * u, 416 * u, 344 * u], 74 * u, fill=WHITE)
    # D-pad
    cx, cy = 176 * u, 270 * u
    d.rounded_rectangle([cx - 14 * u, cy - 44 * u, cx + 14 * u, cy + 44 * u], 6 * u, fill=NAVY_TOP)
    d.rounded_rectangle([cx - 44 * u, cy - 14 * u, cx + 44 * u, cy + 14 * u], 6 * u, fill=NAVY_TOP)
    # two buttons
    for bx, by in ((316, 292), (362, 250)):
        d.ellipse([(bx - 22) * u, (by - 22) * u, (bx + 22) * u, (by + 22) * u], fill=RUST)
    # a little star above: new games
    star = [(256, 92), (270, 132), (312, 132), (278, 156), (290, 196), (256, 172),
            (222, 196), (234, 156), (200, 132), (242, 132)]
    d.polygon([(x * u, (y - 30) * u) for x, y in star], fill=MIST)
    img.resize((S, S), Image.LANCZOS).save("icon.png")


if __name__ == "__main__":
    main()
