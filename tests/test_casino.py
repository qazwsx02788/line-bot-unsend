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
    act(host, "next", now=6)
    assert casino.view(r, host)["bets"] == 0
    before = r["idle_decks"]
    act(host, "close", now=7)
    act("乙", "open", mode="tile", now=8)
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
