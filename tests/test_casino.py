import json

import pytest

import casino
import games
import ledger
from store import load_snapshot, room


def test_legacy_cleanup_preserves_balances_and_other_tables():
    r = room()
    ledger.add(r, "a", "b", 47.5, "網頁百家樂 第1局")
    r.update(
        shoe={"pack": 2, "cards": []},
        club={"mode": "baccarat", "bets": {"a": ["banker", 100]}},
    )
    other = room()
    other.update(club={"mode": "niu", "bets": {"u": ["player", 100]}})
    db = load_snapshot(json.dumps({"groups": {"one": r, "two": other}}))
    migrated = db["groups"]["one"]
    assert "shoe" not in migrated and "club" not in migrated
    assert ledger.balances(migrated)["a", "b"] == 47.5
    assert migrated["ledger"] == r["ledger"]
    assert db["groups"]["two"] == other


def test_roles_settlement_and_fractional_offsets():
    r = room()
    host = "莊家"
    r["names"] = {x: x for x in [host, "甲", "乙", "丙"]}

    def act(uid, op, now=1, **kw):
        t = casino.table(r)
        casino.move(r, uid, dict(op=op, id=t["id"], round=t["round"], **kw), now=now)

    act(host, "open", mode="tile")
    with pytest.raises(casino.MoveError):
        act(host, "bet", amount=50)
    for op in ["lock", "next", "deal", "close", "open", "roll"]:
        with pytest.raises(casino.MoveError):
            act("甲", op, mode="niu")
    for i in [-1, False, 0, 1000000, 2.31, "100"]:
        with pytest.raises(casino.MoveError):
            act("甲", "bet", amount=i)
    act("甲", "bet", amount=50)
    act("甲", "cancel")
    act("甲", "bet", amount=50)
    act("乙", "bet", amount=100)
    act("丙", "bet", amount=10)
    act(host, "lock")
    with pytest.raises(casino.MoveError):
        act("甲", "cancel")
    with pytest.raises(casino.MoveError):
        act("甲", "bet", amount=100)
    # Table host has 5 points, followed by 9, 3 and 1.
    r["idle_decks"] = {"推": {"cards": [1, 4, 3, 6, 1, 2, 3, 8][::-1], "pack": 1}}
    act(host, "deal")
    v = casino.view(r, host)
    assert v["delta"] == 60
    assert casino.view(r, "甲")["delta"] == 50
    assert sum(x["delta"] for x in v["seats"]) == 0
    assert ledger.balances(r)[host, "甲"] == 50
    assert "已結清" in ledger.record(r, True, "莊家 甲 50.00", {})["text"]
    assert len(r["ledger"]) == 4
    with pytest.raises(casino.MoveError):
        act(host, "next", now=6)
    with pytest.raises(casino.MoveError):
        act(host, "close", now=6)
    act(host, "next", now=11)
    assert casino.view(r, host)["bets"] == 0
    before = r["idle_decks"]
    act(host, "close", now=12)
    act("乙", "open", mode="tile", now=13)
    assert r["idle_decks"] == before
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
    if mode == "niu":
        assert v["private"] and not v["hands"]
        casino.expire(r, v["deadline"] / 1000 + 1)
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


@pytest.mark.parametrize("mode,limit,left", [("niu", 10, 2), ("tile", 20, 0)])
def test_full_ring_seating_and_reconnect(mode, limit, left):
    r = room()
    ids = [f"id-{i}" for i in range(limit)]
    host = ids[0]
    r["names"] = dict.fromkeys(ids, "同名")

    def act(uid, op, now=1234):
        t = casino.table(r)
        casino.move(
            r,
            uid,
            {"op": op, "id": t["id"], "round": t["round"], "mode": mode, "amount": 100},
            now=now,
        )

    act(host, "open")
    for uid in ids[1:]:
        act(uid, "bet")
    act(ids[1], "bet")
    with pytest.raises(casino.MoveError):
        act("guest", "bet")
    act(host, "lock")
    assert not casino.view(r, host)["hands"]
    act(host, "deal")
    first = casino.view(r, host)
    if mode == "niu":
        assert not first["hands"]
        assert len(first["private"]) == 5
        assert not casino.view(r, "guest")["private"]
        casino.expire(r, first["deadline"] / 1000 + 1)
        first = casino.view(r, host)
    assert first["left"] == left
    assert (
        first["waitUntil"] * 1000
        >= first["reveal"]["start"] + limit * first["reveal"]["step"]
    )
    assert [p["turn"] for p in first["seats"]] == [limit - 1, *range(limit - 1)]
    for index, uid in enumerate(ids):
        other = casino.view(r, uid)
        assert other["hands"] == first["hands"]
        assert other["reveal"] == first["reveal"]
        assert other["seats"][index]["me"]
        assert other["seats"][0]["host"]
        assert sum(p["delta"] for p in other["seats"]) == 0
    assert not any(p["me"] for p in casino.view(r, "guest")["seats"])
    act(host, "next", now=first["waitUntil"] + 1)
    again = casino.view(r, ids[-1])
    assert len([p for p in again["seats"] if p["seated"]]) == 2
    assert not again["reveal"] and not again["hands"]


def test_private_cards_and_confirmation():
    r = room()
    r["names"] = {"A": "莊", "B": "閒"}

    def move(uid, op, **extra):
        t = casino.table(r)
        casino.move(
            r, uid, {"op": op, "id": t["id"], "round": t["round"], **extra}, now=100
        )

    move("A", "open", mode="niu")
    move("B", "bet", amount=100)
    move("A", "lock")
    # B gets 1, 5, 4, 7, 2 (牛9); A gets 1, 1, 1, 2, 2 (無牛).
    cards = [
        [1, "♠"],
        [1, "♥"],
        [5, "♠"],
        [1, "♦"],
        [4, "♠"],
        [1, "♣"],
        [7, "♠"],
        [2, "♦"],
        [2, "♠"],
        [2, "♣"],
    ]
    r["idle_decks"] = {"牛": {"cards": cards[::-1], "pack": 1}}
    move("A", "deal")
    v = casino.view(r, "B")
    assert not v["finished"] and not v["hands"] and not r["ledger"]
    assert len(v["private"]) == 5 and v["private"][0] == "sA"
    assert "hA" not in json.dumps(v)
    assert "sA" not in json.dumps(casino.view(r, "A"))
    assert not casino.view(r, "visitor")["private"]
    for op in ["close", "lock", "deal", "next"]:
        with pytest.raises(casino.MoveError):
            move("A", op)
    for bad in [[], [0, 0, 2], [1, 2, 4], [0, 1, 5], [True, 0, 2], None]:
        with pytest.raises(casino.MoveError):
            move("B", "confirm", pick=bad)
    with pytest.raises(casino.MoveError):
        move("visitor", "confirm", pick=[])
    move("B", "confirm", pick=[2, 1, 0])
    assert casino.view(r, "B")["pick"] == [2, 1, 0]
    assert casino.view(r, "A")["pick"] is None
    assert not r["ledger"]
    with pytest.raises(casino.MoveError):
        move("B", "confirm", pick=[2, 1, 0])
    move("A", "confirm", pick=[])
    done = casino.view(r, "B")
    assert done["delta"] == 200 and done["hands"][0]["cards"][:3] == ["s4", "s5", "sA"]
    assert done["left"] == 0 and not done["private"]
    casino.expire(r, 200)
    assert len(r["ledger"]) == 1
