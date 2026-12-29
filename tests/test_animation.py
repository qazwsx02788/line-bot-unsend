"""Exercise real video, sound and seeking locally, without contacting LINE."""

import array
import io
import subprocess
from urllib.parse import urlsplit

import imageio_ffmpeg
import pytest
from PIL import Image, ImageChops, ImageStat

import animation
import app as bot
import games
import views


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("CHANNEL_SECRET", "testing")
    return bot.app.test_client()


def decoded(data, *opts):
    return subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", "pipe:0", *opts, "-"],
        input=data,
        capture_output=True,
        check=True,
        timeout=10,
    ).stdout


def check_movie(client, msg, sound):
    assert msg["type"] == "flex"
    assert msg["contents"]["size"] == "mega"
    hero = msg["contents"]["hero"]
    assert hero["type"] == "video"
    assert hero["aspectRatio"] == hero["altContent"]["aspectRatio"] == "20:9"
    assert hero["previewUrl"] == hero["altContent"]["url"]
    assert hero["url"].startswith("https://")
    path = urlsplit(hero["url"]).path
    poster = client.get(urlsplit(hero["previewUrl"]).path)
    assert poster.status_code == 200 and poster.mimetype == "image/jpeg"
    assert len(poster.data) < 1_000_000
    img = Image.open(io.BytesIO(poster.data))
    assert img.size == (640, 288)
    movie = client.get(path)
    assert movie.status_code == 200 and movie.mimetype == "video/mp4"
    data = movie.data
    assert data.index(b"moov") < data.index(b"mdat")
    assert b"avc1" in data
    assert (b"mp4a" in data) == sound
    if sound:
        pcm = array.array(
            "h", decoded(data, "-vn", "-ac", "1", "-ar", "16000", "-f", "s16le")
        )
        assert max(pcm) > 3000 and len(pcm) > 16000
    stills = decoded(data, "-an", "-vf", "fps=4", "-f", "rawvideo", "-pix_fmt", "rgb24")
    size = 640 * 288 * 3
    assert len(stills) >= 7 * size and stills[:size] != stills[-size:]
    finish = Image.frombytes("RGB", (640, 288), stills[-size:])
    assert max(ImageStat.Stat(ImageChops.difference(img, finish)).mean) < 8
    res = client.get(path, headers={"Range": "bytes=325-450"})
    assert res.status_code == 206 and res.data == data[325:451]
    assert res.headers["Content-Range"] == f"bytes 325-450/{len(data)}"
    assert client.head(path).content_length == len(data)


@pytest.mark.parametrize("sound", [True, False])
@pytest.mark.parametrize("n", range(1, 7))
def test_dice(client, n, sound):
    msg = views.dice(n, sound)
    assert f"{n} 點" in msg["altText"]
    assert f"/{n}." in msg["contents"]["hero"]["previewUrl"]
    check_movie(client, msg, sound)


@pytest.mark.parametrize("sound", [True, False])
@pytest.mark.parametrize(
    ("mode", "faces", "key"),
    [
        ("推", [1, 0.5], "m1m0"),
        ("牛", [[5, "♠"], [10, "♥"], [1, "♣"], [11, "♦"], [12, "♥"]], "s5hTcAdJhQ"),
        ("推", [9, 9, 4, 1], "m9m9m4m1"),
    ],
)
def test_flip(client, mode, faces, key, sound):
    if len(faces) == 4:
        msg = views.trial(faces, ["9 筒對", "5 點"], views.label("試牌"), sound)
    else:
        msg = views.hand(
            faces, mode, games.score(mode, faces)[1], "人名不進影片", sound=sound
        )
    url = msg["contents"]["hero"]["url"]
    assert key in url and "人名" not in url
    check_movie(client, msg, sound)
    path = urlsplit(url).path
    assert client.get(path.replace(key, "m7m9")).status_code == 404
    assert client.get(path.replace(".mp4", ".png")).status_code == 404
    assert client.get("/play/demo/" + key + ".mp4").status_code == 404


def test_all_faces_have_unique_art():
    codes = set()
    for mode in ["牛", "推"]:
        for value in games.deck(mode):
            code = animation.encode_faces([value], mode)
            assert animation.sprite(code).height > 100
            codes.add(code)
    assert len(codes) == 62
    assert len({animation.sprite(k).tobytes() for k in codes}) == 62
