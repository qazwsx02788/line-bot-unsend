"""One points-only web table per group. All moves run inside Store.mutate."""

import secrets
import time

import animation
import games
import ledger

MODES = {"niu": "妞妞", "tile": "推筒子"}
BOT = "practice-house"
IDLE = 900


class MoveError(ValueError):
    pass


def table(r):
    return r.setdefault(
        "club",
        {"id": secrets.token_hex(10), "round": 1, "bets": {}, "net": {}},
    )


def close(r):
    r.pop("club", None)


def remove_user(r, uid):
    t = r.get("club")
    if t:
        if t.get("owner") == uid:
            close(r)
        else:
            t["bets"].pop(uid, None)


def expire(r, now):
    if r.get("club", {}).get("until", now + 1) <= now:
        close(r)


def name(r, u):
    return r["names"].get(u) or "玩家"


def hand(mode, title, cards, score):
    faces = animation.encode_faces(cards, mode)
    return {
        "title": title,
        "cards": [faces[i : i + 2] for i in range(0, len(faces), 2)],
        "score": str(score),
    }


def reveal(r, t, practice):
    host = t["owner"]
    mode = t["mode"]
    bets = t["bets"]
    if not bets:
        raise MoveError("等玩家下注後再開牌。")
    result = {"round": t["round"], "hands": {}}
    game = "推" if mode == "tile" else "牛"
    if r.get("game") and r["game"]["mode"] == game:
        raise MoveError("聊天室正在用這副牌，請先在聊天室下莊。")
    pack = games.new(game, host, r)
    n = games.HAND_SIZE[game]
    cards = games.draw(pack, (len(bets) + 1) * n)
    games.save_deck(r, pack)
    changes = {}
    result.update(title="本局結算", note=pack.get("shuffle_note", ""))
    for i, u in enumerate([host, *bets]):
        group = cards[i * n : (i + 1) * n]
        score, desc, mult = games.score(game, group)
        result["hands"][u] = hand(game, name(r, u), group, desc)
        if u == host:
            bank, k = score, mult
        else:
            changes[u] = bets[u][1] * (
                mult if score > bank else -k if score < bank else 0
            )
    for uid, v in changes.items():
        if v and not practice:
            ledger.add(
                r,
                host if v > 0 else uid,
                uid if v > 0 else host,
                abs(v),
                "網頁" + MODES[mode] + f" 第{t['round']}局",
            )
    changes[host] = ledger.points(-sum(ledger.cents(v) for v in changes.values()))
    for u, v in changes.items():
        t["net"][u] = ledger.points(ledger.cents(t["net"].get(u, 0)) + ledger.cents(v))
    result.update(changes=changes, bets=bets)
    t.update(last=result, round=t["round"] + 1, bets={}, finished=True)


def bet(t, u, data):
    v = data.get("amount")
    if u == t["owner"]:
        raise MoveError("桌主負責跟所有玩家結算，不能下注。")
    if type(v) is not int or not 1 <= v <= 999999:
        raise MoveError("請選擇 1 到 999999 的整數點數。")
    game = "推" if t["mode"] == "tile" else "牛"
    limit = games.TOTAL[game] // games.HAND_SIZE[game] - 1
    if u not in t["bets"] and len(t["bets"]) >= limit:
        raise MoveError("這桌已額滿。")
    t["bets"][u] = ["player", v]  # Keep the format of active tables.


def move(r, u, data, practice=False, now=None):
    now = time.time() if now is None else now
    expire(r, now)
    t = table(r)
    op = data.get("op")
    if op == "state":
        return
    if data.get("id") != t["id"] or data.get("round") != t["round"]:
        raise MoveError("牌桌已更新，請確認最新一局。")
    if op == "roll":
        if t.get("mode") not in (None, "dice"):
            raise MoveError("請先結束這桌。")
        t.update(
            roll=secrets.randbelow(6) + 1,
            roller=name(r, u),
            round=t["round"] + 1,
            until=now + IDLE,
        )
        return
    if op == "open":
        mode = data.get("mode")
        if mode not in ("tile", "niu"):
            raise MoveError("請選擇妞妞或推筒子。")
        if t.get("owner"):
            raise MoveError("這桌已有人坐莊，請重新整理。")
        if r.get("game") and r["game"]["mode"] == ("推" if mode == "tile" else "牛"):
            raise MoveError("聊天室正使用這副牌，請先在聊天室下莊。")
        if practice:
            r["names"][BOT] = "電腦莊家"
        t.update(
            owner=BOT if practice else u,
            mode=mode,
            until=now + IDLE,
            id=secrets.token_hex(10),
            round=1,
        )
        return
    if not t.get("owner"):
        raise MoveError("請先選一位桌主。")
    if op in ("deal", "next", "close", "lock") and t["owner"] != u and not practice:
        raise MoveError("只有桌主可以操作。")
    if not practice and t.get("finished") and now < t.get("show_until", 0):
        raise MoveError("請稍候，正在顯示全桌結果。")
    if op == "close":
        close(r)
        return
    if op == "next" and t.get("finished"):
        t.update(finished=False, locked=False)
    elif t.get("finished"):
        raise MoveError("已結算，請等下一局。")
    elif op == "lock":
        if not t["bets"]:
            raise MoveError("還沒有人下注。")
        t["locked"] = not t.get("locked")
    elif op == "deal":
        if not practice and not t.get("locked"):
            raise MoveError("請先封盤再開牌。")
        reveal(r, t, practice)
        t["show_until"] = now + 4
    elif op in ("bet", "cancel"):
        if t.get("locked"):
            raise MoveError("已封盤，無法改注。")
        if op == "cancel":
            t["bets"].pop(u, None)
        else:
            bet(t, u, data)
            if practice:
                reveal(r, t, True)
    else:
        raise MoveError("操作已失效。")
    if op in ("next", "deal", "lock") or practice:
        t["until"] = now + IDLE


def view(r, u, practice=False):
    t = table(r)
    host = t.get("owner")
    mode = t.get("mode")
    finished = t.get("finished", False)
    last = t.get("last", {}) if finished else {}
    bets = last.get("bets", t["bets"])
    changes = last.get("changes", {})
    game = {"tile": "推", "niu": "牛"}.get(mode)
    stack = r.get("idle_decks", {}).get(game, {})
    size = games.TOTAL.get(game, 0)
    seats = []
    for uid in dict.fromkeys([host, *bets, *t["net"]]):
        if not uid:
            continue
        seats.append(
            {
                "name": name(r, uid),
                "me": uid == u,
                "host": uid == host,
                "bet": bets.get(uid),
                "delta": changes.get(uid),
                "net": t["net"].get(uid, 0),
            }
        )
    hands = last.get("hands", {})
    if hands:
        order = [uid for uid in hands if uid != host]
        if u in order:
            order.remove(u)
            order.insert(0, u)
        visible = [hands[uid] for uid in [*order, host]]
    else:
        visible = []
    return {
        "id": t["id"],
        "mode": mode,
        "round": t["round"],
        "number": last.get("round", t["round"]),
        "banker": name(r, host) if host else None,
        "host": u == host,
        "practice": practice,
        "me": name(r, u),
        "sound": r["sound"],
        "locked": t.get("locked", False),
        "finished": finished,
        "waitUntil": t.get("show_until", 0) if finished and not practice else 0,
        "bets": len(bets),
        "stake": sum(v for _, v in bets.values()),
        "mine": bets.get(u),
        "seats": seats,
        "hands": visible,
        "title": last.get("title"),
        "delta": changes.get(u),
        "pack": stack.get("pack", 1),
        "left": len(stack["cards"]) if stack else size,
        "size": size,
        "roll": t.get("roll"),
        "roller": t.get("roller"),
        "until": t.get("until"),
    }
