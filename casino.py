"""One web table per group. All moves run inside Store.mutate."""

import itertools
import secrets
import time

import animation
import games
import ledger
import poker
import table_chat
import tenhalf

MODES = {"niu": "妞妞", "tile": "推筒子", "half": "十點半", "poker": "德州撲克"}
PACKS = {"niu": "牛", "tile": "推", "half": "半"}
BOT = "practice-house"
IDLE = 900


MoveError = poker.MoveError


def table(r):
    return r.setdefault(
        "club",
        {"id": secrets.token_hex(10), "round": 1, "bets": {}, "net": {}},
    )


def close(r, practice=False):
    t = r.get("club", {})
    if poker.active(t) and not practice:
        poker.progress(r, t, False, time.time(), force=True)
    if t.get("pending") and not practice:
        # Leaving a group after seeing a bad hand cannot erase the round.
        settle(r, t, False, time.time())
    r.pop("club", None)


def remove_user(r, uid):
    t = r.get("club")
    if t:
        if t.get("poker"):
            poker.leave(t, uid)
            if not t["poker"]["order"]:
                close(r)
            return
        if t.get("owner") == uid:
            close(r)
        elif not t.get("pending"):
            t["bets"].pop(uid, None)


def due(t, now):
    if poker.active(t):
        deadline = t["poker"]["hand"].get("deadline")
        return bool(deadline and now * 1000 >= deadline)
    deadline = t.get("pending", {}).get("deadline")
    return bool(deadline and now * 1000 >= deadline)


def expire(r, now):
    t = r.get("club", {})
    if poker.active(t):
        if due(t, now):
            poker.progress(r, t, False, now)
    elif due(t, now) and (t["mode"] != "half" or tenhalf.expire_turns(r, t, now)):
        settle(r, t, False, now)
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


def combinations(cards):
    values = [min(n, 10) for n, _ in cards]
    return [
        list(pick)
        for pick in itertools.combinations(range(5), 3)
        if sum(values[i] for i in pick) % 10 == 0
    ]


def arrange(cards, pick):
    return [cards[i] for i in [*pick, *(j for j in range(5) if j not in pick)]]


def confirm(r, t, uid, pick, practice, now):
    pending = t["pending"]
    if uid not in pending["cards"] or uid in pending["ready"]:
        raise MoveError("本局沒有等待你確認的手牌。")
    if (
        not isinstance(pick, list)
        or len(pick) not in (0, 3)
        or not all(type(i) is int for i in pick)
    ):
        raise MoveError("請選三張牌，或確認無牛。")
    choices = combinations(pending["cards"][uid])
    if sorted(pick) not in (choices or [[]]):
        raise MoveError(
            "還有組合可以湊牛，請再試試。"
            if not pick
            else "這三張湊不成牛，請重新選牌。"
        )
    pending["ready"][uid] = pick
    if len(pending["ready"]) == len(pending["cards"]):
        settle(r, t, practice, now)


def deal(r, t, practice, now):
    host = t["owner"]
    mode = t["mode"]
    bets = t["bets"]
    if not bets:
        raise MoveError("等玩家下注後再開牌。")
    if mode == "half":
        tenhalf.start(r, t, practice, now)
        return
    game = PACKS[mode]
    if r.get("game") and r["game"]["mode"] == game:
        raise MoveError("聊天室正在用這副牌，請先在聊天室下莊。")
    pack = games.new(game, host, r)
    n = games.HAND_SIZE[game]
    cards = games.draw(pack, (len(bets) + 1) * n)
    games.save_deck(r, pack)
    order = [*bets, host] if mode == "niu" else [host, *bets]
    groups = {
        u: cards[i :: len(order)] if mode == "niu" else cards[i * n : (i + 1) * n]
        for i, u in enumerate(order)
    }
    pending = t["pending"] = {
        "cards": groups,
        "note": pack.get("shuffle_note", ""),
        "ready": {},
    }
    if mode == "tile":
        settle(r, t, practice, now)
        return
    start = round(now * 1000) + (250 if practice else 2000)
    duration = 1400 + len(order) * 160
    pending.update(
        deal={"start": start, "duration": duration},
        deadline=None if practice else start + duration + 30000,
    )
    t["locked"] = True
    if practice:
        for u in order:
            if u != "me":
                pending["ready"][u] = next(iter(combinations(groups[u])), [])


def settle(r, t, practice, now):
    pending = t.pop("pending")
    host, mode, bets = t["owner"], t["mode"], t["bets"]
    game = PACKS[mode]
    result = {
        "round": t["round"],
        "hands": {},
        "title": "本局結算",
        "note": pending["note"],
    }
    changes = {}
    for u in [host, *bets]:
        group = pending["cards"][u]
        if mode == "niu":
            pick = pending["ready"].get(u)
            if pick is None:
                pick = next(iter(combinations(group)), [])
            group = arrange(group, pick)
        score, desc, mult = (
            tenhalf.score(group) if mode == "half" else games.score(game, group)
        )
        result["hands"][u] = hand(game, name(r, u), group, desc)
        if u == host:
            bank, k = score, mult
        elif mode == "half":
            # Player bust loses one stake even when the banker busts too.
            factor = -1 if score < 0 else mult if score > bank else -k
            changes[u] = bets[u][1] * factor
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
    # Settle only once. Reconnecting clients resume the same reveal timeline.
    count = len(changes)
    step = 1250 if count <= 6 else 950 if count <= 10 else 780
    start = round(now * 1000) + (350 if practice else 2150)
    result["reveal"] = {"start": start, "step": step}
    t["show_until"] = (start + count * step) / 1000 + (0 if practice else 2)
    t.update(last=result, round=t["round"] + 1, bets={}, finished=True)


def capacity(mode):
    if mode == "poker":
        return poker.LIMIT
    game = PACKS[mode]
    return games.TOTAL[game] // games.HAND_SIZE[game]


def demo_bets(r, t):
    for i, (label, amount) in enumerate([("阿樂", 50), ("小晴", 100), ("阿豪", 500)]):
        uid = f"practice-{i}"
        r["names"][uid] = label
        bet(t, uid, {"amount": amount})


def bet(t, u, data):
    v = data.get("amount")
    if u == t["owner"]:
        raise MoveError("桌主負責跟所有玩家結算，不能下注。")
    if type(v) is not int or not 1 <= v <= 999999:
        raise MoveError("請輸入 1 到 999999 元的整數金額。")
    limit = capacity(t["mode"]) - 1
    if u not in t["bets"] and len(t["bets"]) >= limit:
        raise MoveError("這桌已額滿。")
    t["bets"][u] = ["player", v]  # Keep the format of active tables.


def move(r, u, data, practice=False, now=None):
    now = time.time() if now is None else now
    if not practice:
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
        if not isinstance(mode, str) or mode not in MODES:
            raise MoveError("請選擇有效的牌桌遊戲。")
        if t.get("owner"):
            raise MoveError("這桌已有人坐莊，請重新整理。")
        if mode == "poker":
            poker.setup(t, r, u, data, practice)
            t.update(until=now + IDLE, id=secrets.token_hex(10))
            return
        if r.get("game") and r["game"]["mode"] == PACKS[mode]:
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
        if practice:
            demo_bets(r, t)
        return
    if not t.get("owner"):
        raise MoveError("請先選一位桌主。")
    if op in ("deal", "next", "close", "lock") and t["owner"] != u and not practice:
        raise MoveError("只有桌主可以操作。")
    if t.get("poker"):
        if op == "close":
            if poker.active(t) and not practice:
                raise MoveError("這手牌結算後才能結束牌桌。")
            close(r, practice)
        else:
            poker.move(r, t, u, data, practice, now)
            t["until"] = now + IDLE
        return
    if t.get("pending"):
        if t["mode"] == "half" and op in ("hit", "stand"):
            p = t["pending"]
            if tenhalf.current(t) != u:
                raise MoveError("還沒輪到你，請等桌面提示。")
            if type(data.get("seq")) is not int or data["seq"] != p["seq"]:
                raise MoveError("手牌已更新，請確認最新一張。")
            tenhalf.step(r, t, op == "hit")
            if practice:
                tenhalf.play_bots(r, t)
            else:
                p["deadline"] = round(now * 1000) + tenhalf.TURN_MS
            if tenhalf.current(t) is None:
                settle(r, t, practice, now)
            t["until"] = now + IDLE
            return
        if op == "confirm" and t["mode"] == "niu":
            confirm(r, t, u, data.get("pick"), practice, now)
            return
        if not (practice and op == "close"):
            raise MoveError("本局已發牌，請等大家完成操作。")
    if not practice and t.get("finished") and now < t.get("show_until", 0):
        raise MoveError("請稍候，正在顯示全桌結果。")
    if op == "close":
        close(r, practice)
        return
    if op == "next" and t.get("finished"):
        t.update(finished=False, locked=False)
        if practice:
            demo_bets(r, t)
    elif t.get("finished"):
        raise MoveError("已結算，請等下一局。")
    elif op == "lock":
        if not t["bets"]:
            raise MoveError("還沒有人下注。")
        t["locked"] = not t.get("locked")
    elif op == "deal":
        if not practice and not t.get("locked"):
            raise MoveError("請先封盤再開牌。")
        deal(r, t, practice, now)
    elif op in ("bet", "cancel"):
        if t.get("locked"):
            raise MoveError("已封盤，無法改注。")
        if op == "cancel":
            t["bets"].pop(u, None)
        else:
            bet(t, u, data)
            if practice:
                deal(r, t, True, now)
    else:
        raise MoveError("操作已失效。")
    if op in ("next", "deal", "lock") or practice:
        t["until"] = now + IDLE


def view(r, u, practice=False, visitors=None):
    t = table(r)
    if t.get("poker"):
        return poker.view(r, t, u, practice, visitors or {})
    host = t.get("owner")
    mode = t.get("mode")
    finished = t.get("finished", False)
    last = t.get("last", {}) if finished else {}
    pending = t.get("pending", {})
    ready = pending.get("ready", {})
    private = pending.get("cards", {}).get(u)
    bets = last.get("bets", t["bets"])
    changes = last.get("changes", {})
    game = PACKS.get(mode)
    half = mode == "half" and bool(pending)
    stack = r.get("idle_decks", {}).get(game, {})
    size = games.TOTAL.get(game, 0)
    visitors = visitors or {}
    ring = [host, *bets] if host else []
    if not finished and not t.get("locked"):
        limit = capacity(mode) if host else 10
        for uid in [*visitors, u]:
            if uid not in ring and len(ring) < limit:
                ring.append(uid)
    # Turn indices link hands to seats without revealing IDs or relying on names.
    hands = last.get("hands", {})
    sequence = [*bets, host] if hands or pending else []
    seats = []
    for uid in dict.fromkeys([*ring, *t["net"]]):
        seats.append(
            {
                "name": name(r, uid),
                "me": uid == u,
                "speaker": table_chat.speaker(t["id"], uid),
                "host": uid == host,
                "photo": visitors.get(uid) if uid in ring else None,
                "seated": uid in ring,
                "ready": uid in ready,
                "turn": sequence.index(uid) if uid in sequence else None,
                "up": hand("半", "", pending["cards"][uid][1:], "")["cards"]
                if half and uid in ring
                else [],
                "bet": bets.get(uid),
                "delta": changes.get(uid),
                "net": t["net"].get(uid, 0),
            }
        )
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
        "hands": [hands[uid] for uid in sequence] if hands else [],
        "deal": pending.get("deal"),
        "deadline": pending.get("deadline"),
        "half": {
            "active": pending["active"],
            "seq": pending["seq"],
            "myTurn": tenhalf.current(t) == u,
            "score": tenhalf.score(private)[1] if private else None,
        }
        if half
        else None,
        "private": hand("牛", "", private, "")["cards"] if private else [],
        "pick": ready.get(u),
        "reveal": last.get("reveal"),
        "title": last.get("title"),
        "delta": changes.get(u),
        "pack": stack.get("pack", 1),
        "left": len(stack["cards"]) if stack else size,
        "size": size,
        "roll": t.get("roll"),
        "roller": t.get("roller"),
        "until": t.get("until"),
    }
