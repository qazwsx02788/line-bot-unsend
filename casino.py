"""One points-only web table per group. All moves run inside Store.mutate."""

import secrets
import time

import animation
import games
import ledger

MODES = {"baccarat": "百家樂", "niu": "妞妞", "tile": "推筒子", "dice": "骰子"}
SIDES = {"player": "閒", "banker": "莊", "tie": "和"}
BOT = "practice-house"
IDLE = 900


class MoveError(ValueError):
    pass


def total(cards):
    return sum(min(10, c[0]) for c in cards) % 10


def banker_draws(value, third):
    if third is None:
        return value < 6
    return (
        value < 3
        or value == 3
        and third != 8
        or value == 4
        and 2 <= third <= 7
        or value == 5
        and 4 <= third <= 7
        or value == 6
        and third in (6, 7)
    )


def baccarat(take):
    p, b = [take()], [take()]
    p.append(take())
    b.append(take())
    if max(total(p), total(b)) < 8:
        third = None
        if total(p) < 6:
            p.append(take())
            third = total(p[-1:])
        if banker_draws(total(b), third):
            b.append(take())
    side = (
        "player" if total(p) > total(b) else "banker" if total(b) > total(p) else "tie"
    )
    return side, p, b


DECKS = 8
SIZE = 52 * DECKS
CUT = 14


def ready_shoe(r):
    prev = r.get("shoe", {})
    if prev and not prev.get("ended"):
        return prev
    cards = games.deck("牛") * DECKS
    games.RNG.shuffle(cards)
    first = cards.pop()
    burn = min(10, first[0])
    del cards[-burn:]
    r["shoe"] = {
        "cards": cards,
        "pack": prev.get("pack", 0) + 1,
        "burn": burn + 1,
        "first": animation.encode_faces([first], "牛"),
        "history": [],
    }
    return r["shoe"]


def shoe(room):
    stack = ready_shoe(room)
    cards = stack["cards"]
    # When the marker is first up, this is the last hand. If it appears
    # while dealing, finish that hand and allow exactly one final hand.
    last = len(cards) <= CUT
    result = baccarat(cards.pop)
    stack["ended"] = last
    stack["history"].append(result[0])
    return result


RATES = {"player": 100, "banker": 95, "tie": 800}


def payout(side, winner, amount):
    if side == winner:
        return ledger.points(amount * RATES[side])
    return 0 if winner == "tie" else -amount


def table(r):
    return r.setdefault(
        "club",
        {"id": secrets.token_hex(10), "round": 1, "bets": {}, "net": {}, "history": []},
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
    if mode == "baccarat":
        winner, p, b = shoe(r)
        result.update(
            winner=winner,
            title=SIDES[winner] + ("局" if winner == "tie" else "贏"),
            hands={
                "player": hand("牛", "閒", p, total(p)),
                "banker": hand("牛", "莊", b, total(b)),
            },
        )
        changes = {u: payout(side, winner, v) for u, (side, v) in bets.items()}
        result["fees"] = {
            u: ledger.points(v * (100 - RATES[side]))
            for u, (side, v) in bets.items()
            if side == winner and RATES[side] < 100
        }
        result["fees"][host] = ledger.points(
            sum(ledger.cents(v) for v in result["fees"].values())
        )
    else:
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
    side, v = data.get("side"), data.get("amount")
    if u == t["owner"]:
        raise MoveError("桌主負責跟所有玩家結算，不能下注。")
    if type(v) is not int or not 1 <= v <= 999999:
        raise MoveError("請選擇 1 到 999999 的整數點數。")
    if t["mode"] == "baccarat":
        if not isinstance(side, str) or side not in SIDES:
            raise MoveError("請選閒、莊或和。")
    else:
        side = "player"
    limit = {"baccarat": 40, "niu": 9, "tile": 19}[t["mode"]]
    if u not in t["bets"] and len(t["bets"]) >= limit:
        raise MoveError("這桌已額滿。")
    t["bets"][u] = [side, v]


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
        if mode not in ("baccarat", "tile", "niu") or t.get("owner"):
            raise MoveError("這桌已有人坐莊，請重新整理。")
        if (
            mode in ("tile", "niu")
            and r.get("game")
            and r["game"]["mode"] == ("推" if mode == "tile" else "牛")
        ):
            raise MoveError("聊天室正使用這副牌，請先在聊天室下莊。")
        if practice:
            r["names"][BOT] = "電腦莊家"
        if mode == "baccarat":
            ready_shoe(r)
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
        if t["mode"] == "baccarat":
            ready_shoe(r)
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
    stack = r.get("idle_decks", {}).get(game, {}) if game else r.get("shoe", {})
    size = 40 if game == "推" else 52 if game else SIZE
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
                "fee": last.get("fees", {}).get(uid, 0),
            }
        )
    hands = last.get("hands", {})
    if mode == "baccarat":
        visible = list(hands.values())
    elif hands:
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
        "rates": RATES,
        "fee": last.get("fees", {}).get(u, 0),
        "locked": t.get("locked", False),
        "finished": finished,
        "history": stack.get("history", []),
        "burn": stack.get("burn", 0),
        "first": stack.get("first"),
        "lastHand": bool(not game and stack and len(stack["cards"]) <= CUT),
        "ended": stack.get("ended", False),
        "waitUntil": t.get("show_until", 0) if finished and not practice else 0,
        "bets": len(bets),
        "stake": sum(v for _, v in bets.values()),
        "mine": bets.get(u),
        "seats": seats,
        "hands": visible,
        "winner": last.get("winner"),
        "title": last.get("title"),
        "delta": changes.get(u),
        "pack": stack.get("pack", 1),
        "left": len(stack["cards"]) if stack else size,
        "size": size,
        "roll": t.get("roll"),
        "roller": t.get("roller"),
        "until": t.get("until"),
    }
