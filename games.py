import itertools
import re
import secrets
import time

import ledger
from views import JADE, RED, audio, dice, hand, label, mentions, panel, text


def deck(mode):
    cards = (
        [1, 2, 3, 4, 5, 6, 7, 8, 9, 0.5] * 4
        if mode == "推"
        else [[n, s] for s in "♠♥♦♣" for n in range(1, 14)]
    )
    secrets.SystemRandom().shuffle(cards)
    return cards


def score(mode, cards):
    if mode == "推":
        a, b = cards
        if a == b:
            return (1000, "白板對", 1) if a == 0.5 else (100 + a, f"{a} 筒對", 1)
        v = (a + b) % 10
        return v, f"{v:g} 點" if v else "癟十", 1
    values = [min(n, 10) for n, s in cards]
    if not any(sum(c) % 10 == 0 for c in itertools.combinations(values, 3)):
        return 0, "無牛", 1
    v = sum(values) % 10 or 10
    mult = 3 if v == 10 else 2 if v >= 8 else 1
    return v, ("牛牛" if v == 10 else f"牛 {v}") + f"  ×{mult}", mult


def tag(g):
    return g["id"] + "." + str(g["round"])


def cname(g):
    return "推筒子" if g["mode"] == "推" else "妞妞"


def title(g):
    return cname(g) + f"    /    第 {g['round']} 局"


def new(mode, u):
    return {
        "id": secrets.token_hex(5),
        "mode": mode,
        "owner": u,
        "round": 1,
        "players": {},
        "locked": False,
        "cards": deck(mode),
        "results": {},
        "net": {},
        "deadline": 0,
        "warned": False,
    }


def board(r, note=""):
    g = r["game"]
    if not g:
        return panel(
            "聚樂所    /    開桌",
            "想玩哪一種？",
            ["一人當莊，其他人按下注。按「開牌」就能翻自己的牌。"],
            [("玩推筒子", "玩推"), ("玩妞妞", "玩牛"), ("回選單", "選單")],
        )
    open_now = bool(g["deadline"])
    status = "開牌中" if open_now else "已封盤" if g["locked"] else "等待下注"
    body = [label("莊家   " + ledger.display(r, g["owner"]), "md", JADE, True)]
    if note:
        body.append(note)
    if g["players"]:
        for u, v in g["players"].items():
            mark = "✓" if u in g["results"] else "·"
            body.append(label(f"{mark}  {ledger.display(r, u)}　{v:,} 點", "sm"))
    else:
        body.append("點下方金額加入，也可以打「押50」。")
    buttons = [("我來開牌", "開牌"), ("看牌桌", "牌桌")]
    if not g["locked"]:
        buttons = [
            ("押 100", "押100"),
            ("押 200", "押200"),
            ("封盤", "封盤"),
            ("開牌", "開牌"),
        ]
    if not open_now:
        buttons.append(("結算下莊", "下莊"))
    else:
        buttons.append(("收牌", "收牌"))
    return panel(title(g), status, body, buttons, tag(g))


def settle(r, timeout=False):
    g = r["game"]
    owner = g["owner"]
    bank, _, mult = g["results"][owner]
    rows = []
    for u, bet in g["players"].items():
        if u not in g["results"]:
            if not timeout:
                raise ValueError("unplayed")
            change = -bet
            detail = "逾時 "
        else:
            v, _, k = g["results"][u]
            change = bet * k if v > bank else -bet * mult if v < bank else 0
            detail = ""
        g["net"][u] = g["net"].get(u, 0) + change
        rows.append(
            label(
                f"{ledger.display(r, u)}　{detail}"
                + (f"{change:+,}" if change else "平手"),
                "sm",
                JADE if change >= 0 else RED,
                True,
            )
        )
    heading = title(g)
    g.update(round=g["round"] + 1, locked=False, results={}, deadline=0, warned=False)
    rows.append("下一局沿用原金額。可以改押、退注，或由莊家下莊入帳。")
    return panel(
        heading,
        "本局結算",
        rows,
        [
            ("繼續開牌", "開牌"),
            ("調整下注", "牌桌"),
            ("結算下莊", "下莊"),
            ("退出下局", "退注"),
        ],
        tag(g),
    )


def finish(r):
    g = r["game"]
    owner = g["owner"]
    rows = [(owner, "莊家 · 總結算")]
    for u, net in g["net"].items():
        if net:
            ledger.add(
                r, owner if net > 0 else u, u if net > 0 else owner, abs(net), cname(g)
            )
        rows.append(
            (
                u,
                "莊家給你 " + f"{net:,}"
                if net > 0
                else f"給莊家 {-net:,}"
                if net < 0
                else "平手",
            )
        )
    r["game"] = None
    if len(rows) == 1:
        return [text("已下莊，這桌沒有需要入帳的紀錄。")]
    rows.append((None, "已寫入公帳，輸入「查帳」查看。"))
    return mentions(rows)


def tick(r, now):
    g = r.get("game")
    if not g or not g["deadline"]:
        return []
    remain = g["deadline"] - now
    if remain <= 0:
        return [settle(r, True)]
    if remain <= 5 and not g["warned"]:
        g["warned"] = True
        missing = len(g["players"]) + 1 - len(g["results"])
        return [
            text(
                f"還有 {missing} 人沒翻牌，剩 {max(1, round(remain))} 秒，請按「開牌」。"
            )
        ]
    return []


def sounds(r, name):
    return [audio(name)] if r["sound"] else []


def run(r, u, cmd, arg, admin=False, now=None):
    now = time.time() if now is None else now
    g = r["game"]
    if cmd == "骰子":
        return [dice(secrets.randbelow(6) + 1), *sounds(r, "dice")]
    if cmd == "推筒子" and not g:
        cards = deck("推")
        return [
            hand(cards[:2], "推", score("推", cards[:2])[1], "甲方"),
            hand(cards[2:4], "推", score("推", cards[2:4])[1], "乙方"),
            *sounds(r, "tile"),
        ]
    if r["kind"] == "user":
        return [
            text(
                "牌桌需要兩人以上，請到開通的群組玩。私訊也能玩「骰子」或「推筒子」單次試牌。"
            )
        ]
    if cmd == "牌桌":
        return [board(r)]
    if cmd == "搶莊":
        if g:
            return [board(r, "這桌還沒結束，請先由原莊家下莊。")]
        mode = {
            "推": "推",
            "推筒子": "推",
            "妞": "牛",
            "牛": "牛",
            "牛牛": "牛",
            "妞妞": "牛",
        }.get(arg)
        if not mode:
            return [board(r)]
        r["game"] = new(mode, u)
        return [board(r)]
    if not g:
        return [board(r)]
    owner = g["owner"]
    host = u == owner or admin
    busy = bool(g["deadline"])
    if cmd in ("下莊", "收牌", "洗牌", "洗乾淨", "封盤", "開放下注") and not host:
        return [text("這個動作請由莊家或管理員操作。")]
    if cmd == "下莊":
        if busy:
            return [text("這局還沒結束，請等倒數結算或用「收牌」。")]
        return finish(r)
    if cmd == "收牌":
        if not busy:
            return [text("莊家還沒開牌，不會扣任何點數。")]
        return [settle(r, True)]
    if cmd in ("洗牌", "洗乾淨"):
        if busy:
            return [text("開牌中不能洗牌。")]
        g["cards"] = deck(g["mode"])
        return [board(r, "已重新洗牌。")]
    if cmd in ("封盤", "開放下注"):
        if busy:
            return [text("本局已在開牌中。")]
        if not g["players"] and cmd == "封盤":
            return [text("還沒有人下注，請先等玩家加入。")]
        g["locked"] = cmd == "封盤"
        return [board(r)]
    if cmd in ("押", "退注"):
        if g["locked"]:
            return [text("這局已封盤，下一局可以改押或退注。")]
        if owner == u:
            return [text("你是莊家，等玩家加入後按「開牌」。")]
        if cmd == "退注":
            g["players"].pop(u, None)
            return [board(r, "已退出本局。")]
        if not arg:
            return [board(r, "請點選金額，或輸入「押50」。")]
        if not re.fullmatch(r"[1-9]\d{0,5}", arg):
            return [text("請輸入 1 到 999999 的整數，例如「押100」。未改動下注。")]
        limit = 19 if g["mode"] == "推" else 9
        if u not in g["players"] and len(g["players"]) >= limit:
            return [text("這桌已額滿，請等其他人退注。")]
        g["players"][u] = int(arg)
        return [board(r, f"{ledger.display(r, u)} 已押 {int(arg):,} 點。")]
    if cmd not in ("開牌", "推筒子", "推", "妞妞"):
        return [board(r)]
    if cmd != "開牌" and g["mode"] != ("牛" if cmd == "妞妞" else "推"):
        return [text("這桌玩" + cname(g) + "，直接打「開牌」即可。")]
    if not g["players"]:
        return [text("還沒有人下注，牌桌保持開放。")]
    if u != owner and u not in g["players"]:
        return [text("你還沒下注。請在開放時打「押100」。")]
    if u in g["results"]:
        return [text("已經翻過牌了，請等其他人。")]
    count = 2 if g["mode"] == "推" else 5
    if not busy:
        if u != owner:
            return [text("請先等莊家開牌，之後有 20 秒可以翻牌。")]
        if len(g["cards"]) < (len(g["players"]) + 1) * count:
            g["cards"] = deck(g["mode"])
        g.update(locked=True, deadline=now + 20)
    cards = [g["cards"].pop() for _ in range(count)]
    result = score(g["mode"], cards)
    g["results"][u] = result
    done = len(g["results"]) == len(g["players"]) + 1
    reply = [
        hand(
            cards,
            g["mode"],
            result[1],
            ledger.display(r, u),
            u == owner,
            "" if done else tag(g),
        )
    ]
    if done:
        reply.append(settle(r))
    elif u == owner:
        reply.append(
            text("莊家已翻牌。玩家請在 20 秒內按「我也開牌」，逾時按原押點數判輸。")
        )
    reply.extend(sounds(r, "tile" if g["mode"] == "推" else "deal"))
    return reply
