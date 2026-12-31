"""LINE group assistant. All network operations are separated from state mutations."""

import base64
import hashlib
import hmac
import io
import json
import os
import sqlite3
import threading
import time
from pathlib import Path

import requests
from cryptography.fernet import Fernet, InvalidToken
from flask import (
    Flask,
    Response,
    abort,
    jsonify,
    request,
    send_file,
    send_from_directory,
)
from PIL import Image, ImageOps
from redis.exceptions import RedisError

import animation
import club
import commands
import games
from queries import lookup
from store import Store, fresh
from views import text

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024
store = Store()
VERSION = "2.8.0"
club.register(app, lambda: store)
LINE = "https://api.line.me/v2/bot"


def headers():
    return {"Authorization": "Bearer " + os.environ["CHANNEL_ACCESS_TOKEN"]}


def send(target, messages, push=False):
    if not messages:
        return True
    if len(messages) > 5:
        raise ValueError("LINE message limit")
    url = LINE + "/message/" + ("push" if push else "reply")
    data = {"to" if push else "replyToken": target, "messages": messages}
    try:
        resp = requests.post(url, headers=headers(), json=data, timeout=(3, 6))
        if resp.ok:
            return True
        app.logger.warning("LINE delivery failed: %s", resp.status_code)
        if resp.status_code == 400 and any(m["type"] == "textV2" for m in messages):
            # A group member can leave before settlement. The ledger is still valid.
            return send(
                target,
                [text("已完成結算，部分成員無法標記。請輸入「查帳」查看。")],
                push,
            )
    except requests.RequestException:
        app.logger.warning("LINE delivery unavailable")
    return False


def profile(c):
    kind, u, gid = c["kind"], c["uid"], c["gid"]
    url = f"{LINE}/profile/{u}" if kind == "user" else f"{LINE}/{kind}/{gid}/member/{u}"
    try:
        r = requests.get(url, headers=headers(), timeout=3)
        r.raise_for_status()
        return r.json()["displayName"][:48]
    except (requests.RequestException, KeyError, ValueError):
        return "玩家" + u[-4:]


def image_data(mid):
    try:
        with requests.get(
            f"https://api-data.line.me/v2/bot/message/{mid}/content",
            headers=headers(),
            stream=True,
            timeout=5,
        ) as resp:
            resp.raise_for_status()
            data = resp.raw.read(5000001)
            if len(data) > 5000000:
                return None
        with Image.open(io.BytesIO(data)) as im:
            if im.width * im.height > 16000000:
                return None
            im.thumbnail((1024, 1024))
            out = io.BytesIO()
            ImageOps.exif_transpose(im).convert("RGB").save(out, "JPEG", quality=78)
            if out.tell() > 400000:
                return None
            return base64.b64encode(out.getvalue()).decode()
    except (
        requests.RequestException,
        OSError,
        ValueError,
        Image.DecompressionBombError,
    ):
        return None


def prepare(db, c):
    if (
        c["event"] not in ("message", "postback")
        or commands.permissions(db, c) is not None
    ):
        return
    cmd, u = c["cmd"], c["uid"]
    if cmd in ("遊戲廳", "入桌"):
        club.prepare(db, c)
    r = db["groups"].get(c["gid"], {})
    if cmd in commands.LOOKUP:
        c["result"] = lookup(cmd, c["arg"])
    elif cmd == "自動泰翻" and r.get("thai", True):
        c["result"] = lookup("中", c["arg"])
    if u not in r.get("names", {}) and (
        cmd in {"押", "搶莊", "同意暫存"} or u in r.get("consent", [])
    ):
        c["name"] = profile(c)
    if c["msg"].get("type") == "image" and u in r.get("consent", []):
        c["image"] = image_data(c["msg"]["id"])


def prune(db, now):
    club.prune(db, now)
    for key in ("events", "exports"):
        if key in db:
            db[key] = {k: t for k, t in db[key].items() if t > now}
    db["media"] = {k: x for k, x in db["media"].items() if x["until"] > now}
    for r in db["groups"].values():
        commands.expire(r, now)


def timer_event(gid, tag, deadline):
    def work(db):
        r = db["groups"].get(gid)
        if not r or not r["active"] or not r["game"] or games.tag(r["game"]) != tag:
            return []
        return games.tick(r, time.time())

    try:
        messages = store.mutate(work)
        if messages:
            send(gid, messages, True)
    except Exception:
        app.logger.exception("Round scheduler error")
    finally:
        if time.time() >= deadline:
            with lock:
                scheduled.discard((gid, tag))


lock = threading.Lock()
scheduled = set()


def schedule(gid, g):
    if not g or not g["deadline"]:
        return
    tag = games.tag(g)
    with lock:
        if (gid, tag) in scheduled:
            return
        scheduled.add((gid, tag))
    deadline = g["deadline"]
    for t in (deadline - 5, deadline):
        if t < time.time() and t != deadline:
            continue
        timer = threading.Timer(
            max(0, t - time.time() + 0.03), timer_event, args=(gid, tag, deadline)
        )
        timer.daemon = True
        timer.start()


def process(e):
    if e.get("type") == "memberLeft":
        gid = e["source"].get("groupId")

        def left(db):
            for user in e.get("left", {}).get("members", []):
                if gid and user.get("userId"):
                    club.revoke(db, gid, user["userId"])

        store.mutate(left)
        return True
    c = commands.decode(e)
    if not c or not c["gid"]:
        return True
    gid = c["gid"]
    eid = (
        e.get("webhookEventId") or e.get("message", {}).get("id") or e.get("replyToken")
    )
    snap = store.read()
    if eid and snap["events"].get(eid, 0) > time.time():
        return True
    prepare(snap, c)

    def apply(db):
        now = time.time()
        prune(db, now)
        if eid and eid in db["events"]:
            return [], [], None, []
        r = db["groups"].get(gid)
        over = (
            games.tick(r, now)
            if r and r["active"] and r["game"] and 0 < r["game"]["deadline"] <= now
            else []
        )
        if over and c["cmd"] in ("開牌", "推", "妞妞", "推筒子", "收牌"):
            out = over
            over = []
        else:
            out = commands.route(db, c, now)
        r = db["groups"].get(gid)
        selected = []
        if c["cmd"] == "抓" and r and commands.permissions(db, c) is None:
            selected = [x["id"] for x in r["withdrawn"][:5]]
        if eid:
            db["events"][eid] = now + 86400
        return out, selected, r and r["game"], over

    out, selected, g, over = store.mutate(apply)
    schedule(gid, g)
    if over:
        send(gid, over, True)
    if not out:
        return True
    ok = send(e["replyToken"], out)
    if selected and ok:

        def acknowledge(db):
            r = db["groups"].get(gid)
            if r:
                r["withdrawn"] = [x for x in r["withdrawn"] if x["id"] not in selected]

        store.mutate(acknowledge)
    return ok


@app.get("/")
def home():
    return "Robot is Alive!"


@app.get("/health")
def health():
    try:
        store.read()
    except (RedisError, sqlite3.Error, OSError, ValueError):
        return {"status": "storage unavailable"}, 503
    return {
        "version": VERSION,
        "storage": "key-value" if store.client is not None else "sqlite",
        "configured": all(
            os.getenv(k) for k in ("CHANNEL_SECRET", "CHANNEL_ACCESS_TOKEN", "OWNER_ID")
        ),
    }


@app.get("/guide")
def guide():
    return send_from_directory(
        Path(app.root_path) / "static", "guide.pdf", mimetype="application/pdf"
    )


@app.get("/play/<token>/<name>.<ext>")
def play(token, name, ext):
    code = name.removesuffix("-quiet")
    sound = code == name
    if ext not in ("mp4", "jpg") or not animation.allowed(token, code, sound):
        abort(404)
    data = animation.render(code, sound, ext)
    return send_file(
        io.BytesIO(data),
        mimetype="video/mp4" if ext == "mp4" else "image/jpeg",
        conditional=True,
        max_age=604800,
        etag=hashlib.sha256(data).hexdigest(),
    )


@app.get("/media/<key>.jpg")
def media(key):
    v = store.read()["media"].get(key)
    if not v or v["until"] <= time.time():
        abort(404)
    return Response(
        base64.b64decode(v["data"]),
        mimetype="image/jpeg",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/callback")
def callback():
    raw = request.get_data()
    secret = os.getenv("CHANNEL_SECRET")
    if not secret:
        abort(503)
    expected = base64.b64encode(
        hmac.digest(secret.encode(), raw, hashlib.sha256)
    ).decode()
    if not hmac.compare_digest(
        expected.encode(), request.headers.get("X-Line-Signature", "").encode()
    ):
        abort(400)
    try:
        events = json.loads(raw)["events"]
    except (ValueError, KeyError, TypeError):
        abort(400)
    if not isinstance(events, list):
        abort(400)
    ok = True
    for event in events:
        try:
            if not process(event):
                ok = False
        except Exception:
            app.logger.exception("Webhook processing failed")
            ok = False
    return ("OK", 200) if ok else ("Retry", 503)


def cipher():
    key = os.getenv("BACKUP_KEY")
    if not key:
        abort(503)
    return Fernet(key.encode())


def export(db):
    snapshot = {
        "version": 2,
        "groups": {},
        "blocked": db["blocked"],
        "admins": db["admins"],
    }
    for gid, r in db["groups"].items():
        snapshot["groups"][gid] = dict(
            r, cached={}, withdrawn=[], consent=[], clear=None
        )
        snapshot["groups"][gid].pop("club", None)
    return cipher().encrypt(json.dumps(snapshot, ensure_ascii=False).encode())


@app.get("/backup/<token>")
def download(token):
    if request.method == "HEAD":
        return "", 200

    def claim(db):
        if db.get("exports", {}).pop(token, 0) < time.time():
            abort(404)
        return export(db)

    return Response(
        store.mutate(claim),
        mimetype="application/octet-stream",
        headers={
            "Content-Disposition": 'attachment; filename="clubhouse.bak"',
            "Cache-Control": "no-store",
        },
    )


def active(db):
    return [
        gid for gid, r in db["groups"].items() if r["kind"] == "group" and r["active"]
    ]


def verify_line():
    """Validate fixtures with LINE. Never send messages or test against live user IDs."""
    from store import room
    from views import BASE, dice, hand, mentions, menu, settings

    r = room()
    r["game"] = games.new("推", "fixture")
    items = [
        [menu(), settings(r), games.board(r), dice(5, True), dice(2, False)],
        [
            menu(show_settings=True),
            games.inventory(r),
            *games.run(room(), "fixture", "試牌", ""),
            club.invitation("123456789abc", "@fixture"),
            club.ticket_card("fixture"),
        ],
        [
            hand(
                [1, 0.5],
                "推",
                "1.5 點",
                "範例",
                True,
                "example.1",
                stats=games.meter(r["game"]),
                sound=True,
            ),
            hand(
                [[v, "♥"] for v in (1, 10, 11, 12, 13)],
                "牛",
                "牛 1",
                "範例",
                False,
                "example.1",
                sound=True,
            ),
            *mentions([("U" + "0" * 32, "測試")]),
        ],
    ]
    checks = {}
    try:
        checks["club_entry"] = bool(club.bot_id())
    except (requests.RequestException, ValueError, KeyError):
        checks["club_entry"] = False
    for i, group in enumerate(items):
        resp = requests.post(
            LINE + "/message/validate/reply",
            headers=headers(),
            json={"messages": group},
            timeout=5,
        )
        checks[f"cards{i}"] = resp.status_code
        if resp.status_code == 400:
            checks[f"details{i}"] = resp.json().get("details", [])[:5]
    info = requests.get(
        LINE + "/channel/webhook/endpoint", headers=headers(), timeout=5
    )
    checks["webhook"] = info.status_code
    if info.ok:
        data = info.json()
        checks.update(
            active=data.get("active"),
            correct_url=data.get("endpoint") == BASE + "/callback",
        )
    return checks


@app.post("/api/control")
def control():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        abort(400)
    pwd = os.getenv("API_PASSWORD", "")
    provided = data.get("password")
    if (
        not pwd
        or not isinstance(provided, str)
        or not hmac.compare_digest(provided.encode(), pwd.encode())
    ):
        return jsonify(status="error", message="密碼錯誤或控制台未啟用"), 403
    cmd = data.get("command")
    payload = data.get("payload", {})
    if not isinstance(payload, dict):
        abort(400)
    if cmd == "verify_line":
        return jsonify(verify_line())
    if cmd == "verify_gold":
        result = lookup("金價")
        return jsonify(reply=result.get("altText", result.get("text")))
    if cmd == "get_status":
        db = store.read()
        return jsonify(status="ok", blacklist=db["blocked"], active_groups=active(db))
    if cmd == "broadcast":
        msg = payload.get("message")
        if not isinstance(msg, str) or not msg.strip() or len(msg) > 2000:
            abort(400)
        groups = active(store.read())
        count = sum(send(gid, [text("群組公告\n" + msg)], True) for gid in groups)
        return jsonify(status="ok", message=f"已發送到 {count} / {len(groups)} 個群組")
    if cmd == "backup":
        return jsonify(status="ok", backup=export(store.read()).decode())
    if cmd == "restore":
        try:
            saved = json.loads(cipher().decrypt(payload["backup"].encode()))
            if saved["version"] != 2 or payload.get("confirm") != "RESTORE":
                abort(400)
        except (ValueError, InvalidToken, AttributeError, KeyError, TypeError):
            abort(400)

        def restore(db):
            if db["groups"] and not payload.get("replace"):
                abort(409)
            db.update(fresh(), exports={}, visits={}, tickets={}, invites={})
            for key in ("groups", "admins", "blocked"):
                db[key] = saved[key]

        store.mutate(restore)
        for gid, r in saved["groups"].items():
            schedule(gid, r["game"])
        return jsonify(status="ok", message="已還原備份")

    def change(db):
        if cmd in ("blacklist_add", "blacklist_remove"):
            context = {
                "cmd": "黑名單" if cmd == "blacklist_add" else "解黑",
                "mentions": {},
                "arg": str(payload.get("user_id", "")),
            }
            result = commands.modify_access(db, context)[0]["text"]
            return result if "已處理" in result else None
        if cmd == "reset_game":
            r = db["groups"].get(payload.get("group_id"))
            if r:
                if r["game"]:
                    games.finish(r)
                return "已重置牌桌，已完成的局數已入帳。"

    result = store.mutate(change)
    if not result:
        return jsonify(status="error", message="指令或對象無效"), 400
    return jsonify(status="ok", message=result)


def resume():
    while True:
        try:
            store.mutate(lambda db: prune(db, time.time()))
            for gid, r in store.read()["groups"].items():
                if r["active"]:
                    schedule(gid, r["game"])
        except Exception:
            app.logger.exception("Could not reload active timers")
        time.sleep(60)


def warm_weather():
    """Exercise the default lookup once from the deployed host, without LINE."""
    reply = lookup("天氣")
    if reply.get("type") == "flex":
        source = reply["contents"]["body"]["contents"][-1]["text"]
        forecast = "partial" if "暫無資料" in reply["altText"] else "complete"
        print("Weather lookup ready", source, "rain/wind", forecast, flush=True)
    else:
        app.logger.warning("Weather lookup unavailable at startup")


if os.getenv("CHANNEL_SECRET") and os.getenv("BOT_TEST") != "1":
    threading.Thread(target=resume, daemon=True).start()
    if os.getenv("RENDER"):
        threading.Thread(target=warm_weather, daemon=True).start()

if __name__ == "__main__":
    app.run()
