import json
import shutil
import subprocess

import pytest

import app
import casino
import club


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is optional")
@pytest.mark.parametrize("suite", ["chat", "sound"])
def test_table_features(suite):
    subprocess.run(["node", f"tests/club_{suite}.cjs"], check=True, timeout=10)


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is optional")
def test_frontend_with_api_fixtures(monkeypatch):
    client = app.app.test_client()
    token = ""
    records = []

    def call(op, **kw):
        nonlocal token
        state = records[-1]["state"] if records else {}
        res = client.post(
            "/club/api",
            json={"op": op, "id": state.get("id"), "round": state.get("round"), **kw},
            headers={"Authorization": "Bearer " + token},
        )
        assert res.status_code == 200
        token = res.json["token"]
        records.append({"op": op, "state": res.json["state"]})

    call("practice")
    for mode in ("niu", "tile", "half"):
        call("open", mode=mode)
        call("bet", amount=50)
        if mode == "niu":
            cards = club.demos[token][1]["club"]["pending"]["cards"]["me"]
            pick = next(iter(casino.combinations(cards)), [])
            call("confirm", pick=pick)
            records[-1]["pick"] = pick
            call("next")
        if mode == "half":
            call("hit", seq=records[-1]["state"]["half"]["seq"])
            if records[-1]["state"]["half"]:
                call("stand", seq=records[-1]["state"]["half"]["seq"])
        call("close")
    call("roll")
    # Ensure a showdown even if the human is randomly assigned the big blind.
    monkeypatch.setattr(
        casino.poker,
        "bot_choice",
        lambda cards, board, opt, high, big: ("call" if opt["call"] else "check", None),
    )
    call("open", mode="poker", buy=1000, small=5, big=10)
    call("start")
    while not records[-1]["state"]["finished"]:
        p = records[-1]["state"]["poker"]
        assert p["options"]
        call("call" if p["options"]["call"] else "check", seq=p["seq"])
    subprocess.run(
        ["node", "tests/club_ui.cjs"],
        input=json.dumps(records).encode(),
        check=True,
        timeout=10,
    )
