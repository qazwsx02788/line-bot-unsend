"""Encode only the revealed cards. Rendering never touches the game or the ledger."""

import hashlib
import hmac
import io
import math
import os
import re
import subprocess
import tempfile
import threading
from functools import lru_cache
from pathlib import Path

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parent
ART = ROOT / "art"
FPS = 24
SUITS = {"♠": "s", "♥": "h", "♦": "d", "♣": "c"}
RANKS = "A23456789TJQK"
PATTERN = re.compile(r"(?:[shdc][A23456789TJQK]){5}|(?:m[0-9]){2}|(?:m[0-9]){4}")
SAMPLES = {"sAhTdJcQsK", "m1m9", "m0m2m5m8"}
LOCK = threading.Lock()


def encode_faces(cards, mode):
    if mode == "推":
        return "".join("m" + str(0 if n == 0.5 else n) for n in cards)
    return "".join(SUITS[s] + RANKS[n - 1] for n, s in cards)


def signature(code, sound):
    # Only let generated hand links trigger the encoder. No player or room data.
    secret = os.environ["CHANNEL_SECRET"].encode()
    payload = f"animation/v1/{code}/{int(sound)}".encode()
    return hmac.new(secret, payload, hashlib.sha256).hexdigest()[:32]


def links(cards, mode, sound):
    code = encode_faces(cards, mode)
    token = signature(code, sound)
    stem = f"/play/{token}/{code}" + ("" if sound else "-quiet")
    return stem + ".mp4", stem + ".jpg"


def allowed(token, code, sound):
    if not PATTERN.fullmatch(code):
        return False
    if token == "demo" and code in SAMPLES:
        return True
    return bool(os.getenv("CHANNEL_SECRET")) and hmac.compare_digest(
        token.encode(), signature(code, sound).encode()
    )


@lru_cache(maxsize=66)
def sprite(key):
    with Image.open(ART / (key + ".png")) as pic:
        if key == "felt":
            return pic.convert("RGB")
        return pic.resize((pic.width // 3, pic.height // 3), Image.Resampling.LANCZOS)


@lru_cache(maxsize=64)
def shadow(w, h):
    img = Image.new("L", (w + 36, h + 36))
    ImageDraw.Draw(img).rounded_rectangle((18, 18, w + 18, h + 18), radius=13, fill=169)
    return img.filter(ImageFilter.GaussianBlur(7))


def burst(img, x, y, f):
    if not 0 < f < 1:
        return
    d = ImageDraw.Draw(img)
    for i in range(4):
        dx, dy = (-1 if i % 2 else 1), (-1 if i < 2 else 1)
        px = x + dx * (32 + 18 * f)
        py = y + dy * (85 + 22 * f)
        r = 8 * math.sin(f * math.pi)
        d.polygon(
            [
                (px, py - r),
                (px + r * 0.23, py - r * 0.2),
                (px + r * 0.8, py),
                (px + r * 0.23, py + r * 0.2),
                (px, py + r),
                (px - r * 0.23, py + r * 0.2),
                (px - r * 0.8, py),
                (px - r * 0.23, py - r * 0.2),
            ],
            "#ffdf94",
        )


def frame(code, t):
    img = sprite("felt").copy()
    tile = code.startswith("m")
    count = len(code) // 2
    back = sprite("jade" if tile else "back")
    for i in range(count):
        # Deal face down, then flip from left to right in time with the hits.
        start = i * (0.056 if tile else 0.081)
        travel = max(0, 1 - (t - start) / (0.32 if tile else 0.35)) ** 2
        landing = (
            0.71 + i * 0.24
            if count == 2
            else 0.66 + i * 0.15
            if tile
            else 0.92 + i * 0.19
        )
        p = max(0, min(1, 1 + (t - landing) / 0.40))
        angle = math.pi * (0.5 - 0.5 * math.cos(p * math.pi))
        turn = math.sin(angle)
        pitch = (158 if count == 2 else 139) if tile else 116
        cx = round(320 + (i - (count - 1) / 2) * pitch - (0 if tile else 225) * travel)
        if count == 4:
            cx += -10 if i < 2 else 10
        cy = round(139 - 260 * travel - 8 * turn)
        if cy < -120:
            continue
        face = back if p < 0.5 else sprite(code[2 * i : 2 * i + 2])
        w = max(1, round(face.width * abs(math.cos(angle))))
        h = round(face.height + 12 * turn)
        depth = round((36 if tile else 3) * turn)
        shade = shadow(w + depth, face.height)
        img.paste(
            (0, 10, 13),
            (cx - shade.width // 2 + 3, cy - shade.height // 2 + 11 + round(9 * turn)),
            shade,
        )
        if tile:
            layer = ImageDraw.Draw(img)
            left = cx - (w + depth) // 2
            for lift, color in [
                (12, "#033b32"),
                (10, "#14816b"),
                (6, "#b9a884"),
                (4, "#eddfba"),
            ]:
                layer.rounded_rectangle(
                    (
                        left,
                        cy - h // 2 + lift,
                        left + w + depth - 1,
                        cy + h // 2 + lift - 1,
                    ),
                    radius=13,
                    fill=color,
                )
        if (w, h) != face.size:
            face = face.resize((w, h), Image.Resampling.BILINEAR)
        if travel and not tile:
            face = face.rotate(
                -24 * travel, expand=True, resample=Image.Resampling.BILINEAR
            )
        ox = round((-1 if p < 0.5 else 1) * depth / 2)
        img.paste(face, (cx - face.width // 2 + ox, cy - face.height // 2), face)
        burst(img, cx, cy, (t - landing + 0.04) / 0.43)
    return img


@lru_cache(maxsize=48)
def poster(code):
    out = io.BytesIO()
    frame(code, 3).save(out, "JPEG", quality=93)
    return out.getvalue()


@lru_cache(maxsize=48)
def movie(code, sound):
    tile = code.startswith("m")
    cue = "tile" if tile else "deal"
    duration = 1.92 if tile else 2.34
    # Keep temp files private and bounded. FFmpeg moves the index before the video.
    with tempfile.TemporaryDirectory() as td:
        output = Path(td) / "play.mp4"
        args = [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-loglevel",
            "error",
            "-nostdin",
            "-threads",
            "1",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            "640x288",
            "-r",
            str(FPS),
            "-i",
            "pipe:0",
        ]
        if sound:
            args.extend(
                [
                    "-i",
                    str(ROOT / "static" / "sfx" / (cue + ".mp3")),
                    "-c:a",
                    "aac",
                    "-b:a",
                    "128k",
                    "-af",
                    "apad",
                    "-shortest",
                ]
            )
        args.extend(
            [
                "-filter_threads",
                "1",
                "-c:v",
                "libx264",
                "-preset",
                "ultrafast",
                "-crf",
                "19",
                "-pix_fmt",
                "yuv420p",
                "-profile:v",
                "baseline",
                "-level:v",
                "3.0",
                "-threads",
                "1",
                "-movflags",
                "+faststart",
                str(output),
            ]
        )
        frames = b"".join(
            frame(code, i / FPS).tobytes() for i in range(round(duration * FPS))
        )
        subprocess.run(
            args,
            input=frames,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            check=True,
            timeout=10,
        )
        return output.read_bytes()


def render(code, sound, extension):
    if extension == "jpg":
        return poster(code)
    # Serialize cache misses only on media requests, never in the webhook.
    with LOCK:
        return movie(code, sound)
