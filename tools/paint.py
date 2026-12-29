"""Build the original tabletop artwork. Run this and roll.py from the repo root.
Only the build scripts need numpy. Runtime uses the exported sprites.
"""

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

OUT = Path("art")
OUT.mkdir(exist_ok=True)
S = 3
GOLD = "#eac077"
NAVY = "#102e38"
RUBY = "#c02238"
JADE = "#00634f"


def rect(coords):
    return tuple(round(x * S) for x in coords)


def disk(d, x, y, r, fill, outline=None, w=1):
    d.ellipse(rect([x - r, y - r, x + r, y + r]), fill, outline, round(w * S))


def line(d, points, c, w=1):
    d.line(rect(points), c, round(w * S), joint="curve")


def diamond(d, x, y, w, h, c):
    d.polygon(rect([x, y - h, x + w, y, x, y + h, x - w, y]), c)


def ellipse_glint(d, x, y, size, c):
    d.polygon(
        rect(
            [
                x,
                y - size,
                x + 0.16 * size,
                y - 0.2 * size,
                x + 0.65 * size,
                y,
                x + 0.16 * size,
                y + 0.2 * size,
                x,
                y + size,
                x - 0.16 * size,
                y + 0.2 * size,
                x - 0.65 * size,
                y,
                x - 0.16 * size,
                y - 0.2 * size,
            ]
        ),
        c,
    )


def felt():
    y, x = np.ogrid[: 288 * S, : 640 * S]
    v = np.exp(-(((x / S - 300) / 260) ** 2 + ((y / S - 118) / 198) ** 2))
    noise = np.random.default_rng(5).normal(0, 4.0, v.shape)
    a = np.stack([b + v * e + noise for b, e in [(4, 12), (44, 68), (43, 42)]], axis=-1)
    img = Image.fromarray(np.clip(a, 0, 255).astype("uint8"))
    d = ImageDraw.Draw(img, "RGBA")
    for r in range(74, 610, 16):
        d.arc(
            rect([320 - r, 340 - r, 320 + r, 340 + r]),
            175,
            365,
            fill=(188, 255, 202, 12),
            width=S,
        )
    for x, dx in [(0, 1), (640, -1)]:
        for y, dy in [(0, 1), (288, -1)]:
            for r in [45, 51, 60]:
                d.ellipse(
                    rect([x - r, y - r, x + r, y + r]),
                    outline=(226, 188, 107, 170),
                    width=2,
                )
            line(
                d,
                [
                    x + dx * 18,
                    y + dy * 102,
                    x + dx * 18,
                    y + dy * 37,
                    x + dx * 37,
                    y + dy * 18,
                    x + dx * 149,
                    y + dy * 18,
                ],
                GOLD,
                0.7,
            )
            diamond(d, x + dx * 29, y + dy * 29, 3, 4, GOLD)
            for i in range(5):
                disk(d, x + dx * (159 + i * 9), y + dy * 18, 1.25, GOLD)
    for y in [18, 270]:
        for sign in [1, -1]:
            line(d, [320 + sign * 38, y, 320 + sign * 110, y], GOLD, 0.7)
            diamond(d, 320 + sign * 24, y, 5, 2, GOLD)
            disk(d, 320 + sign * 13, y, 1.8, GOLD)
        ellipse_glint(d, 320, y, 8, GOLD)
    img.resize((640, 288), Image.Resampling.LANCZOS).save(OUT / "felt.png")


# Standard pip arrangements. Faces use a custom geometric crown for the court cards.
def suit(d, x, y, s, r, color):
    if s == "d":
        diamond(d, x, y, 0.82 * r, 1.12 * r, color)
    if s in ("h", "s"):
        dy = 1 if s == "h" else -1
        for dx in [-1, 1]:
            disk(d, x + dx * 0.425 * r, y - dy * 0.33 * r, 0.53 * r, color)
        d.polygon(
            rect(
                [
                    x - 0.89 * r,
                    y - dy * 0.07 * r,
                    x,
                    y + dy * r,
                    x + 0.89 * r,
                    y - dy * 0.07 * r,
                    x,
                    y - dy * 0.45 * r,
                ]
            ),
            color,
        )
    if s == "c":
        for dx, dy in [(0, -0.55), (0.50, 0.18), (-0.50, 0.18)]:
            disk(d, x + dx * r, y + dy * r, 0.47 * r, color)
    if s in ("c", "s"):
        d.polygon(
            rect(
                [
                    x,
                    y - 0.35 * r,
                    x - 0.12 * r,
                    y + 0.57 * r,
                    x - 0.4 * r,
                    y + r,
                    x + 0.4 * r,
                    y + r,
                    x + 0.12 * r,
                    y + 0.57 * r,
                ]
            ),
            color,
        )


def sprite(tile):
    w, h = (124, 168) if tile else (104, 154)
    img = Image.new("RGBA", (w * S, h * S))
    d = ImageDraw.Draw(img)

    def inset(n, shade, width=None):
        coords = rect([n, n, w - n - 0.4, h - n - 0.4])
        if width:
            d.rounded_rectangle(
                coords, (13 - n * 0.4) * S, outline=shade, width=round(width * S)
            )
        else:
            d.rounded_rectangle(coords, (13 - n * 0.4) * S, fill=shade)

    inset(0, "#b09d7c")
    inset(1, "#e0d3b2")
    inset(2, "#fffeef")
    inset(4, "#faf5e4" if tile else "#fffdf6")
    return img, d, inset


def back(tile):
    img, d, inset = sprite(tile)
    w, h = img.width / S, img.height / S
    x, y = w / 2, h / 2
    inset(3, "#07665c" if tile else "#822438")
    inset(5.5, GOLD, 1.1)
    inset(9, GOLD, 0.6)
    for i in range(12, int(w) - 11, 10):
        for j in range(13, int(h) - 12, 10):
            diamond(d, i, j, 2, 3, "#2b8872" if tile else "#b54849")
    for i in (15, w - 15):
        for j in (15, h - 15):
            diamond(d, i, j, 4, 4, GOLD)
    for size, c in [
        (38, GOLD),
        (36, NAVY),
        (32, GOLD),
        (30, JADE if tile else "#7e2036"),
    ]:
        diamond(d, x, y, size, size * 1.45, c)
    for a in range(12):
        theta = a * math.pi / 6
        line(
            d,
            [
                x + 10 * math.cos(theta),
                y + 10 * math.sin(theta),
                x + 22 * math.cos(theta),
                y + 22 * math.sin(theta),
            ],
            GOLD,
            1,
        )
    ellipse_glint(d, x, y, 13, "#fff7d7")
    img.save(OUT / ("jade.png" if tile else "back.png"))


def card(n, s):
    img, d, _ = sprite(False)
    c = RUBY if s in "hd" else NAVY
    face = "A23456789TJQK"[n - 1]
    rank = "10" if n == 10 else face
    font = ImageFont.truetype("arialbd.ttf", (19 if n == 10 else 23) * S)
    d.text(rect([16, 18]), rank, c, font, anchor="mm")
    suit(d, 16, 36, s, 6.8, c)
    small = img.crop(rect([4, 6, 29, 46])).transpose(Image.Transpose.ROTATE_180)
    img.paste(small, rect([75, 108]))
    if n == 1:
        suit(d, 52, 77, s, 28, c)
        ellipse_glint(d, 52, 77, 10, GOLD)
    elif n > 10:
        diamond(d, 52, 77, 37, 55, GOLD)
        diamond(d, 52, 77, 35, 52, c)
        d.polygon(rect([33, 57, 44, 64, 52, 49, 60, 64, 71, 57, 66, 74, 38, 74]), GOLD)
        for x, y in [(33, 56), (52, 48), (71, 56)]:
            disk(d, x, y, 2.3, "#ffe4a3")
        line(d, [39, 77, 65, 77], GOLD, 2)
        suit(d, 52, 95, s, 12, "#fff8db")
    else:
        pts = []
        if n < 4:
            pts = [(52, 31), (52, 123)]
        else:
            pts = [
                (x, y)
                for x in (36, 68)
                for y in (
                    [31, 123]
                    if n < 6
                    else [31, 77, 123]
                    if n < 9
                    else [30, 61, 93, 124]
                )
            ]
        if n in [3, 5, 9]:
            pts.append((52, 77))
        if n in [7, 8, 10]:
            pts.append((52, 47 if n == 10 else 54))
        if n in [8, 10]:
            pts.append((52, 107 if n == 10 else 100))
        assert len(pts) == n
        for x, y in pts:
            suit(d, x, y, s, 9.4 if n > 3 else 15, c)
    img.save(OUT / (s + face + ".png"))


def mahjong(n):
    img, d, _ = sprite(True)
    blue = "#143f81"
    colors = [JADE, blue, RUBY]
    if n == 0:
        for m, w in [(18, 4), (25, 1.6)]:
            d.rounded_rectangle(
                rect([m, m, 124 - m, 168 - m]),
                radius=4 * S,
                outline=blue,
                width=round(w * S),
            )
        for i in range(6):
            for x in [18, 106]:
                line(d, [x - 2, 31 + i * 21, x + 2, 36 + i * 21], "#b7dafa", 1)
    elif n == 1:
        disk(d, 62, 84, 46, blue)
        disk(d, 62, 84, 43, "#fff5c8")
        disk(d, 62, 84, 41, JADE)
        for a in range(16):
            t = math.pi * a / 8
            disk(d, 62 + 33 * math.cos(t), 84 + 33 * math.sin(t), 4.7, "#ffe4a3")
        disk(d, 62, 84, 25, blue, "#ffe4a3", 2)
        disk(d, 62, 84, 19, RUBY, "#ffe4a3", 2)
        ellipse_glint(d, 62, 84, 15, "#ffeece")
    else:
        pts = {
            2: [(0, -0.73, 0), (0, 0.73, 1)],
            3: [(-0.7, -1, 1), (0, 0, 2), (0.7, 1, 0)],
            4: [
                (x, y, 1 if x * y > 0 else 0)
                for x in (-0.76, 0.76)
                for y in (-0.62, 0.62)
            ],
            5: [(x, y, 1) for x in (-0.76, 0.76) for y in (-1, 1)] + [(0, 0, 2)],
            6: [(x, y, 0 if y == -1 else 2) for x in (-0.73, 0.73) for y in (-1, 0, 1)],
            7: [(-1, -1.18, 0), (0, -0.79, 0), (1, -0.40, 0)]
            + [(x, y, 2) for x in (-0.67, 0.67) for y in (0.26, 1.12)],
            8: [(x, y, 1) for x in (-0.58, 0.58) for y in (-1.23, -0.42, 0.42, 1.23)],
            9: [(x, y, i) for x in (-1, 0, 1) for i, y in enumerate((-1, 0, 1))],
        }[n]
        r = {2: 24, 3: 20, 4: 21, 5: 19, 6: 19, 7: 15, 8: 16, 9: 15}[n]
        for a, b, k in pts:
            x = 62 + a * 34
            y = 84 + b * 43
            for q, c in [
                (1, "#b6aa8f"),
                (0.94, colors[k]),
                (0.75, "#fcf0c9"),
                (0.65, colors[k]),
                (0.35, "#fcf0c9"),
                (0.22, colors[k]),
            ]:
                disk(d, x, y, q * r, c)
    img.save(OUT / f"m{n}.png")


if __name__ == "__main__":
    felt()
    back(False)
    back(True)
    for n in range(1, 14):
        for s in "shdc":
            card(n, s)
    for n in range(10):
        mahjong(n)
