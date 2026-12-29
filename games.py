import itertools
import re
import secrets
import time

import ledger
from views import JADE, RED, box, dice, hand, label, mentions, panel, text, trial

TOTAL = {"推": 40, "牛": 52}
HAND_SIZE = {"推": 2, "牛": 5}
RNG = secrets.SystemRandom()


def deck(mode):
    cards = (
        [1, 2, 3, 4, 5, 6, 7, 8, 9, 0.5] * 4
        if mode == "推"
        else [[n, s] for s in "♠♥♦♣" for n in range(1, 14)]
    )
    RNG.shuffle(cards)
    return cards


def resume_deck(r, g):
    """Keep separate physical packs for the two games in each chat."""
    saved = r.get("idle_decks", {}).pop(g["mode"], None)
    if saved is not None:
        g.update(saved)


def save_deck(r, g):
    r.setdefault("idle_decks", {})[g["mode"]] = {
        "cards": g["cards"],
        "pack": g.get("pack", 1),
    }


def draw(g, n):
    """Use every last card. A new pack may not duplicate the tail in this deal."""
    mode = g["mode"]
    if not 0 < n <= TOTAL[mode]:
        raise ValueError("Invalid deal size")
    current = g["cards"]
    g["shuffle_note"] = ""
    g["deal_count"] = n
    if len(current) >= n:
        return [current.pop() for _ in range(n)]
    tail = current[:]
    fresh = deck(mode)
    # Set aside one matching physical copy for each card used from the old pack.
    # These copies remain in the new pack for subsequent rounds.
    reserved = []
    for card in tail:
        reserved.append(fresh.pop(fresh.index(card)))
    RNG.shuffle(fresh)
    batch = tail + [fresh.pop() for _ in range(n - len(tail))]
    fresh.extend(reserved)
    RNG.shuffle(fresh)
    g["cards"] = fresh
    previous = g.get("pack", 1)
    g["pack"] = previous + 1
    g["shuffle_note"] = (
        f"第 {previous} 副最後 {len(tail)} 張已發完，洗新副補 {n - len(tail)} 張。"
        if tail
        else f"第 {previous} 副已發完，已自動洗新副。"
    )
    return batch


def counts(g):
    total, left = TOTAL[g["mode"]], len(g["cards"])
    return (
        f"第 {g.get('pack', 1)} 副 · 共 {total} 張｜已發 {total - left} · 剩 {left} 張"
    )


def meter(g, *, report=False):
    total, left = TOTAL[g["mode"]], len(g["cards"])
    bars = [
        box("vertical", [], flex=n, height="6px", backgroundColor=color)
        for n, color in ((total - left, JADE), (left, "#D1DED7"))
        if n
    ]
    content = [
        label(counts(g), "xs", JADE, True),
        box("horizontal", bars, cornerRadius="3px"),
    ]
    if report and g.get("shuffle_note"):
        content.append(label(g["shuffle_note"], "xs", RED, True))
    if not left:
        content.append(label("本副已發完，下次發牌自動洗新副。", "xs", JADE))
    return box(
        "vertical",
        content,
        spacing="sm",
        paddingAll="10px",
        backgroundColor="#ECF4EE",
        cornerRadius="8px",
    )


def inventory(r):
    active = r["game"]
    body = []
    for mode, info in (
        ("牛", "妞妞 · 四種花色各 13 張，無鬼牌"),
        ("推", "推筒子 · 一至九筒、白板各 4 張"),
    ):
        g = (
            active
            if active and active["mode"] == mode
            else r.get("idle_decks", {}).get(mode)
        )
        body.append(label(info, "sm", JADE, True))
        if g is None:
            body.append(f"尚未發牌 · 共 {TOTAL[mode]} 張")
        else:
            body.append(meter(dict(g, mode=mode), report=True))
    shoe = r.get("shoe")
    body.append(label("百家樂 · 8 副撲克牌共 416 張", "sm", JADE, True))
    if shoe:
        left, burn = len(shoe["cards"]), shoe["burn"]
        body.append(
            f"第 {shoe['pack']} 靴 · 燒 {burn} 張 · 已發 {416 - left - burn} 張 · 剩 {left} 張"
        )
        if left <= 14:
            body.append("準備換靴" if shoe.get("ended") else "下一局是本靴最後一局")
    else:
        body.append("尚未開靴")
    body.append("莊家開牌時整桌一起發，逾時未翻的牌也算已發。")
    return panel(
        "聚樂所    /    本聊天室",
        "牌數統計",
        body,
        [("回牌桌", "牌桌"), ("回選單", "選單")],
    )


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


def new(mode, u, r=None):
    g = {
        "id": secrets.token_hex(5),
        "mode": mode,
        "owner": u,
        "round": 1,
        "players": {},
        "locked": False,
        "pack": 1,
        "results": {},
        "net": {},
        "deadline": 0,
        "warned": False,
    }
    if r is not None:
        resume_deck(r, g)
    if "cards" not in g:
        g["cards"] = deck(mode)
    return g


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
    body.append(meter(g, report=open_now))
    if g["players"]:
        n = (len(g["players"]) + 1) * HAND_SIZE[g["mode"]]
        line = f"本局 {len(g['players']) + 1} 人，每人 {HAND_SIZE[g['mode']]} 張，共 {n} 張。"
        if not open_now and 0 < len(g["cards"]) < n:
            line += "將先發完剩牌，再洗新副補足。"
        body.append(label(line, "xs"))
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
    buttons.append(("看牌數", "牌數"))
    return panel(title(g), status, body, buttons, tag(g))


def settle(r, timeout=False):
    g = r["game"]
    owner = g["owner"]
    bank, _, mult = g["results"][owner]
    rows = [meter(g, report=True)]
    if g.get("deal_count"):
        rows.append(label(f"本局已發 {g['deal_count']} 張（含未翻牌）", "xs"))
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
    g.pop("hands", None)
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
    amounts = ledger.balances(r)
    for u, net in g["net"].items():
        if amounts.get((owner, u), 0):
            due = f"莊家尚欠你 {amounts[owner, u]:,}"
        elif amounts.get((u, owner), 0):
            due = f"你尚欠莊家 {amounts[u, owner]:,}"
        else:
            due = "雙方已結清"
        rows.append(
            (
                u,
                f"本桌 {net:+,} ｜抵銷後 {due}",
            )
        )
    save_deck(r, g)
    r["game"] = None
    if len(rows) == 1:
        return [text("已下莊，這桌沒有需要入帳的紀錄。\n" + counts(g))]
    rows.append((None, counts(g) + "\n已寫入公帳，同群雙向欠款自動抵銷。"))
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


def run(r, u, cmd, arg, admin=False, now=None):
    now = time.time() if now is None else now
    g = r["game"]
    if cmd == "骰子":
        return [dice(secrets.randbelow(6) + 1, r["sound"])]
    if cmd == "牌數":
        return [inventory(r)]
    if cmd == "試牌" and g:
        return [text("目前有牌局，請等下莊後再試牌。")]
    web_mode = r.get("club", {}).get("mode")
    if not g and web_mode == "tile" and cmd in ("試牌", "推筒子"):
        return [text("這副牌在網頁牌桌使用中。請等桌主下莊。")]
    if cmd in ("推筒子", "試牌") and not g:
        deck_state = new("推", u, r)
        cards = draw(deck_state, 4)
        save_deck(r, deck_state)
        return [
            trial(
                cards,
                [score("推", cards[:2])[1], score("推", cards[2:])[1]],
                stats=meter(deck_state, report=True),
                sound=r["sound"],
            ),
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
        if web_mode == {"牛": "niu", "推": "tile"}[mode]:
            return [text("這副牌在網頁牌桌使用中。請等桌主下莊。")]
        r["game"] = new(mode, u, r)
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
        if not g["cards"]:
            g["cards"] = deck(g["mode"])
            g["pack"] = g.get("pack", 1) + 1
            return [board(r, "上一副已用完，已洗新副。")]
        RNG.shuffle(g["cards"])
        return [board(r, "已重新洗牌。只洗剩牌，已發的牌不放回。")]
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
        limit = TOTAL[g["mode"]] // HAND_SIZE[g["mode"]] - 1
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
    count = HAND_SIZE[g["mode"]]
    if not busy:
        if u != owner:
            return [text("請先等莊家開牌，之後有 20 秒可以翻牌。")]
        g.update(locked=True, deadline=now + 20)
    # Older in-progress tables can have revealed seats but no saved hands yet.
    if "hands" not in g:
        seats = [uid for uid in (owner, *g["players"]) if uid not in g["results"]]
        dealt = draw(g, len(seats) * count)
        g["hands"] = {
            uid: dealt[i * count : (i + 1) * count] for i, uid in enumerate(seats)
        }
        g["deal_count"] = (len(g["players"]) + 1) * count
    cards = g["hands"].pop(u)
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
            stats=meter(g, report=u == owner),
            sound=r["sound"],
        )
    ]
    if done:
        reply.append(settle(r))
    return reply
