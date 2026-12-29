import itertools
import json
from collections import Counter

import pytest

import casino
import games
import ledger
from store import room


@pytest.mark.parametrize(
    "side,winner,v",
    [
        ("player", "player", 100),
        ("player", "banker", -100),
        ("player", "tie", 0),
        ("banker", "banker", 95),
        ("banker", "player", -100),
        ("banker", "tie", 0),
        ("tie", "player", -100),
        ("tie", "tie", 800),
        ("tie", "banker", -100),
    ],
)
def test_payout(side, winner, v):
    assert casino.payout(side, winner, 100) == v


def test_tableau():
    draws = [
        set(range(10)),
        set(range(10)),
        set(range(10)),
        set(range(10)) - {8},
        set(range(2, 8)),
        set(range(4, 8)),
        {6, 7},
        set(),
        set(),
        set(),
    ]
    for value in range(10):
        assert casino.banker_draws(value, None) == (value < 6)
        for third in range(10):
            assert casino.banker_draws(value, third) == (third in draws[value])
    for a, b, third in itertools.product(range(10), repeat=3):
        source = iter([[i or 10, "♠"] for i in (a, b, 10, 10, third, 1)])
        winner, p, k = casino.baccarat(source.__next__)
        natural = max(a, b) >= 8
        assert len(p) == 2 + int(not natural and a < 6)
        assert len(k) == 2 + int(
            not natural and (b < 6 if a >= 6 else third in draws[b])
        )
        assert winner in casino.SIDES


def test_shoe_and_marker():
    r = room()
    for n in range(12):
        pack = casino.ready_shoe(r)
        assert pack["pack"] == n + 1
        assert len(pack["cards"]) + pack["burn"] == 416
        assert 2 <= pack["burn"] <= 11
        seen = Counter(tuple(c) for c in pack["cards"])
        assert max(seen.values()) <= 8
        while not pack.get("ended"):
            before = len(pack["cards"])
            _, p, b = casino.shoe(r)
            assert before - len(pack["cards"]) == len(p) + len(b)
            assert 4 <= len(p) + len(b) <= 6
            seen.subtract(tuple(c) for c in p + b)
            assert min(seen.values()) >= 0
            assert pack["ended"] == (before <= 14)
        assert 3 <= len(pack["cards"]) <= 10
        assert +seen == Counter(tuple(c) for c in pack["cards"])


def test_roles_settlement_and_fractional_offsets():
    r = room()
    host = "莊家"
    r["names"] = {x: x for x in [host, "甲", "乙", "丙"]}

    def act(uid, op, now=1, **kw):
        t = casino.table(r)
        casino.move(r, uid, dict(op=op, id=t["id"], round=t["round"], **kw), now=now)

    act(host, "open", mode="baccarat")
    with pytest.raises(casino.MoveError):
        act(host, "bet", amount=50, side="player")
    for op in ["lock", "next", "deal", "close", "open", "roll"]:
        with pytest.raises(casino.MoveError):
            act("甲", op, mode="niu")
    for i in [-1, False, 0, 1000000, 2.31, "100"]:
        with pytest.raises(casino.MoveError):
            act("甲", "bet", side="banker", amount=i)
    act("甲", "bet", side="player", amount=50)
    act("甲", "cancel")
    act("甲", "bet", side="banker", amount=50)
    act("乙", "bet", side="player", amount=100)
    act("丙", "bet", side="tie", amount=10)
    act(host, "lock")
    with pytest.raises(casino.MoveError):
        act("甲", "cancel")
    with pytest.raises(casino.MoveError):
        act("甲", "bet", amount=100, side="tie")
    r["shoe"]["cards"][-4:] = [[3, "♦"], [2, "♥"], [6, "♣"], [4, "♠"]]
    act(host, "deal")
    v = casino.view(r, host)
    assert v["winner"] == "banker" and v["delta"] == 62.5 and v["fee"] == 2.5
    assert casino.view(r, "甲")["delta"] == 47.5
    assert sum(x["delta"] for x in v["seats"]) == 0
    assert ledger.balances(r)[host, "甲"] == 47.5
    assert "已結清" in ledger.record(r, True, "莊家 甲 47.50", {})["text"]
    assert len(r["ledger"]) == 4
    act(host, "next", now=6)
    assert casino.view(r, host)["bets"] == 0
    before = r["shoe"]
    act(host, "close", now=7)
    act("乙", "open", mode="baccarat", now=8)
    assert r["shoe"] == before
    assert not casino.view(r, host)["host"]
    assert "cards" not in json.dumps(casino.view(r, host))


@pytest.mark.parametrize("mode,game", [("tile", "推"), ("niu", "牛")])
def test_other_games_share_decks(mode, game):
    r = room()
    for op, u in (("open", "A"), ("bet", "B"), ("lock", "A"), ("deal", "A")):
        t = casino.table(r)
        casino.move(
            r,
            u,
            {"op": op, "mode": mode, "id": t["id"], "round": t["round"], "amount": 100},
        )
    v = casino.view(r, "B")
    assert (
        len(v["hands"]) == 2
        and v["left"] == games.TOTAL[game] - games.HAND_SIZE[game] * 2
    )
    assert "網頁牌桌" in games.run(r, "B", "搶莊", game)[0]["text"]
    casino.close(r)
    games.run(r, "B", "搶莊", game)
    assert len(r["game"]["cards"]) == v["left"]


def test_fractional_balance():
    r = room()
    for _ in range(1000):
        ledger.add(r, "A", "B", 0.95, "")
        ledger.add(r, "B", "A", 0.9, "")
    r = json.loads(json.dumps(r))
    assert ledger.balances(r)["A", "B"] == 50
