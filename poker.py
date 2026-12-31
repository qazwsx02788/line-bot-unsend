"""No-limit Hold'em. All private cards, actions and payouts stay server-side."""

import itertools
import secrets
from collections import Counter

import ledger
import table_chat

RANKS = "23456789TJQKA"
TITLES = ("高牌", "一對", "兩對", "三條", "順子", "同花", "葫蘆", "四條", "同花順")
STREETS = ("翻牌前", "翻牌", "轉牌", "河牌")
TURN = 30
LIMIT = 9


class MoveError(ValueError):
    pass


def five(cards):
    ranks = sorted((RANKS.index(c[1]) + 2 for c in cards), reverse=True)
    groups = sorted(
        ((count, rank) for rank, count in Counter(ranks).items()), reverse=True
    )
    freq, high = groups[0]
    flush = len({c[0] for c in cards}) == 1
    straight = 0
    if len(groups) == 5:
        if ranks[0] - ranks[-1] == 4:
            straight = ranks[0]
        elif ranks == [14, 5, 4, 3, 2]:
            straight = 5
    if straight and flush:
        return (8, straight)
    if freq == 4:
        return (7, high, groups[1][1])
    if freq == 3 and groups[1][0] == 2:
        return (6, high, groups[1][1])
    if flush:
        return (5, *ranks)
    if straight:
        return (4, straight)
    kind = (
        3
        if freq == 3
        else 2
        if freq == 2 and groups[1][0] == 2
        else 1
        if freq == 2
        else 0
    )
    return (kind, *(rank for _, rank in groups))


def rank(cards):
    return max(five(hand) for hand in itertools.combinations(cards, 5))


def clockwise(order, after):
    i = order.index(after) + 1
    return order[i:] + order[:i]


def setup(t, r, u, data, practice):
    buy, small, big = (
        data.get(k, d) for k, d in [("buy", 1000), ("small", 5), ("big", 10)]
    )
    if (
        any(type(n) is not int for n in (buy, small, big))
        or not 1 <= small < big <= buy <= 999999
    ):
        raise MoveError("請用整數，1 ≤ 小盲 < 大盲 ≤ 帶入金額 ≤ 999999。")
    order = [u]
    if practice:
        for i, name in enumerate(("小晴", "阿豪", "阿樂", "安琪")):
            uid = f"cpu-{i}"
            order.append(uid)
            r["names"][uid] = name
    t.update(
        mode="poker",
        owner=u,
        round=1,
        net={},
        finished=False,
        poker={
            "buy": buy,
            "small": small,
            "big": big,
            "order": order,
            "stack": dict.fromkeys(order, buy),
            "seq": 0,
            "ready": [],
        },
    )


def active(t):
    return bool(t.get("poker", {}).get("hand")) and not t.get("finished")


def pay(p, u, amount):
    h = p["hand"]
    amount = min(amount, p["stack"][u])
    p["stack"][u] -= amount
    h["bet"][u] += amount
    h["total"][u] += amount


def start(t, practice):
    p = t["poker"]
    if practice:
        for uid in p["order"]:
            if uid != "me" and not p["stack"][uid]:
                p["stack"][uid] = p["buy"]
    order = [
        uid
        for uid in p["order"]
        if p["stack"][uid] and (practice or uid == t["owner"] or uid in p["ready"])
    ]
    if len(order) < 2 or (practice and "me" not in order):
        raise MoveError("至少兩人有籌碼才能發牌，籌碼用完可重新帶入。")
    old = p.get("hand")
    if old:
        # The old button may have left or run out of chips.
        d = next((x for x in clockwise(old["order"], old["d"]) if x in order), order[0])
        if len(order) == 2 and old["bb"] in order:
            # When the table shrinks, avoid charging the same big blind twice.
            d = old["bb"]
    else:
        d = secrets.choice(order)
    ring = clockwise(order, d)
    small, big = (d, ring[0]) if len(order) == 2 else ring[:2]
    deck = [s + v for s in "shdc" for v in RANKS]
    secrets.SystemRandom().shuffle(deck)
    cards = {x: [] for x in order}
    for _ in range(2):
        for x in ring:
            cards[x].append(deck.pop())
    p["hand"] = {
        "order": order,
        "d": d,
        "sb": small,
        "bb": big,
        "cards": cards,
        "deck": deck,
        "board": [],
        "street": 0,
        "folded": [],
        "total": dict.fromkeys(order, 0),
        "bet": dict.fromkeys(order, 0),
        "acted": {},
        "high": p["big"],
        "inc": p["big"],
        "labels": {small: "小盲", big: "大盲"},
        "events": [],
    }
    t.update(finished=False, locked=True)
    p["ready"] = []
    pay(p, small, p["small"])
    pay(p, big, p["big"])
    p["seq"] += 1
    advance(p, big)


def advance(p, last):
    h = p["hand"]
    live = [x for x in h["order"] if x not in h["folded"]]
    movable = [x for x in live if p["stack"][x]]
    h["turn"] = None
    if len(live) == 1:
        return
    while True:
        if len(movable) == 1:
            # Nobody can contest an extra bet. Only outstanding calls matter.
            h["high"] = max(h["bet"][x] for x in live)
        for x in clockwise(h["order"], last):
            if x in movable and (
                h["bet"][x] < h["high"] or (len(movable) > 1 and x not in h["acted"])
            ):
                h["turn"] = x
                return
        if h["street"] == 3:
            return
        h["deck"].pop()  # burn
        for _ in range(3 if not h["street"] else 1):
            h["board"].append(h["deck"].pop())
        h.update(
            street=h["street"] + 1,
            high=0,
            inc=p["big"],
            acted={},
            bet=dict.fromkeys(h["order"], 0),
        )
        h["labels"] = {x: "棄牌" for x in h["folded"]}
        last = h["d"]


def options(p):
    h = p["hand"]
    u = h["turn"]
    cost = h["high"] - h["bet"][u]
    cap = h["bet"][u] + p["stack"][u]
    reopened = u not in h["acted"] or h["high"] - h["acted"][u] >= h["inc"]
    other = any(x != u and x not in h["folded"] and p["stack"][x] for x in h["order"])
    return {
        "call": min(cost, p["stack"][u]),
        "canRaise": bool(reopened and other and cap > h["high"]),
        "minimum": h["high"] + h["inc"],
        "maximum": cap,
    }


def act(p, op, target=None, auto=False):
    h = p["hand"]
    u = h["turn"]
    opt = options(p)
    cost = opt["call"]
    if op == "allin":
        target = opt["maximum"]
        op = "call" if target <= h["high"] else "raise"
    if op == "fold":
        h["folded"].append(u)
        label = "棄牌"
    elif op == "check" and not cost:
        label = "過牌"
    elif op == "call" and cost:
        pay(p, u, cost)
        label = "跟注"
    elif op == "raise":
        if (
            not opt["canRaise"]
            or type(target) is not int
            or not min(opt["minimum"], opt["maximum"]) <= target <= opt["maximum"]
        ):
            raise MoveError("加注金額不符，請確認最低加注額或選擇全押。")
        label = "加注" if h["high"] else "下注"
        pay(p, u, target - h["bet"][u])
        h["inc"] = max(h["inc"], target - h["high"])
        h["high"] = target
    else:
        raise MoveError("請依目前的下注金額選擇操作。")
    if not p["stack"][u]:
        label = "全押"
    h["acted"][u] = h["high"]
    h["labels"][u] = ("逾時" if auto else "") + label
    p["seq"] += 1
    h["events"].append([h["street"], u, h["labels"][u], h["bet"][u]])
    h["events"] = h["events"][-12:]
    advance(p, u)


def bot_choice(cards, board, opt, high, big):
    """Only the acting player's two cards and public betting information."""
    strong = cards[0][1] == cards[1][1] or all(c[1] in "TJQKA" for c in cards)
    if board:
        strong = rank(cards + board)[0] >= 2
    roll = secrets.randbelow(100)
    if opt["canRaise"] and high < big * 5 and roll < (32 if strong else 7):
        return "raise", min(opt["maximum"], opt["minimum"] + big)
    if not opt["call"]:
        return "check", None
    if not strong and roll < (72 if opt["call"] > big * 4 else 24):
        return "fold", None
    return "call", None


def distribute(h):
    """Layers of matched chips, with odd units left of the button."""
    order = clockwise(h["order"], h["d"])
    live = [x for x in order if x not in h["folded"]]
    scores = (
        {x: rank(h["cards"][x] + h["board"]) for x in live} if len(live) > 1 else {}
    )
    pots = []
    paid = dict.fromkeys(order, 0)
    total = h["total"]
    cap = sorted(total.values())[-2]
    last = 0
    # Dead chips count towards a pot but never create another split or odd chip.
    levels = {min(cap, total[x]) for x in live} | {cap}
    for level in sorted(levels - {0}):
        size = sum(max(0, min(level, v) - last) for v in total.values())
        last = level
        eligible = [x for x in live if total[x] >= level] or live
        best = max(scores.get(x, ()) for x in eligible)
        winners = [x for x in eligible if scores.get(x, ()) == best]
        each, odd = divmod(size, len(winners))
        for i, x in enumerate(winners):
            paid[x] += each + int(i < odd)
        pots.append([size, winners, False])
    for x, v in total.items():
        if v > cap:
            paid[x] += v - cap
            pots.append([v - cap, [x], True])
    return paid, pots, scores


def settle(r, t, practice):
    p = t["poker"]
    h = p["hand"]
    paid, pots, scores = distribute(h)
    delta = {}
    for x, v in paid.items():
        p["stack"][x] += v
        delta[x] = v - h["total"][x]
        t["net"][x] = t["net"].get(x, 0) + delta[x]
    if not practice:
        # Match only this hand's net losers to net winners. No house account.
        due = {x: v for x, v in delta.items() if v > 0}
        for x, change in delta.items():
            if change >= 0:
                continue
            for winner, v in due.items():
                amount = min(v, -change)
                if amount:
                    ledger.add(r, x, winner, amount, f"網頁德州撲克 第{t['round']}手")
                    due[winner] -= amount
                    change += amount
    h.update(
        pots=pots,
        delta=delta,
        ratings={
            x: ("皇家同花順" if score == (8, 14) else TITLES[score[0]])
            for x, score in scores.items()
        },
    )
    t.update(finished=True, round=t["round"] + 1, locked=False)
    h["deadline"] = None


def progress(r, t, practice, now, force=False):
    p = t["poker"]
    h = p["hand"]
    while h["turn"]:
        if practice and h["turn"] != "me":
            action, amount = bot_choice(
                h["cards"][h["turn"]][:], h["board"][:], options(p), h["high"], p["big"]
            )
            act(p, action, amount)
        elif force or (
            not practice and h.get("deadline") and h["deadline"] <= now * 1000
        ):
            act(p, "fold" if options(p)["call"] else "check", auto=True)
            if h.get("deadline"):
                h["deadline"] += TURN * 1000
        else:
            if not practice and not h.get("deadline"):
                h["deadline"] = round((now + TURN) * 1000)
            return
    settle(r, t, practice)


def leave(t, u):
    p = t["poker"]
    if u in p["ready"]:
        p["ready"].remove(u)
    if u in p["order"]:
        p["order"].remove(u)
    if t["owner"] == u and p["order"]:
        t["owner"] = p["order"][0]


def move(r, t, u, data, practice, now):
    p = t["poker"]
    op = data["op"]
    if active(t):
        h = p["hand"]
        if h["turn"] != u:
            raise MoveError("牌局進行中，請等待你的回合。")
        if type(data.get("seq")) is not int or data["seq"] != p["seq"]:
            raise MoveError("下注狀況已更新，請重新確認。")
        act(p, op, data.get("amount"))
        h["deadline"] = None
        progress(r, t, practice, now)
    elif op == "join":
        if u in p["order"] or len(p["order"]) >= LIMIT:
            raise MoveError("已在桌內或座位已滿。")
        p["order"].append(u)
        p["ready"].append(u)
        if not p["stack"].get(u):
            p["stack"][u] = p["buy"]
    elif op == "leave" and u in p["order"] and u != t["owner"]:
        leave(t, u)
    elif op == "rebuy" and u in p["order"] and not p["stack"][u]:
        p["stack"][u] = p["buy"]
        if u != t["owner"]:
            p["ready"].append(u)
    elif op == "ready" and u in p["order"] and p["stack"][u] and u not in p["ready"]:
        p["ready"].append(u)
    elif op == "start" and t["owner"] == u:
        start(t, practice)
        progress(r, t, practice, now)
    else:
        raise MoveError("請確認座位，只有桌主可以發牌。")


def view(r, t, u, practice, visitors):
    p = t["poker"]
    h = p.get("hand", {})
    done = t["finished"]
    playing = active(t)
    actor = h.get("turn")
    names = r["names"]

    def name(x):
        return names.get(x) or "玩家"

    seats = []
    for x in dict.fromkeys([*p["order"], *t["net"]]):
        amount = h.get("total", {}).get(x, 0)
        seated = x in p["order"]
        in_hand = x in h.get("order", [])
        show = x == u or done and x in h["ratings"]
        roles = [
            s
            for key, s in (("d", "D"), ("sb", "小盲"), ("bb", "大盲"))
            if h.get(key) == x
        ]
        seats.append(
            {
                "name": name(x),
                "speaker": table_chat.speaker(t["id"], x),
                "me": x == u,
                "photo": visitors.get(x) if seated else None,
                "seated": seated,
                "host": x == t["owner"],
                "stack": p["stack"][x],
                "role": " · ".join(roles),
                "acting": actor == x,
                "ready": practice or x in p["ready"] or x == t["owner"],
                "folded": x in h.get("folded", []),
                "inHand": in_hand,
                "cards": h["cards"][x] if in_hand and show else [],
                "score": h.get("ratings", {}).get(x),
                "action": h.get("labels", {}).get(x, ""),
                "allIn": in_hand and playing and p["stack"][x] == 0,
                "streetBet": h.get("bet", {}).get(x, 0),
                "bet": ["player", amount] if amount else None,
                "delta": h.get("delta", {}).get(x),
                "net": t["net"].get(x, 0),
            }
        )
    pots = [
        {"amount": v, "winners": [name(x) for x in winners], "refund": refund}
        for v, winners, refund in h.get("pots", [])
    ]
    events = [
        [STREETS[n], name(x), label, amount]
        for n, x, label, amount in h.get("events", [])
    ]
    return {
        "id": t["id"],
        "mode": "poker",
        "round": t["round"],
        "number": t["round"] - int(done),
        "banker": name(t["owner"]),
        "host": u == t["owner"],
        "practice": practice,
        "me": name(u),
        "sound": r["sound"],
        "finished": done,
        "locked": playing,
        "seats": seats,
        "stake": sum(h.get("total", {}).values()),
        "hands": [],
        "private": [],
        "deal": None,
        "deadline": h.get("deadline"),
        "left": len(h["deck"]) if h else 52,
        "size": 52,
        "poker": {
            "board": h.get("board", []),
            "pots": pots,
            "events": events,
            "seq": p["seq"],
            "street": STREETS[h["street"]] if h else "等待入座",
            "actor": name(actor) if actor else None,
            "options": options(p) if actor == u else None,
            "buy": p["buy"],
            "small": p["small"],
            "big": p["big"],
            "high": h.get("high", 0),
        },
    }
