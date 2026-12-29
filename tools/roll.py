"""Offline orthographic rendering of a tumbling round-cornered die on felt."""

import subprocess
from math import cos, pi, sin
from pathlib import Path
from tempfile import TemporaryDirectory

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = Path("static/roll")
OUT.mkdir(exist_ok=True)
BASE = Image.open("art/felt.png").convert("RGB")
FF = imageio_ffmpeg.get_ffmpeg_exe()
FPS = 30
PIPS = {
    1: [(0, 0)],
    2: [(-1, -1), (1, 1)],
    3: [(-1, -1), (0, 0), (1, 1)],
    4: [(-1, -1), (-1, 1), (1, 1), (1, -1)],
}
PIPS.update({5: PIPS[4] + PIPS[1], 6: PIPS[4] + [(-1, 0), (1, 0)]})
# Mapping from each final face to the two adjacent faces on a right-handed die.
NEIGHBORS = {1: (2, 3), 2: (3, 1), 3: (1, 2), 4: (2, 1), 5: (1, 3), 6: (3, 2)}


def turn(a, b, c):
    return (
        np.array([[cos(c), -sin(c), 0], [sin(c), cos(c), 0], [0, 0, 1]])
        @ np.array([[1, 0, 0], [0, cos(a), -sin(a)], [0, sin(a), cos(a)]])
        @ np.array([[cos(b), 0, sin(b)], [0, 1, 0], [-sin(b), 0, cos(b)]])
    )


def geometry(r):
    # March camera rays to the surface of a box with a 0.21-radius bevel.
    y, x = np.mgrid[-1.8:1.8:486j, -1.8:1.8:486j].astype("f")
    z = np.full_like(x, 1.8)
    for _ in range(19):
        a, b, c = [x * i + y * j + z * k for i, j, k in r.astype("f").T]
        dist = np.sqrt(sum(np.maximum(abs(v) - 0.79, 0) ** 2 for v in [a, b, c])) - 0.21
        z -= np.minimum(dist, 1)
    yy, xx = np.where((z > -1.8) & (dist < 0.006))
    p = np.stack([v[yy, xx] for v in (a, b, c)], 1)
    normal = p - np.clip(p, -0.79, 0.79)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True)
    axis = np.argmax(abs(normal), axis=1)
    n = normal @ r.astype("f").T
    # Broad warm key from upper left and a cool edge reflection.
    light = np.maximum(n @ [-0.46, -0.65, 0.60], 0)
    rim = (1 - n[:, 2].clip(0, 1)) ** 3
    gleam = np.maximum(n @ [-0.20, -0.41, 0.89], 0) ** 24
    ivory = np.clip(
        np.array([178, 158, 124])
        + light[:, None] * [82, 100, 118]
        + gleam[:, None] * 67
        + rim[:, None] * [29, 61, 76]
        + np.minimum(n[:, 1, None], 0) * -17,
        0,
        255,
    ).astype("uint8")

    def paint(end):
        colors = ivory.copy()
        for k, face in enumerate((*NEIGHBORS[end], end)):
            for sign in [-1, 1]:
                mask = np.where((axis == k) & (normal[:, k] * sign > 0.999))[0]
                if mask.size == 0:
                    continue
                value = face if sign == 1 else 7 - face
                u, v = p[mask, (k + 1) % 3], p[mask, (k + 2) % 3]
                radius = 0.265 if value == 1 else 0.164
                q = (
                    np.sqrt(
                        np.minimum.reduce(
                            [
                                (u - i * 0.53) ** 2 + (v - j * 0.53) ** 2
                                for i, j in PIPS[value]
                            ]
                        )
                    )
                    / radius
                )
                inside = q < 1.09
                use = mask[inside]
                q = q[inside]
                tone = (
                    np.array([198, 31, 45])
                    if value in (1, 4)
                    else np.array([12, 40, 49])
                )
                slope = np.maximum(0, np.cos(q * 1.9))
                shade = tone * (0.62 + 0.42 * light[use, None]) + slope[:, None] * 16
                shade[q >= 1] = [166, 143, 109]
                colors[use] = shade.astype("uint8")
        pic = np.zeros((*x.shape, 4), dtype="uint8")
        pic[yy, xx, :3] = colors
        pic[yy, xx, 3] = 255
        return Image.fromarray(pic)

    return paint


def frame(t):
    u = min(t / 1.69, 1)
    spin = (1 - u) ** 1.65
    bounce = 0
    for start, stop, height in [
        (0, 0.29, 34),
        (0.29, 0.46, 14),
        (0.46, 0.73, 23),
        (0.73, 0.94, 18),
        (0.94, 1.08, 10),
        (1.08, 1.30, 7),
        (1.30, 1.47, 4),
        (1.47, 1.67, 2),
    ]:
        if start <= t < stop:
            f = (t - start) / (stop - start)
            bounce = height * 4 * f * (1 - f)
    jitter = sin(max(t - 1.44, 0) * 24) * max(0, 1 - (t - 1.44) / 0.43)
    rot = turn(
        -0.06 + spin * 6.7 + 0.09 * jitter,
        0.045 - spin * 11.3 + 0.22 * jitter,
        -0.085 + spin * 5.1,
    )
    paint = geometry(rot)
    cx = round(320 - 365 * spin + 100 * sin(6 * u) * spin)
    cy = round(143 + sin(9 * u) * 23 * (1 - u))
    side = round(254 + u**2 * 50 + bounce * 0.45)
    bg = BASE.copy()
    w = 93 - bounce * 0.9
    sh = Image.new("L", bg.size)
    ImageDraw.Draw(sh).ellipse(
        (cx - w, cy + 4 - w * 0.73, cx + w + 12, cy + 17 + w * 0.81),
        fill=int(175 - 3 * bounce),
    )
    bg.paste((0, 13, 17), mask=sh.filter(ImageFilter.GaussianBlur(12 + bounce * 0.35)))
    for i in range(14):
        z = t - 1.52 - i % 4 * 0.044
        if not 0 < z < 0.68:
            continue
        angle = (i // 2 - 3) * 0.32 + (i % 2) * pi
        x = cx + cos(angle) * (110 + z * 188)
        y = cy + sin(angle) * (90 + z * 85) + z * z * 44
        rad = 9 * sin(z * pi / 0.68)
        ImageDraw.Draw(bg).polygon(
            [
                (x, y - rad),
                (x + 0.2 * rad, y - 0.15 * rad),
                (x + rad * 0.73, y),
                (x + 0.2 * rad, y + 0.15 * rad),
                (x, y + rad),
                (x - 0.2 * rad, y + 0.15 * rad),
                (x - 0.73 * rad, y),
                (x - 0.2 * rad, y - 0.15 * rad),
            ],
            fill="#ffe6a2",
        )
    for end in range(1, 7):
        img = bg.copy()
        die = paint(end).resize((side, side), Image.Resampling.LANCZOS)
        img.paste(die, (cx - side // 2, cy - side // 2 - round(bounce)), die)
        yield img


if __name__ == "__main__":
    with TemporaryDirectory() as td:
        root = Path(td)
        videos = [(root / f"{n}.raw").open("wb") for n in range(1, 7)]
        for i in range(80):
            if i <= 69:
                poses = list(frame(i / FPS))
            for n, (f, img) in enumerate(zip(videos, poses), 1):
                f.write(img.tobytes())
                if i == 79:
                    img.save(OUT / f"{n}.jpg", quality=94)
            if i % 15 == 0:
                print(i, flush=True)
        for n, f in enumerate(videos, 1):
            f.close()
            args = [FF, "-y", "-loglevel", "error"]
            silent = str(OUT / f"{n}-quiet.mp4")
            subprocess.run(
                args
                + [
                    "-f",
                    "rawvideo",
                    "-pix_fmt",
                    "rgb24",
                    "-s",
                    "640x288",
                    "-r",
                    str(FPS),
                    "-i",
                    f.name,
                    "-pix_fmt",
                    "yuv420p",
                    "-c:v",
                    "libx264",
                    "-profile:v",
                    "baseline",
                    "-level:v",
                    "3.0",
                    "-crf",
                    "18",
                    "-movflags",
                    "+faststart",
                    silent,
                ],
                check=True,
            )
            subprocess.run(
                args
                + [
                    "-i",
                    silent,
                    "-i",
                    "static/sfx/dice.mp3",
                    "-c:v",
                    "copy",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                    "-af",
                    "apad",
                    "-shortest",
                    "-movflags",
                    "+faststart",
                    str(OUT / f"{n}.mp4"),
                ],
                check=True,
            )
