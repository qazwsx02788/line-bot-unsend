import json
from collections import Counter

import pytest

import games


def physical(mode, cards):
    return Counter(tuple(card) if mode == "牛" else card for card in cards)


@pytest.mark.parametrize("mode", ["推", "牛"])
def test_entire_packs_and_every_round(mode):
    g = games.new(mode, "banker")
    size = games.TOTAL[mode]
    expected = physical(mode, g["cards"])
    assert len(expected) == (52 if mode == "牛" else 10)
    assert set(expected.values()) == ({1} if mode == "牛" else {4})
    seen = []
    for n in range(2, size // games.HAND_SIZE[mode] + 1):
        for _ in range(15):
            batch = games.draw(g, n * games.HAND_SIZE[mode])
            assert not (physical(mode, batch) - expected)
            seen.extend(batch)
            if len(seen) >= size:
                assert physical(mode, seen[:size]) == expected
                seen = seen[size:]
            if seen:
                assert physical(mode, seen + g["cards"]) == expected
            else:
                assert not g["cards"]
            g = json.loads(json.dumps(g))


def test_niu_uses_last_two_then_eight_new():
    g = games.new("牛", "banker")
    first = games.draw(g, 50)
    tail = g["cards"][:]
    next_hand = games.draw(g, 10)
    assert sorted(next_hand[:2]) == sorted(tail)
    assert len(physical("牛", first + next_hand[:2])) == 52
    assert len(physical("牛", next_hand)) == 10
    assert g["pack"] == 2 and len(g["cards"]) == 44
    assert "最後 2 張" in g["shuffle_note"] and "補 8 張" in g["shuffle_note"]
    assert "已發 8 · 剩 44 張" in games.counts(g)
