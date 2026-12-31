import functools
import json
import operator
import random

import pytest

import casino
import poker
from store import room


def move(r, u, op, now=100, **args):
    t = casino.table(r)
    data = {
        "id": t["id"],
        "round": t["round"],
        "op": op,
        "seq": t.get("poker", {}).get("seq"),
        **args,
    }
    casino.move(r, u, data, now=now)


def new(n, monkeypatch, **args):
    r = room()
    monkeypatch.setattr(poker.secrets, "choice", lambda order: order[0])
    move(r, "A", "open", mode="poker", **args)
    for x in "BCDEFGHI"[: n - 1]:
        move(r, x, "join")
    return r, r["club"]["poker"]


def test_strength():
    cases = [
        "hA cQ d9 s6 h2",
        "sA hA d7 d6 d4",
        "sA hA d7 d6 c6",
        "sA hA dA d6 c6 h3 s5",
        "cA h2 d3 d4 s5",
        "sA sQ sT s9 s7",
        "sK hK dK d5 h5 c5 sA",
        "hK sK cK dK h2",
        "sT sJ sQ sK sA",
    ]
    assert [poker.rank(c.split())[0] for c in cases] == [0, 1, 2, 6, 4, 5, 6, 7, 8]

    assert poker.rank(cases[4].split()) == (4, 5)
    assert poker.rank(cases[6].split()) == (6, 13, 5)
    assert poker.rank(["c2", "d3", "h4", "d5", "h6"]) > poker.rank(cases[4].split())
    assert poker.rank(["cA", "dA", "hA", "d3", "cT"]) == (3, 14, 10, 3)


@pytest.mark.parametrize("practice", [False, True])
def test_same_shuffle_and_button_rules(monkeypatch, practice):
    r = room()
    t = casino.table(r)
    poker.setup(t, r, "me", {}, practice)
    if not practice:
        for u in "ABCD":
            move(r, u, "join")
    p = t["poker"]
    original = []

    def record_shuffle(self, deck):
        assert len(deck) == len(set(deck)) == 52
        deck.reverse()
        original.extend(reversed(deck))

    monkeypatch.setattr(poker.secrets.SystemRandom, "shuffle", record_shuffle)
    monkeypatch.setattr(poker.secrets, "choice", lambda order: order[2])
    poker.start(t, practice)
    h = p["hand"]
    assert h["d"] == p["order"][2]
    for i, x in enumerate(poker.clockwise(p["order"], h["d"])):
        assert h["cards"][x] == [original[i], original[i + 5]]
    while h["turn"]:
        poker.act(p, "call" if poker.options(p)["call"] else "check")
    assert h["board"] == [original[i] for i in [11, 12, 13, 15, 17]]
    assert h["deck"] == original[18:][::-1]


def test_heads_up(monkeypatch):
    r, p = new(2, monkeypatch)
    move(r, "A", "start")
    h = p["hand"]
    assert (h["sb"], h["bb"], h["turn"]) == ("A", "B", "A")
    assert p["stack"] == {"A": 995, "B": 990}
    with pytest.raises(casino.MoveError):
        move(r, "B", "check")
    with pytest.raises(casino.MoveError):
        move(r, "A", "close")
    for target in [True, "20", 19, 1001]:
        with pytest.raises(casino.MoveError):
            move(r, "A", "raise", amount=target)
    move(r, "A", "call")
    move(r, "B", "check")
    assert len(h["board"]) == 3 and h["turn"] == "B"
    with pytest.raises(casino.MoveError):
        move(r, "B", "check", seq=2)
    for n in [4, 5, 5]:
        move(r, "B", "check")
        move(r, "A", "check")
        assert len(h["board"]) == n
    assert len(h["deck"]) == 40 and sum(p["stack"].values()) == 2000
    assert r["club"]["round"] == 2
    with pytest.raises(casino.MoveError):
        move(r, "A", "start")
    move(r, "B", "ready")
    move(r, "A", "start")
    assert p["hand"]["d"] == "B" and len(p["hand"]["deck"]) == 48


def test_privacy_and_fold(monkeypatch):
    r, p = new(3, monkeypatch)
    move(r, "A", "start")
    h = p["hand"]
    for viewer in ["A", "B", "guest"]:
        s = casino.view(r, viewer)
        assert "deck" not in json.dumps(s)
        assert [x["cards"] for x in s["seats"] if x["cards"]] == (
            [h["cards"][viewer]] if viewer in h["order"] else []
        )
    move(r, "A", "raise", amount=40)
    move(r, "B", "fold")
    move(r, "C", "fold")
    assert h["delta"] == {"A": 15, "B": -5, "C": -10}
    assert h["pots"] == [[25, ["A"], False], [30, ["A"], True]]
    assert not any(s["cards"] for s in casino.view(r, "guest")["seats"])
    assert len(r["ledger"]) == 2
    casino.expire(r, 200)
    assert len(r["ledger"]) == 2
    move(r, "C", "ready")
    move(r, "A", "start")
    assert "B" not in p["hand"]["order"]
    assert p["hand"]["d"] == "C" and p["hand"]["bb"] == "A"


def test_allins_short_raise_and_cards(monkeypatch):
    r, p = new(3, monkeypatch)
    p["stack"].update(B=25, C=40)
    move(r, "A", "start")
    move(r, "A", "raise", amount=20)
    move(r, "B", "allin")
    move(r, "C", "call")
    assert poker.options(p)["call"] == 5 and not poker.options(p)["canRaise"]
    with pytest.raises(casino.MoveError):
        move(r, "A", "raise", amount=35)
    move(r, "A", "call")
    move(r, "C", "allin")
    move(r, "A", "call")
    h = p["hand"]
    assert sum(p["stack"].values()) == 1065
    assert [x[0] for x in h["pots"]] == [75, 30]
    assert (
        len(
            set(
                functools.reduce(operator.iadd, h["cards"].values(), [])
                + h["board"]
                + h["deck"]
            )
        )
        == 49
    )
    assert all(
        x["score"] and len(x["cards"]) == 2 for x in casino.view(r, "guest")["seats"]
    )


def test_split_side_and_odd():
    h = {
        "order": list("ABCD"),
        "d": "A",
        "folded": ["D"],
        "total": {"A": 10, "B": 40, "C": 60, "D": 5},
        "cards": {"A": ["cA", "dA"], "B": ["sK", "dK"], "C": ["d9", "h7"]},
        "board": ["h2", "s4", "c8", "hT", "dQ"],
    }
    paid, pots, _ = poker.distribute(h)
    assert paid == {"A": 35, "B": 60, "C": 20, "D": 0}
    assert pots == [[35, ["A"], False], [60, ["B"], False], [20, ["C"], True]]
    h["board"] = ["sT", "sJ", "sQ", "sK", "sA"]
    h["cards"]["B"] = ["hK", "dK"]
    assert poker.distribute(h)[0] == {"A": 11, "B": 42, "C": 62, "D": 0}


def test_timeout_and_capacity(monkeypatch):
    r, p = new(9, monkeypatch)
    with pytest.raises(casino.MoveError):
        move(r, "J", "join")
    with pytest.raises(casino.MoveError):
        move(r, "B", "start")
    move(r, "A", "start")
    assert len(p["hand"]["deck"]) == 34
    casino.expire(r, 131)
    assert p["hand"]["folded"] == ["D"]
    casino.expire(r, 370)
    assert r["club"]["finished"] and len(r["ledger"]) == 1
    assert r["ledger"][0][:3] == ["B", "C", 5]


def test_random_hands_conserve_chips(monkeypatch):
    rng = random.Random(82)
    for _ in range(120):
        r, p = new(rng.randint(2, 9), monkeypatch)
        for x in p["order"]:
            p["stack"][x] = rng.randint(1, 250)
        total = sum(p["stack"].values())
        move(r, "A", "start")
        h = p["hand"]
        while h["turn"]:
            assert sum(p["stack"].values()) + sum(h["total"].values()) == total
            opt = poker.options(p)
            ops = ["call" if opt["call"] else "check", "fold"]
            if opt["canRaise"]:
                ops.extend(["raise", "allin"])
            move(
                r,
                h["turn"],
                rng.choice(ops),
                amount=min(opt["minimum"], opt["maximum"]),
            )
        assert sum(p["stack"].values()) == total and min(p["stack"].values()) >= 0
        assert sum(h["delta"].values()) == 0
        for x in p["order"]:
            assert (
                sum(
                    (v if b == x else -v if a == x else 0)
                    for a, b, v, *_ in r["ledger"]
                )
                == h["delta"][x]
            )
