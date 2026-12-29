import json

import pytest

import casino
import games
import tenhalf
from store import room


def move(r, u, op, now=100, **options):
    t = casino.table(r)
    casino.move(
        r,
        u,
        {
            "id": t["id"],
            "round": t["round"],
            "op": op,
            "seq": t.get("pending", {}).get("seq"),
            **options,
        },
        now=now,
    )


def start(cards):
    r = room()
    r["names"] = {"h": "莊", "p": "閒"}
    r["idle_decks"] = {"半": {"pack": 1, "cards": list(reversed(cards))}}
    move(r, "h", "open", mode="half")
    move(r, "p", "bet", amount=100)
    move(r, "h", "lock")
    move(r, "h", "deal")
    return r


@pytest.mark.parametrize(
    "player,bank,net",
    [
        ([8], [7], 100),
        ([7], [7], -100),
        ([10, 11], [9], 200),
        ([9], [10, 12], -200),
        ([10, 11], [10, 12], -200),
        ([1, 2, 3, 11, 12], [10, 13], 500),
        ([1, 2, 3, 4, 13], [1, 2, 3, 11, 12], 1000),
        ([10, 12], [1, 2, 3, 4, 13], -1000),
        ([8], [7, 8], 100),
        ([9, 4], [10], -100),
        ([1, 2, 3, 4, 5], [9], -100),
    ],
)
def test_payouts(player, bank, net):
    cards = (
        [[player[0], "♠"], [bank[0], "♥"]]
        + [[n, "♠"] for n in player[1:]]
        + [[n, "♥"] for n in bank[1:]]
    )
    r = start(cards)
    for u, hand in [("p", player), ("h", bank)]:
        for _ in hand[1:]:
            move(r, u, "hit")
        if casino.table(r).get("pending") and tenhalf.current(r["club"]) == u:
            move(r, u, "stand")
    v = casino.view(r, "p")
    assert v["finished"] and v["delta"] == net and v["left"] == 0
    assert casino.view(r, "h")["delta"] == -net
    assert len(r["ledger"]) == 1
    with pytest.raises(casino.MoveError):
        move(r, "p", "hit")
    assert len(r["ledger"]) == 1


def test_turn_privacy_retries_and_timeout():
    r = start([[2, "♠"], [3, "♥"], [1, "♦"], [8, "♣"]])
    for u in ["h", "watch"]:
        with pytest.raises(casino.MoveError):
            move(r, u, "hit")
    for op in ["lock", "close", "next", "confirm", "deal"]:
        with pytest.raises(casino.MoveError):
            move(r, "h", op)
    move(r, "p", "hit", 105)
    with pytest.raises(casino.MoveError):
        move(r, "p", "hit", 106, seq=0)
    r = json.loads(json.dumps(r))
    spectator = casino.view(r, "watch")
    assert not spectator["private"] and not spectator["hands"]
    assert "s2" not in json.dumps(spectator) and "h3" not in json.dumps(spectator)
    assert spectator["seats"][1]["up"] == ["dA"]
    assert casino.view(r, "p")["private"] == ["s2", "dA"]
    casino.expire(r, 135)
    assert casino.view(r, "h")["half"]["myTurn"]
    casino.expire(r, 165)
    assert casino.view(r, "h")["delta"] == 100
    assert len(r["ledger"]) == 1


def test_half_deck_across_boundary(monkeypatch):
    monkeypatch.setattr(
        games,
        "deck",
        lambda mode: [[n, s] for s in "♠♥♦♣" for n in [10, *range(1, 10), 11, 12, 13]],
    )
    r = start([[13, "♣"], [12, "♣"]])
    move(r, "p", "hit")
    move(r, "p", "hit")
    move(r, "p", "stand")
    move(r, "h", "stand")
    s = casino.view(r, "p")
    assert s["pack"] == 2 and s["left"] == 50
    assert len({v for h in s["hands"] for v in h["cards"]}) == 4
    assert set(r["idle_decks"]) == {"半"}
    assert casino.capacity("half") == 10
