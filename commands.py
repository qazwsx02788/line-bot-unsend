"""Natural language aliases and permission checks for chat and postbacks."""

import os
import re
import secrets
import time
import unicodedata
from urllib.parse import unquote

import club
import games
import ledger
import tw_weather
from store import room
from views import BASE, menu, panel, settings, text

ALIASES = {
    "遊戲廳": "遊戲廳 游戏厅 牌廳 網頁版 網頁 赌场 賭場",
    "入桌": "入桌",
    "網頁關": "網頁關 网页关",
    "網頁開": "網頁開 网页开",
    "選單": "選單 菜單 首頁 指令 幫助 選項 帮助 菜单 选单 help menu 說明",
    "手冊": "說明書 手冊 说明书 教學 教学",
    "設定": "設定 设置 設置",
    "id": "id 我的id",
    "開通": "開通 开通 啟用",
    "牌桌": "牌桌 牌局 目前牌局 遊戲 游戏",
    "牌數": "牌數 牌数 剩牌 剩幾張 剩几张 還有幾張 牌堆",
    "骰子": "骰子 擲骰子 摇骰子 骰",
    "搶莊": "搶莊 抢庄 開桌 开桌",
    "推筒子": "推筒子",
    "試牌": "試牌 试牌",
    "推": "推",
    "妞妞": "妞妞 牛牛",
    "押": "下注 押 下註",
    "退注": "退注 取消下注",
    "封盤": "封盤 封盘 停 停止下注",
    "開放下注": "開放下注 开放下注 解封盤",
    "開牌": "開 開牌 开牌 翻牌 發牌 发牌",
    "下莊": "下莊 下庄 結算 结算 散桌",
    "收牌": "收牌",
    "洗牌": "洗牌",
    "洗乾淨": "洗乾淨 洗干净",
    "記": "記 记 記帳 记账",
    "還": "還 还 還款 还款",
    "查帳": "帳 账 查帳 查账 查帳本 帳本 账本",
    "明細": "明細 明细 查明細 查明细",
    "一筆勾銷": "一筆勾銷 一笔勾销 清帳 清账",
    "記帳教學": "記帳教學",
    "天氣": "天氣 天气 今天天氣 今天天气 今日天氣 今日天气",
    "匯率": "日幣 日元 日圓 匯率 汇率 日币",
    "金價": "金價 金价 黃金 黄金 今日金價 今日金价 一錢多少 一钱多少 黃金一錢 金價一錢",
    "泰": "泰 泰文 翻泰文",
    "中": "中 中文 翻中文",
    "翻譯": "翻譯 翻译",
    "音效開": "音效開 開音效 开音效 音效开 開啟音效",
    "音效關": "音效關 關音效 关音效 音效关 關閉音效",
    "泰翻開": "泰翻開",
    "泰翻關": "泰翻關",
    "抓": "抓 收回 撤回",
    "同意暫存": "同意暫存",
    "取消暫存": "取消暫存",
    "暫存說明": "暫存說明",
    "備份": "備份 备份",
    "黑名單": "黑名單 黑名单 封鎖 封锁",
    "解黑": "解黑 解鎖 解锁 解除封鎖",
    "新增管理員": "新增管理員 新增管理员 加管理員",
    "移除管理員": "移除管理員 移除管理员",
    "確認清帳": "確認清帳",
    "取消清帳": "取消清帳",
    "停用": "停用",
}
BY_WORD = {w: key for key, words in ALIASES.items() for w in words.split()}
ARGS = {
    "入桌",
    "搶莊",
    "押",
    "記",
    "還",
    "查帳",
    "明細",
    "天氣",
    "泰",
    "中",
    "黑名單",
    "解黑",
    "新增管理員",
    "移除管理員",
    "確認清帳",
}
OPEN = {"id", "開通", "選單", "手冊"}
ADMIN = {
    "開通",
    "一筆勾銷",
    "確認清帳",
    "取消清帳",
    "黑名單",
    "解黑",
    "停用",
}
SETTING_SWITCHES = {
    "音效開": "sound",
    "音效關": "sound",
    "泰翻開": "thai",
    "泰翻關": "thai",
}
OWNER_ONLY = {
    "設定",
    *SETTING_SWITCHES,
    "新增管理員",
    "移除管理員",
    "備份",
    "網頁開",
    "網頁關",
}
LOOKUP = {"金價", "匯率", "天氣", "泰", "中"}


def parse(value):
    raw = unicodedata.normalize("NFKC", value).strip()
    force = raw.startswith(("!", "/"))
    raw = raw.lstrip("!/").strip()
    compact = raw.lower()
    if compact in (
        "德州",
        "德撲",
        "德扑",
        "德州撲克",
        "德州扑克",
        "玩德州",
        "holdem",
        "poker",
    ):
        return "遊戲廳", "poker"
    if re.fullmatch(r"玩?(?:十|10)[點点]半", compact):
        return "遊戲廳", "half"
    if compact in ("玩推", "玩推筒子", "開推", "开推"):
        return "搶莊", "推"
    if compact in ("玩牛", "開牛", "开牛", "玩妞妞", "玩牛牛"):
        return "搶莊", "牛"
    if compact in BY_WORD:
        return BY_WORD[compact], ""
    if compact.endswith(("天氣", "天气")) and tw_weather.towns(raw[:-2]):
        return "天氣", raw[:-2].strip()
    for w in sorted(BY_WORD, key=len, reverse=True):
        cmd = BY_WORD[w]
        if cmd not in ARGS or not compact.startswith(w):
            continue
        rest = raw[len(w) :]
        if (
            rest[:1].isspace()
            or force
            or cmd == "天氣"
            or cmd == "押"
            and (w != "押" or rest[:1].isdigit())
        ):
            arg = rest.strip()
            if cmd == "搶莊":
                arg = {"妞妞": "牛", "牛牛": "牛", "妞": "牛", "推筒子": "推"}.get(
                    arg, arg
                )
            return cmd, arg
    if force:
        return "未知", ""
    if re.search(r"[\u0E01-\u0E5B]", value):
        return "自動泰翻", value
    return "", ""


def get_mentions(msg):
    result = {}
    utf = msg.get("text", "").encode("utf-16-le")
    for m in msg.get("mention", {}).get("mentionees", []):
        if not m.get("userId") or m.get("isSelf"):
            continue
        i = m["index"] * 2
        name = utf[i : i + m["length"] * 2].decode("utf-16-le").strip().lstrip("@＠")
        result[unicodedata.normalize("NFKC", name)] = m["userId"]
    return result


def decode(e):
    src = e["source"]
    kind = src["type"]
    uid = src.get("userId", "")
    gid = src.get("groupId") or src.get("roomId") or uid
    msg = e.get("message", {})
    tag = ""
    if e["type"] == "postback":
        data = e.get("postback", {}).get("data", "").split("|", 2)
        if len(data) != 3 or data[0] != "v2":
            return None
        tag = data[1]
        cmd, arg = parse(unquote(data[2]))
    elif e["type"] == "follow":
        cmd, arg = "選單", ""
    else:
        cmd, arg = parse(msg.get("text", ""))
    return {
        "uid": uid,
        "gid": gid,
        "kind": kind,
        "cmd": cmd,
        "arg": arg,
        "tag": tag,
        "msg": msg,
        "mentions": get_mentions(msg),
        "event": e["type"],
        "unsend": e.get("unsend", {}).get("messageId"),
    }


def allowed(db, c):
    return c["kind"] == "user" or db["groups"].get(c["gid"], {}).get("active", False)


def is_owner(u):
    return bool(u) and u == os.getenv("OWNER_ID")


def is_admin(db, u):
    return is_owner(u) or (bool(u) and u in db["admins"])


def permissions(db, c):
    cmd, u = c["cmd"], c["uid"]
    if not u or u in db["blocked"]:
        return []
    if not allowed(db, c) and cmd not in OPEN:
        return (
            [text("這個群組尚未開通。請管理員在群裡打「開通」。")]
            if cmd and cmd != "自動泰翻"
            else []
        )
    if cmd in OWNER_ONLY and not is_owner(u):
        return [text("這項操作限擁有者使用。")]
    if cmd in ADMIN and not is_admin(db, u):
        return [text("這項操作限管理員使用。")]
    return None


def modify_access(db, c):
    cmd = c["cmd"]
    targets = list(c["mentions"].values()) or [c["arg"]]
    if any(not re.fullmatch(r"U[a-fA-F0-9]{32}", v) for v in targets):
        return [text("請用 LINE 標記對方，例如「封鎖 @小明」，或填完整的使用者 ID。")]
    if os.getenv("OWNER_ID") in targets or (
        cmd == "黑名單" and any(is_admin(db, t) for t in targets)
    ):
        return [text("無法對這位管理員執行此操作。")]
    collection = db["admins" if "管理員" in cmd else "blocked"]
    for t in targets:
        if cmd in ("新增管理員", "黑名單"):
            if t not in collection:
                collection.append(t)
                if cmd == "黑名單":
                    for group_id in db["groups"]:
                        club.revoke(db, group_id, t)
            if cmd == "新增管理員" and t in db["blocked"]:
                db["blocked"].remove(t)
        elif t in collection:
            collection.remove(t)
    return [text(f"{cmd}｜已處理 {len(targets)} 人。")]


def forget(r, u):
    if u in r["consent"]:
        r["consent"].remove(u)
    r["cached"] = {mid: x for mid, x in r["cached"].items() if x["u"] != u}
    r["withdrawn"] = [x for x in r["withdrawn"] if x["u"] != u]


def expire(r, now):
    r["cached"] = {k: x for k, x in r["cached"].items() if x["until"] > now}
    r["withdrawn"] = [x for x in r["withdrawn"] if x["until"] > now]


def grab(r, now):
    expire(r, now)
    items = r["withdrawn"][:5]
    if not items:
        return [
            text(
                "目前沒有可查看的收回內容。只有本人同意暫存後的文字及圖片會保留 10 分鐘。"
            )
        ]
    out = []
    for x in items:
        if x.get("url"):
            out.append(
                {
                    "type": "image",
                    "originalContentUrl": x["url"],
                    "previewImageUrl": x["url"],
                }
            )
        else:
            out.append(text(f"{x['name']} 收回了訊息\n{x['text']}"))
    if len(items) < len(r["withdrawn"]):
        out[-1]["quickReply"] = {
            "items": [
                {
                    "type": "action",
                    "action": {"type": "message", "label": "下一批", "text": "抓"},
                }
            ]
        }
    return out


def route(db, c, now=None):
    now = time.time() if now is None else now
    u, gid, cmd, arg = (c[k] for k in ("uid", "gid", "cmd", "arg"))
    typ = c["event"]
    if not gid:
        return []
    if typ in ("join", "leave", "unfollow"):
        r = db["groups"].setdefault(gid, room(c["kind"]))
        if typ != "join":
            club.revoke(db, gid)
            r.update(active=False, cached={}, withdrawn=[], consent=[])
            return []
        if r["active"]:
            return [menu()]
        return [text("歡迎使用聚樂所！請管理員輸入「開通」。開通前只提供選單和說明。")]
    if typ == "unsend":
        r = db["groups"].get(gid)
        if r and r["active"]:
            expire(r, now)
            item = r["cached"].pop(c["unsend"], None)
            if item and item["u"] == u and u in r["consent"] and u not in db["blocked"]:
                r["withdrawn"].append(item)
                r["withdrawn"] = r["withdrawn"][-30:]
        return []
    denied = permissions(db, c)
    if denied is not None:
        return denied
    if cmd == "id":
        return [text("你的 LINE ID\n" + u)]
    if cmd == "選單":
        return [menu(show_settings=is_owner(u))]
    if cmd == "手冊":
        return [text("聚樂所｜圖解指令手冊\n" + BASE + "/guide")]
    if cmd == "未知":
        return [text("沒有這個指令。打「選單」就可以直接點選。")]
    r = db["groups"].setdefault(gid, room(c["kind"]))
    if cmd in ("遊戲廳", "入桌", "網頁開", "網頁關"):
        return club.command(db, c, r, now)
    if cmd == "開通":
        r["active"] = True
        return [
            text("已開通。只有擁有者可調整音效和自動泰翻中。收回暫存預設關閉。"),
            menu(show_settings=is_owner(u)),
        ]
    if cmd == "停用":
        if r["game"]:
            return [text("請先結束牌局，再停用。")]
        club.revoke(db, gid)
        r.update(active=False, cached={}, withdrawn=[], consent=[])
        return [text("群組已停用。")]
    if c.get("name"):
        r["names"][u] = c["name"]
    if cmd == "設定":
        return [settings(r)]
    if cmd in SETTING_SWITCHES:
        r[SETTING_SWITCHES[cmd]] = cmd.endswith("開")
        if cmd == "音效開":
            return [text("音效已開啟。接下來的翻牌和擲骰動畫都會內建音效。")]
        if cmd == "音效關":
            return [text("音效已關閉。接下來的遊戲動畫會靜音播放。")]
        return [text("已開啟泰文自動翻譯。" if r["thai"] else "已關閉泰文自動翻譯。")]
    if cmd in ("新增管理員", "移除管理員", "黑名單", "解黑"):
        return modify_access(db, c)
    if cmd == "翻譯":
        return [
            text(
                "翻成泰文：泰 你好\n翻成中文：中 สวัสดี\n只有機器人擁有者能開關泰文自動翻譯。翻譯文字會交由外部服務處理。"
            )
        ]
    if cmd == "暫存說明":
        return [
            panel(
                "隱私    /    本人選擇",
                "只暫存你同意的內容",
                [
                    "同意後，你接下來的普通文字與圖片會暫存 10 分鐘。這段時間即使收回，本聊天室成員仍可用「抓」查看。",
                    "取消就會清除你尚未送出的暫存內容。",
                ],
                [("同意暫存", "同意暫存"), ("取消暫存", "取消暫存")],
            )
        ]
    if cmd == "同意暫存":
        if u not in r["consent"]:
            r["consent"].append(u)
        return [
            text("已同意在這個聊天室暫存自己的訊息 10 分鐘。隨時可打「取消暫存」。")
        ]
    if cmd == "取消暫存":
        forget(r, u)
        for key, item in list(db["media"].items()):
            if item["gid"] == gid and item["u"] == u:
                db["media"].pop(key)
        return [text("已停止暫存並清除你的暫存內容。")]
    if cmd == "抓":
        return grab(r, now)
    if cmd in ("", "自動泰翻"):
        msg = c["msg"]
        if u in r["consent"] and (msg.get("type") == "text" or c.get("image")):
            expire(r, now)
            entry = {
                "id": msg["id"],
                "u": u,
                "name": r["names"].get(u, "成員"),
                "until": now + 600,
                "text": msg.get("text", ""),
            }
            if c.get("image"):
                key = secrets.token_urlsafe(24)
                db["media"][key] = {
                    "gid": gid,
                    "u": u,
                    "until": now + 600,
                    "data": c["image"],
                }
                entry["url"] = BASE + "/media/" + key + ".jpg"
            r["cached"][msg["id"]] = entry
            if len(r["cached"]) > 100:
                r["cached"].pop(next(iter(r["cached"])))
        return [c["result"]] if c.get("result") and r["thai"] else []
    if cmd in LOOKUP:
        if cmd in ("泰", "中") and not arg:
            return [text("請輸入「泰 你好」或「中 สวัสดี」。")]
        return [c["result"]]
    if cmd == "備份":
        if c["kind"] != "user":
            return [text("請擁有者私訊我「備份」，備份檔不會發到群組。")]
        token = secrets.token_urlsafe(32)
        db.setdefault("exports", {})[token] = now + 300
        return [text("5 分鐘內下載加密備份（一次有效）\n" + BASE + "/backup/" + token)]
    if cmd == "記帳教學":
        return [
            text(
                "記 小明 小美 100 晚餐\n還 小明 小美 40\n查帳\n第一個名字是欠錢的人。也能直接用 LINE 的 @ 標記。同群兩人互欠只計差額，等額就結清。"
            )
        ]
    if cmd in ("記", "還"):
        return [ledger.record(r, cmd == "還", arg, c["mentions"])]
    if cmd in ("查帳", "明細"):
        page = int(arg) if re.fullmatch(r"[0-9]{1,5}", arg) else 1
        return [ledger.show(r, page) if cmd == "查帳" else ledger.history(r, page)]
    if cmd == "一筆勾銷":
        nonce = secrets.token_hex(5)
        r["clear"] = [u, now + 60, nonce, len(r["ledger"])]
        return [
            panel(
                "管理員    /    再次確認",
                "確定清空帳本？",
                ["只有發起人可在 60 秒內確認，清空後舊明細將移出帳本。"],
                [("取消", "取消清帳"), ("確認清空", "確認清帳 " + nonce)],
            )
        ]
    if cmd == "取消清帳":
        r["clear"] = None
        return [text("已取消清帳。")]
    if cmd == "確認清帳":
        t = r["clear"]
        if not t or t[0] != u or t[1] < now or t[2] != arg or t[3] != len(r["ledger"]):
            return [text("確認已失效或帳本有變動，請重新操作。")]
        r["archive"] = r["ledger"]
        r.update(ledger=[], clear=None)
        return [text("帳本已清空。上一份會一併收錄在下次備份中。")]
    if (
        c["tag"]
        and cmd != "牌桌"
        and (not r["game"] or c["tag"] != games.tag(r["game"]))
    ):
        return [games.board(r, "舊按鈕已失效，請使用這張牌桌。")]
    return games.run(r, u, cmd, arg, is_admin(db, u), now)
