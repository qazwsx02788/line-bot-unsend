import json
import shutil
import subprocess

import pytest

import app


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is optional")
def test_frontend_with_api_fixtures():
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
    for mode in ("baccarat", "niu", "tile"):
        call("open", mode=mode)
        call("bet", side="banker", amount=50)
        if mode == "baccarat":
            call("next")
        call("close")
    call("roll")
    subprocess.run(
        ["node", "tests/club_ui.cjs"],
        input=json.dumps(records).encode(),
        check=True,
        timeout=10,
    )
