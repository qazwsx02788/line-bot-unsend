"""Group invitations grant no identity. Private tickets are single use."""

import hashlib
import os
import re
import secrets
import threading
import time
from collections import OrderedDict
from functools import lru_cache
from urllib.parse import quote

import requests
from flask import jsonify, request, send_from_directory

import casino
import table_chat
from store import room
from views import BASE, panel, text

API = "https://api.line.me/v2/bot"
LIFF = os.getenv("LIFF_ID", "")
PREVIEW = BASE + "/club"
demos = OrderedDict()
lock = threading.Lock()


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def enabled(r):
    return r and r["kind"] == "group" and r["active"] and r.get("web_on", True)


def prune(db, now):
    for k in ("visits", "tickets", "invites"):
        if k in db:
            db[k] = {i: v for i, v in db[k].items() if v["exp"] > now}
    for r in db["groups"].values():
        casino.expire(r, now)


def revoke(db, gid, uid=None):
    for k in ("visits", "tickets", "invites"):
        for i, v in list(db.get(k, {}).items()):
            if v["gid"] == gid and (uid is None or uid == v.get("uid")):
                del db[k][i]
    r = db["groups"].get(gid)
    if r:
        if uid is None:
            casino.close(r)
        else:
            casino.remove_user(r, uid)


def auth():
    return {"Authorization": "Bearer " + os.environ["CHANNEL_ACCESS_TOKEN"]}


@lru_cache(maxsize=1)
def bot_id():
    response = requests.get(API + "/info", headers=auth(), timeout=3)
    response.raise_for_status()
    return response.json()["basicId"]


def member(gid, uid):
    try:
        res = requests.get(f"{API}/group/{gid}/member/{uid}", headers=auth(), timeout=4)
        res.raise_for_status()
        profile = res.json()
        if profile["userId"] == uid:
            photo = profile.get("pictureUrl")
            if not isinstance(photo, str) or not re.fullmatch(
                r"https://[a-z0-9.-]+\.line-scdn\.net/[^\s]+", photo
            ):
                photo = None
            return profile["displayName"][:48], photo
    except (requests.RequestException, ValueError, KeyError, TypeError):
        pass
    return None


def prepare(db, c):
    if c["kind"] == "group" and c["cmd"] == "遊戲廳":
        try:
            c["basic"] = bot_id()
        except (requests.RequestException, ValueError, KeyError):
            pass
    if c["kind"] == "user" and c["cmd"] == "入桌":
        code = c["arg"].strip().lower()
        row = db.get("invites", {}).get(code)
        if row and row["exp"] > time.time() and enabled(db["groups"].get(row["gid"])):
            c["member"] = member(row["gid"], c["uid"])


def entry(game):
    return PREVIEW + ("?game=" + game if game in ("half", "poker") else "")


def invitation(code, basic, game=""):
    buttons = []
    if LIFF:
        buttons.append(
            (
                "進入牌桌",
                f"https://liff.line.me/{LIFF}/?room={code}"
                + ("&game=" + game if game else ""),
            )
        )
    if basic:
        buttons.append(
            (
                "私訊入桌",
                "https://line.me/R/oaMessage/"
                + quote(basic, safe="")
                + "/?"
                + quote("入桌 " + code),
            )
        )
    buttons.append(("單人試玩", entry(game)))
    return panel(
        "聚樂所    /    GRAND ROYALE",
        {"half": "十點半 · 過五關", "poker": "德州撲克 · 2～9 人"}.get(
            game, "妞妞・推筒子・十點半・德州・骰子"
        ),
        [
            "點「私訊入桌」，送出預填訊息，領取自己的入場券。"
            if basic
            else "請私訊機器人下方指令領取入場券。",
            f"入桌 {code}",
            "邀請有效 30 分鐘。限本群成員，每局輸贏自動記入群組公帳。單人試玩不入帳。",
        ],
        buttons,
    )


def ticket_card(raw, game=""):
    return panel(
        "聚樂所    /    個人入場券",
        "準備入桌",
        [
            "這張票只能使用一次，5 分鐘內有效。請勿轉傳。",
            "確認帶入金額與盲注再入座，每手輸贏自動記帳。"
            if game == "poker"
            else "進場後點籌碼或坐莊，後續翻牌會自動播放音效。",
        ],
        [("進入牌桌", entry(game) + "#ticket=" + raw)],
    )


def command(db, c, r, now):
    cmd, gid, u = c["cmd"], c["gid"], c["uid"]
    if cmd in ("網頁關", "網頁開"):
        if c["kind"] != "group":
            return [text("請在要調整的群組使用。")]
        r["web_on"] = cmd == "網頁開"
        if not r["web_on"]:
            revoke(db, gid)
        return [
            text(
                "網頁牌桌已開放。"
                if r["web_on"]
                else "已關閉網頁牌桌。未發牌的注已取消，已發牌的局結算入帳。"
            )
        ]
    if cmd == "遊戲廳":
        game = c["arg"] if c.get("arg") in ("half", "poker") else ""
        if c["kind"] != "group":
            return [
                panel(
                    "聚樂所    /    GRAND ROYALE",
                    "單人試玩",
                    ["多人請在群組輸入「遊戲廳」，再用個人入場券加入。"],
                    [("開始試玩", entry(game))],
                )
            ]
        if not enabled(r):
            return [text("網頁牌桌已關閉，請擁有者輸入「網頁開」。")]
        invites = db.setdefault("invites", {})
        code = next(
            (
                k
                for k, v in invites.items()
                if v["gid"] == gid
                and v.get("game", "half" if v.get("half") else "") == game
                and v["exp"] > now + 120
            ),
            secrets.token_hex(6),
        )
        invites[code] = {"gid": gid, "exp": now + 1800, "game": game}
        return [invitation(code, c.get("basic"), game)]
    if c["kind"] != "user":
        return [text("請用自己的 LINE 私訊機器人領票。群組打「遊戲廳」可以取得入口。")]
    row = db.get("invites", {}).get(c["arg"].strip().lower())
    if not row or row["exp"] <= now or not enabled(db["groups"].get(row["gid"])):
        return [text("邀請無效或已到期。請在群組輸入「遊戲廳」重新取得。")]
    if not c.get("member"):
        return [text("LINE 暫時無法確認群組成員資格。請確認仍在群組並重試。")]
    gid = row["gid"]
    db["groups"][gid]["names"][u], photo = c["member"]
    raw = secrets.token_urlsafe(32)
    db.setdefault("tickets", {})[digest(raw)] = {
        "gid": gid,
        "uid": u,
        "exp": now + 300,
        "photo": photo,
    }
    return [ticket_card(raw, row.get("game", "half" if row.get("half") else ""))]


def group_view(db, gid, uid, now):
    # Keep profile images scoped to active, verified room visits.
    visitors = {
        v["uid"]: v.get("photo")
        for v in db.get("visits", {}).values()
        if v["gid"] == gid
        and v["exp"] > now
        and v.get("seen", 0) > now - 75
        and v["uid"] not in db["blocked"]
    }
    view = casino.view(db["groups"][gid], uid, visitors=visitors)
    view["chat"] = table_chat.snapshot((gid, view["id"]), uid)
    return view


def session(db, gid, uid, now, photo=None):
    r = db["groups"].get(gid)
    if not enabled(r) or uid in db["blocked"]:
        return None
    token = secrets.token_urlsafe(32)
    db.setdefault("visits", {})[digest(token)] = {
        "gid": gid,
        "uid": uid,
        "exp": now + 7200,
        "photo": photo,
        "seen": now,
    }
    casino.expire(r, now)
    return {"token": token, "state": group_view(db, gid, uid, now)}


def exchange(db, key, now):
    row = db.get("tickets", {}).pop(digest(key), None)
    if row and row["exp"] > now:
        return session(db, row["gid"], row["uid"], now, row.get("photo"))


def liff_login(store, code, token):
    if not LIFF or not isinstance(code, str) or not isinstance(token, str):
        return
    row = store.read().get("invites", {}).get(code)
    if not row or row["exp"] <= time.time():
        return
    try:
        res = requests.post(
            "https://api.line.me/oauth2/v2.1/verify",
            data={"id_token": token, "client_id": LIFF.split("-")[0]},
            timeout=4,
        )
        res.raise_for_status()
        uid = res.json()["sub"]
        if not re.fullmatch(r"U[0-9a-f]{32}", uid):
            return
        who = member(row["gid"], uid)
    except (requests.RequestException, KeyError, TypeError, ValueError):
        return
    if not who:
        return

    def apply(db):
        current = db.get("invites", {}).get(code)
        if current and current["gid"] == row["gid"] and current["exp"] > time.time():
            db["groups"][row["gid"]]["names"][uid], photo = who
            return session(db, row["gid"], uid, time.time(), photo)

    return store.mutate(apply)


def practice(token, data, now):
    with lock:
        if data["op"] == "practice":
            while len(demos) >= 180:
                demos.popitem(last=False)
            token = "demo-" + secrets.token_urlsafe(24)
            r = room()
            r["names"]["me"] = "你"
            demos[token] = (now, r)
        elif token in demos and demos[token][0] > now - 3600:
            r = demos[token][1]
            demos[token] = (now, r)
            demos.move_to_end(token)
            casino.move(r, "me", data, True, now)
        else:
            return None
        return {"token": token, "state": casino.view(r, "me", True)}


def register(app, storage):
    @app.get("/club")
    @app.get("/club/")
    def web_table():
        response = send_from_directory(app.static_folder, "club/index.html", max_age=0)
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; img-src 'self' data: https://*.line-scdn.net; script-src 'self' https://static.line-scdn.net; connect-src 'self' https://*.line.me https://*.line-scdn.net https://*.line.biz; frame-ancestors 'none'; base-uri 'none'"
        )
        return response

    @app.get("/club/art/<face>.png")
    def art(face):
        if not re.fullmatch(r"back|jade|m[0-9]|[shdc][A23456789TJQK]", face):
            return "", 404
        return send_from_directory(app.root_path + "/art", face + ".png", max_age=86400)

    @app.get("/club/config")
    def config():
        return jsonify(liff=LIFF)

    @app.post("/club/chat")
    def chat_post():
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        tid = request.headers.get("X-Table", "")

        def member_at_table():
            db = storage().read()
            row = db.get("visits", {}).get(digest(token))
            now = time.time()
            if not row or row["exp"] <= now or row["uid"] in db["blocked"]:
                return None
            r = db["groups"].get(row["gid"])
            if not enabled(r):
                return None
            t = r.get("club", {})
            if t.get("id") != tid or t.get("until", now + 1) <= now:
                return None
            return (
                (row["gid"], tid),
                row["uid"],
                casino.name(r, row["uid"]),
                t.get("mode") != "poker" and row["uid"] == t.get("owner"),
            )

        visitor = member_at_table()
        if not visitor:
            return jsonify(error="牌桌已變更或連線失效。"), 403
        if not request.content_length or request.content_length > table_chat.MAX_UPLOAD:
            return jsonify(error="錄音太大，請縮短再試。"), 413
        try:
            if request.is_json:
                data = request.get_json(silent=True)
                if not isinstance(data, dict):
                    return "", 400
                if "clip" in data:
                    audio = table_chat.clip(visitor[0], data["clip"])
                    if not audio:
                        return jsonify(error="這段語音已過期。"), 404
                    response = app.response_class(audio, mimetype="audio/mpeg")
                    response.headers["X-Content-Type-Options"] = "nosniff"
                else:
                    response = jsonify(table_chat.post(*visitor, text=data.get("text")))
            elif request.mimetype == "application/octet-stream":
                audio = table_chat.voice_mp3(request.get_data(cache=False))
                visitor = member_at_table()
                if not visitor:
                    return jsonify(error="連線已結束。"), 403
                response = jsonify(table_chat.post(*visitor, audio=audio))
            else:
                return "", 415
        except table_chat.ChatError as err:
            return jsonify(error=str(err)), 400
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @app.post("/club/api")
    def web_move():
        if request.content_length and request.content_length > 8192:
            return "", 413
        data = request.get_json(silent=True)
        if not isinstance(data, dict) or not isinstance(data.get("op"), str):
            return "", 400
        op = data["op"]
        token = request.headers.get("Authorization", "").removeprefix("Bearer ")
        now = time.time()
        store = storage()

        def group(db):
            row = db.get("visits", {}).get(digest(token))
            if not row or row["exp"] <= time.time() or row["uid"] in db["blocked"]:
                return
            r = db["groups"].get(row["gid"])
            if not enabled(r):
                return
            if op == "state" and (
                "club" not in r
                or casino.due(r["club"], now)
                or r["club"].get("until", now + 1) <= now
                or row.get("seen", 0) <= now - 45
            ):
                return store.mutate(refresh)
            if op != "state":
                row["seen"] = now
            casino.move(r, row["uid"], data, now=now)
            return {"state": group_view(db, row["gid"], row["uid"], now)}

        def refresh(db):
            row = db.get("visits", {}).get(digest(token))
            if row and row["exp"] > now and row["uid"] not in db["blocked"]:
                r = db["groups"].get(row["gid"])
                if enabled(r):
                    casino.expire(r, now)
                    row["seen"] = now
                    return {"state": group_view(db, row["gid"], row["uid"], now)}

        try:
            if op == "practice" or token.startswith("demo-"):
                out = practice(token, data, now)
            elif op == "ticket" and isinstance(data.get("key"), str):
                out = store.mutate(lambda db: exchange(db, data["key"], now))
            elif op == "liff":
                out = liff_login(store, data.get("code"), data.get("token"))
            elif token:
                out = group(store.read()) if op == "state" else store.mutate(group)
            else:
                out = None
        except casino.MoveError as exc:
            return jsonify(error=str(exc)), 409
        if out is None:
            return jsonify(
                error="入場券失效或已使用。請回群組打「遊戲廳」重新領票。"
            ), 401
        response = jsonify(**out, serverNow=round(time.time() * 1000))
        response.headers["Cache-Control"] = "no-store"
        return response
