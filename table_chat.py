"""Short-lived table chat, kept outside the bot database and backups."""

import hmac
import secrets
import subprocess
import threading
import time
from collections import OrderedDict

import imageio_ffmpeg

TTL = 900
MAX_UPLOAD = 640 * 1024
MAX_MESSAGES = 30
MAX_VOICES = 8
MAX_ROOMS = 32
rooms = OrderedDict()
gate = threading.RLock()
encoder = threading.BoundedSemaphore(2)
_speaker_key = secrets.token_bytes(32)


def speaker(table_id, uid):
    """Match a message to a seat without sending LINE IDs or linking tables."""
    data = f"{table_id}:{uid}".encode()
    return hmac.digest(_speaker_key, data, "sha256").hex()[:24]


class ChatError(ValueError):
    pass


def voice_mp3(data):
    """Decode browser recordings to a common format. Never serve raw uploads."""
    if data.startswith(b"\x1aE\xdf\xa3"):
        fmt = "matroska"
    elif data.startswith(b"OggS"):
        fmt = "ogg"
    elif data[4:8] == b"ftyp":
        fmt = "mov"
    else:
        raise ChatError("不支援這個錄音格式，請改用手機瀏覽器。")
    if not encoder.acquire(blocking=False):
        raise ChatError("其他人正在傳語音，請稍後再送。")
    try:
        result = subprocess.run(
            [
                imageio_ffmpeg.get_ffmpeg_exe(),
                "-v",
                "error",
                "-nostdin",
                "-threads",
                "1",
                "-protocol_whitelist",
                "pipe",
                "-f",
                fmt,
                "-i",
                "pipe:0",
                "-map",
                "0:a:0",
                "-map_metadata",
                "-1",
                "-vn",
                "-t",
                "15",
                "-ac",
                "1",
                "-ar",
                "24000",
                "-c:a",
                "libmp3lame",
                "-b:a",
                "48k",
                "-f",
                "mp3",
                "pipe:1",
            ],
            input=data,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=6,
        )
        if result.returncode or not 1100 <= len(result.stdout) <= 96000:
            raise ChatError("無法讀取錄音，請重新錄一段。")
        return result.stdout
    except (OSError, subprocess.TimeoutExpired, RuntimeError) as err:
        raise ChatError("錄音處理失敗，請稍後再試。") from err
    finally:
        encoder.release()


def prune(now):
    for key, rows in list(rooms.items()):
        while rows and rows[0]["at"] <= now - TTL:
            rows.pop(0)
        if not rows:
            del rooms[key]


def snapshot(key, uid):
    with gate:
        now = time.time()
        prune(now)
        return {
            "at": now,
            "items": [
                {
                    "id": row["id"],
                    "at": row["at"],
                    "name": row["name"],
                    "me": row["uid"] == uid,
                    "speaker": speaker(key[1], row["uid"]),
                    "host": row["host"],
                    "text": row["text"],
                    "voice": bool(row["audio"]),
                }
                for row in rooms.get(key, [])
            ],
        }


def clip(key, mid):
    with gate:
        prune(time.time())
        return next((m["audio"] for m in rooms.get(key, []) if m["id"] == mid), None)


def post(key, uid, name, host, text="", audio=None):
    if audio is None and (
        not isinstance(text, str) or not 1 <= len(text.strip()) <= 200
    ):
        raise ChatError("請輸入 1 到 200 個字。")
    now = time.time()
    with gate:
        prune(now)
        rows = rooms.setdefault(key, [])
        if any(x["uid"] == uid and now - x["at"] < 0.8 for x in rows):
            raise ChatError("傳送太快了，請稍等一下。")
        rows.append(
            {
                "id": secrets.token_hex(10),
                "at": now,
                "uid": uid,
                "name": name,
                "host": host,
                "text": text.strip(),
                "audio": audio,
            }
        )
        del rows[:-MAX_MESSAGES]
        voices = [m for m in rows if m["audio"]]
        if len(voices) > MAX_VOICES:
            rows.remove(voices[0])
        rooms.move_to_end(key)
        if len(rooms) > MAX_ROOMS:
            rooms.popitem(last=False)
        return snapshot(key, uid)
