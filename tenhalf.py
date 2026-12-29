"""Web 十點半. A turn belongs to one player, then the banker acts last."""

import games

TURN_MS = 30000


def units(cards):
    """Half-point units avoid floating point comparisons."""
    return sum(1 if n > 10 else 2 * n for n, _ in cards)


def score(cards):
    points = units(cards)
    if points > 21:
        return -1, "爆牌", 1
    if len(cards) == 5:
        if points == 21:
            return 60, "五張半 ×10", 10
        return 30 + points, "過五關 ×5", 5
    if points == 21:
        return 21, "十點半 ×2", 2
    return points, f"{points / 2:g} 點", 1


def take(r, t, uid):
    p = t["pending"]
    pack = games.new("半", t["owner"], r)
    if not pack["cards"]:
        pack["cards"] = games.deck("半")
        pack["pack"] += 1
        p["note"] = "前一副已發完，已洗新副。"
    # A hand can span the last card of a pack. Skip matching physical cards
    # for the rest of this round; they remain available in later rounds.
    held = {tuple(c) for cards in p["cards"].values() for c in cards}
    deck = pack["cards"]
    i = next(i for i in range(len(deck) - 1, -1, -1) if tuple(deck[i]) not in held)
    p["cards"][uid].append(deck.pop(i))
    games.save_deck(r, pack)


def start(r, t, practice, now):
    order = [*t["bets"], t["owner"]]
    begin = round(now * 1000) + (200 if practice else 2000)
    duration = 750 + 80 * len(order)
    t["pending"] = {
        "cards": {uid: [] for uid in order},
        "note": "",
        "ready": {},
        "active": 0,
        "seq": 0,
        "deal": {"start": begin, "duration": duration},
        "deadline": None if practice else begin + duration + TURN_MS,
    }
    t["locked"] = True
    for uid in order:
        take(r, t, uid)
    if practice:
        play_bots(r, t)


def current(t):
    p = t["pending"]
    order = [*t["bets"], t["owner"]]
    return order[p["active"]] if p["active"] < len(order) else None


def step(r, t, hit):
    """Advance a validated move. A bust, 10.5 or fifth card always stops."""
    p = t["pending"]
    uid = current(t)
    cards = p["cards"][uid]
    p["seq"] += 1
    if hit:
        take(r, t, uid)
        if units(cards) < 21 and len(cards) < 5:
            return
    p["ready"][uid] = True
    p["active"] += 1
    if current(t) == t["owner"] and all(units(p["cards"][u]) > 21 for u in t["bets"]):
        p["active"] += 1


def play_bots(r, t):
    while (uid := current(t)) and uid != "me":
        # Practice opponents use only their own hand.
        step(r, t, units(t["pending"]["cards"][uid]) < 14)


def expire_turns(r, t, now):
    p = t["pending"]
    while current(t) and p["deadline"] <= now * 1000:
        step(r, t, False)
        p["deadline"] += TURN_MS
    return current(t) is None
