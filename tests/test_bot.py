import base64
import hmac
import itertools
import json
from unittest.mock import Mock

import fakeredis
import pytest
from cryptography.fernet import Fernet

import animation
import app as bot
import casino
import club
import commands
import games
import ledger
import views
from store import Store, room

A = "U" + "a" * 32
B = "U" + "b" * 32
C = "U" + "c" * 32
G = "C" + "0" * 32


@pytest.fixture
def chat(tmp_path, monkeypatch):
    for name, val in {
        "CHANNEL_SECRET": "fixture",
        "CHANNEL_ACCESS_TOKEN": "test",
        "OWNER_ID": A,
        "API_PASSWORD": "test-pass",
        "BACKUP_KEY": Fernet.generate_key().decode(),
    }.items():
        monkeypatch.setenv(name, val)
    monkeypatch.setattr(bot, "store", Store(tmp_path / "db"))
    monkeypatch.setattr(bot, "send", Mock(return_value=True))
    monkeypatch.setattr(
        bot, "profile", lambda c: {A: "小明", B: "美 美", C: "小雨"}[c["uid"]]
    )
    monkeypatch.setattr(bot, "schedule", Mock())
    monkeypatch.setattr(bot, "lookup", Mock(return_value=views.text("查到資料")))
    client = bot.app.test_client()
    ids = itertools.count(1)

    def run(t="", u=A, gid=G, extra=None, mention=None, mid=None, want=200):
        bot.send.reset_mock()
        idx = mid or str(next(ids))
        source = (
            {"type": "group", "userId": u, "groupId": gid}
            if gid
            else {"type": "user", "userId": u}
        )
        e = {
            "source": source,
            "type": "message",
            "replyToken": "fixture",
            "webhookEventId": idx,
            "message": {"type": "text", "text": t, "id": idx},
        }
        if extra:
            e.update(extra)
        if mention:
            e["message"]["mention"] = mention
        raw = json.dumps({"events": [e]}).encode()
        sig = base64.b64encode(hmac.digest(b"fixture", raw, "sha256")).decode()
        res = client.post("/callback", data=raw, headers={"X-Line-Signature": sig})
        assert res.status_code == want
        return bot.send.call_args.args[1] if bot.send.called else []

    run.client = client
    run.state = lambda: bot.store.read()["groups"][G]
    run.ctrl = lambda name, p={}, pwd="test-pass": client.post(
        "/api/control", json={"password": pwd, "command": name, "payload": p}
    )
    return run


def dump(x):
    return json.dumps(x, ensure_ascii=False)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("!下注 200", "押200"),
        ("!搶莊 妞妞", "玩妞妞"),
        ("!搶莊 推", "玩推"),
        ("!停", "封盤"),
        ("！指令", "選單"),
        ("!查帳", "账本"),
        ("!金價", "金价"),
        ("!匯率", "日幣"),
        ("!天氣 台北", "天气台北"),
        ("!泰 你好", "泰 你好"),
    ],
)
def test_words(old, new):
    assert commands.parse(old) == commands.parse(new)


def test_auth(chat):
    assert chat.client.post("/callback", json={"events": []}).status_code == 400
    assert "管理員" in dump(chat("開通", B))
    assert "尚未開通" in dump(chat("天氣", B))
    bot.lookup.assert_not_called()
    chat("!開通")
    assert "已處理" in dump(chat("!新增管理員 " + B))
    chat("!黑名單 " + C, B)
    assert not chat("!指令", C)
    chat("!解黑 " + C, B)
    assert chat("!指令", C)[0]["type"] == "flex"
    assert "擁有者" in dump(chat("移除管理員 " + A, B))
    assert "管理員" in dump(chat("清帳", C))


@pytest.mark.parametrize("gid", [G, None], ids=["group", "private"])
@pytest.mark.parametrize("user", [B, C], ids=["admin", "member"])
def test_settings_require_owner(chat, gid, user):
    chat("開通")
    chat("新增管理員 " + B)
    assert "設定" not in dump(chat("選單", user, gid))
    assert "設定" in dump(chat("選單", A, gid))
    before = bot.store.read()["groups"]
    for command in ("設定", "！设置", "/設置", "開音效", "關音效", "泰翻開", "泰翻關"):
        assert "限擁有者" in dump(chat(command, user, gid))
    # Previously issued cards are shared, so check the sender of every postback.
    for command in ("設定", "音效開", "音效關", "泰翻開", "泰翻關"):
        action = views.action(command, command)
        reply = chat(
            u=user,
            gid=gid,
            extra={"type": "postback", "postback": {"data": action["data"]}},
        )
        assert "限擁有者" in dump(reply)
    assert bot.store.read()["groups"] == before
    assert "擁有者專用設定" in dump(chat("設定", A, gid))
    chat("音效開", A, gid)
    chat("泰翻關", A, gid)
    state = bot.store.read()["groups"][gid or A]
    assert state["sound"] and not state["thai"]


def test_owner_controls_from_menu(chat, monkeypatch):
    chat("開通")
    chat("新增管理員 " + B)
    assert chat.state()["sound"]
    chat("音效關")
    shared = chat("選單")[0]["contents"]["footer"]["contents"][0]["contents"][1][
        "action"
    ]
    assert "限擁有者" in dump(tap(chat, shared, B))
    toggles = tap(chat, shared)[0]["contents"]["footer"]["contents"][0]["contents"]
    assert "限擁有者" in dump(tap(chat, toggles[0]["action"], B))
    tap(chat, toggles[0]["action"])
    tap(chat, toggles[1]["action"])
    assert chat.state()["sound"] and not chat.state()["thai"]
    assert "設定" not in dump(chat("開通", B)[1])
    assert "已同意" in dump(chat("同意暫存", C))
    assert "已停止" in dump(chat("取消暫存", C))
    monkeypatch.delenv("OWNER_ID")
    assert "限擁有者" in dump(chat("設定", B))
    assert not chat("音效關", "")
    assert chat.state()["sound"]


def test_privacy(chat):
    chat("開通")
    chat("我明天到")
    assert not chat.state()["cached"]
    bot.lookup.assert_not_called()
    chat("ขอบคุณครับ")
    bot.lookup.assert_called_once_with("中", "ขอบคุณครับ")
    chat("泰翻關")
    chat("สวัสดี")
    assert bot.lookup.call_count == 1
    chat("泰 你好")
    assert bot.lookup.call_count == 2
    chat("同意暫存")
    for i in range(6):
        mid = f"recall{i}"
        chat("測試" + str(i), mid=mid)
        chat(extra={"type": "unsend", "unsend": {"messageId": mid}})
    bot.send.return_value = False
    chat("抓", want=503)
    assert len(chat.state()["withdrawn"]) == 6
    bot.send.return_value = True
    assert len(chat("!抓")) == 5
    assert "測試5" in dump(chat("抓"))
    assert not chat.state()["withdrawn"]
    chat("取消暫存")
    assert not chat.state()["consent"]


def test_pictures(chat, monkeypatch):
    chat("開通")
    monkeypatch.setattr(
        bot, "image_data", Mock(return_value=base64.b64encode(b"photo").decode())
    )
    event = {"message": {"type": "image", "id": "pic"}}
    chat(extra=event)
    bot.image_data.assert_not_called()
    chat("同意暫存")
    chat(extra=event)
    chat(extra={"type": "unsend", "unsend": {"messageId": "pic"}})
    msg = chat("抓")[0]
    assert msg["type"] == "image"
    key = msg["originalContentUrl"].split("/")[-1]
    assert chat.client.get("/media/" + key).data == b"photo"
    chat("取消暫存")
    assert chat.client.get("/media/" + key).status_code == 404


def test_ledger(chat):
    chat("開通")
    chat("!記 甲 欠 乙 100", mid="abc")
    chat("!記 甲 欠 乙 100", mid="abc")
    assert "甲 尚欠 乙 60" in dump(chat("還 @甲 @乙 40"))
    assert "還給 乙 40" in dump(chat("明細"))
    assert "還給 乙 40" not in dump(chat("查帳"))
    assert "未扣款" in dump(chat("還 甲 乙 90"))
    assert "正整數" in dump(chat("記 甲欠乙100"))
    assert "60" in dump(chat("查帳"))
    confirm = chat("!一筆勾銷")[0]["contents"]["footer"]["contents"][0]["contents"][1][
        "action"
    ]
    assert "確認清空" == confirm["label"]
    tap(chat, confirm)
    assert not chat.state()["ledger"]
    assert chat.state()["archive"]


def tap(chat, action, u=A):
    return chat(u=u, extra={"type": "postback", "postback": {"data": action["data"]}})


def test_actual_mentions(chat):
    chat("開通")
    chat("玩推")
    chat("押100", B)

    def change(db):
        db["groups"][G]["game"]["cards"] = [2, 2, 1, 1]

    bot.store.mutate(change)
    chat("開牌")
    chat("開牌", B)
    out = chat("下莊")
    assert out[0]["type"] == "textV2"
    assert len(out[0]["substitution"]) == 2
    mentions = {
        "mentionees": [
            {"index": 2, "length": 3, "userId": A},
            {"index": 6, "length": 4, "userId": B},
        ]
    }
    assert "尚欠 0" in dump(chat("還 @小明 @美 美 100", mention=mentions))
    assert "結清" in dump(chat("查帳"))


@pytest.mark.parametrize(("start", "play"), [("玩推", "!推"), ("玩牛", "!妞妞")])
def test_rounds(chat, start, play):
    chat("開通")
    chat(start)
    assert "還沒有" in dump(chat(play))
    assert not chat.state()["game"]["locked"]
    assert "整數" in dump(chat("!下注 abc", B))
    bet = chat("押200", B)
    tag = bet[0]["contents"]["footer"]["contents"][0]["contents"][0]["action"]
    assert "還沒結束" in dump(chat("玩牛", C))
    chat("封盤")
    assert "封盤" in dump(chat("押300", B))
    assert "莊家" in dump(chat(play, B))
    assert chat(play)[0]["type"] == "flex"
    assert "翻過" in dump(chat(play))
    assert "本局結算" in dump(chat(play, B))
    assert chat.state()["game"]["round"] == 2
    assert "失效" in dump(tap(chat, tag, B))
    chat("押300", B)
    assert chat.state()["game"]["players"][B] == 300
    chat("退注", B)
    assert not chat.state()["game"]["players"]
    chat("下莊")
    assert not chat.state()["game"]
    chat(start)
    chat("下莊")
    assert not chat.state()["game"]


def test_old_commands_and_timer(chat):
    chat("開通")
    demo = chat("!推筒子")
    assert [item["type"] for item in demo] == ["flex"]
    assert demo[0]["contents"]["hero"]["type"] == "video"
    again = demo[0]["contents"]["footer"]["contents"][0]["contents"][0]["action"]
    chat("音效開")
    out = chat("!骰子")
    assert len(out) == 1 and out[0]["contents"]["hero"]["type"] == "video"
    chat("玩推")
    before = chat.state()
    assert "等下莊" in dump(tap(chat, again))
    assert before == chat.state()
    for n in ["!洗牌", "!洗乾淨"]:
        assert "已重新洗牌" in dump(chat(n))
    chat("押100", B)
    chat("開牌")
    r = chat.state()
    t = r["game"]["deadline"]
    assert games.tick(r, t - 5)
    assert not games.tick(r, t - 4)
    assert "逾時" in dump(games.tick(r, t))
    assert not games.tick(r, t + 1)
    assert "逾時" in dump(chat("!收牌"))
    chat("!下莊")
    assert ledger.balances(chat.state())[B, A] == 100


def test_score():
    assert games.score("推", [0.5, 0.5])[0] > games.score("推", [9, 9])[0]
    assert games.score("推", [3, 7])[0] == 0
    assert games.score("牛", [[v, "♠"] for v in (10, 11, 12, 3, 7)])[2] == 3
    assert games.score("牛", [[v, "♠"] for v in (10, 11, 12, 3, 6)])[2] == 2


@pytest.mark.parametrize(
    ("mode", "game", "count"),
    [("推", "玩推", 2), ("牛", "玩牛", 5)],
)
def test_deal_before_reveal_and_resume(chat, mode, game, count):
    chat("開通")
    chat(game)
    chat("押100", B)
    chat("押100", C)
    first = chat("開牌")
    left = games.TOTAL[mode] - 3 * count
    assert f"剩 {left} 張" in dump(first)
    assert len(first) == 1 and "20 秒" in dump(first)
    assert first[0]["contents"]["hero"]["type"] == "video"
    pending = chat.state()["game"]["hands"]
    assert len(pending) == 2 and len(pending[B]) == count
    emitted = chat("開牌", C)
    assert games.score(mode, pending[C])[1] in emitted[0]["altText"]
    assert emitted[0]["contents"]["hero"]["url"].endswith(
        animation.encode_faces(pending[C], mode) + ".mp4"
    )
    assert all(x["type"] == "flex" for x in emitted)
    assert chat.state()["game"]["hands"] == {B: pending[B]}
    assert "翻過" in dump(chat("開牌", C))
    assert "逾時" in dump(chat("收牌"))
    assert "hands" not in chat.state()["game"]
    assert f"剩 {left} 張" in dump(chat("牌數"))
    pack = chat.state()["game"]["cards"]
    chat("洗牌")
    assert sorted(chat.state()["game"]["cards"]) == sorted(pack)
    chat("下莊")
    assert f"剩 {left} 張" in dump(chat(game, B))
    assert sorted(chat.state()["game"]["cards"]) == sorted(pack)


def test_trial_keeps_a_real_pack(chat):
    chat("開通")
    for i in range(1, 11):
        out = chat("推筒子")
        assert f"已發 {i * 4} · 剩 {40 - i * 4} 張" in dump(out)
    assert "第 2 副" in dump(chat("推筒子"))
    assert "剩 36 張" in dump(chat("玩推"))
    assert "剩 36 張" in dump(chat("牌數"))


def test_sound_is_a_one_time_upgrade(chat):
    chat("開通")

    def previous(db):
        old = db["groups"][G]
        old["sound"] = False
        old.pop("sound_version", None)

    bot.store.mutate(previous)
    assert "-quiet" not in chat("骰子")[0]["contents"]["hero"]["url"]
    chat("音效關")
    assert chat("骰子")[0]["contents"]["hero"]["url"].endswith("-quiet.mp4")
    assert chat("試牌")[0]["contents"]["hero"]["url"].endswith("-quiet.mp4")
    assert "限擁有者" in dump(chat("音效開", B))
    assert not chat.state()["sound"]
    assert [x["type"] for x in chat("音效開")] == ["text"]
    assert "-quiet" not in chat("試牌")[0]["contents"]["hero"]["url"]


def test_replay_does_not_trigger_an_action_or_change_state(chat):
    chat("開通")
    chat("玩牛")
    chat("押100", B)
    chat("開牌")
    reply = chat("開牌", B)
    assert [item["type"] for item in reply] == ["flex", "flex"]
    hero = reply[0]["contents"]["hero"]
    assert "action" not in hero
    chat("下莊")
    state = chat.state()
    path = hero["url"].removeprefix(views.BASE)
    res = chat.client.get(path)
    assert res.status_code == 200
    repeated = chat.client.get(path)
    assert repeated.data == res.data
    assert chat.state() == state


def test_net_and_repayments_by_room(chat):
    chat("開通")
    chat("記 A 欠 B 100")
    assert "雙方已結清" in dump(chat("記 B A 100"))
    assert "已結清" in chat("查帳")[0]["altText"]
    chat("記 A B 100")
    assert "B 尚欠 A 100" in dump(chat("記 B A 200"))
    assert "還款方向相反" in dump(chat("還 A B 50"))
    assert "未扣款" in dump(chat("還 B A 101"))
    assert "B 尚欠 A 60" in dump(chat("還 B A 40"))
    assert len(chat.state()["ledger"]) == 5
    other = "other-room"
    chat("開通", gid=other)
    chat("記 A B 60", gid=other)
    assert "B 欠 A　60" in dump(chat("查帳"))
    assert "A 欠 B　60" in dump(chat("查帳", gid=other))
    assert "雙方已結清" in dump(chat("還 B A 60"))


def test_games_and_manual_names_share_balances():
    r = room()
    ledger.record(r, False, "乙 甲 100", {})
    r["names"] = {A: "甲", B: "乙"}
    r["game"] = games.new("推", A)
    r["game"]["net"][B] = 200
    assert "莊家尚欠你 100" in dump(games.finish(r))
    assert dict(ledger.balances(r)) == {(A, B): 100}
    r["game"] = games.new("牛", B)
    r["game"]["net"][A] = 100
    assert "雙方已結清" in dump(games.finish(r))
    assert not ledger.balances(r)
    assert len(r["ledger"]) == 3


def test_history_pages(chat):
    chat("開通")
    for i in range(7):
        chat(f"記 甲 乙 10 收據{i}")
    msg = chat("查帳")
    assert "甲 欠 乙　70" in dump(msg) and "收據" not in dump(msg)
    recent = chat("明細")
    assert "收據6" in dump(recent) and "收據0" not in dump(recent)
    assert "收據0" in dump(chat("明細 2"))


def test_control_and_backup(chat):
    chat("開通")
    chat("記 小明 小紅 100")
    chat("骰子", gid=None)
    assert chat.ctrl("get_status", pwd="wrong").status_code == 403
    assert chat.ctrl("get_status").json["active_groups"] == [G]
    bot.send.reset_mock()
    assert chat.ctrl("broadcast", {"message": "測試"}).status_code == 200
    assert bot.send.call_count == 1 and bot.send.call_args.args[0] == G
    assert "私訊" in dump(chat("備份"))
    url = chat("備份", gid=None)[0]["text"].split("\n")[-1]
    token = url.split("/")[-1]
    data = chat.client.get("/backup/" + token).data.decode()
    assert "小明" not in data
    assert chat.client.get("/backup/" + token).status_code == 404
    payload = {"backup": data, "confirm": "RESTORE"}
    assert chat.ctrl("restore", payload).status_code == 409
    bot.store.mutate(lambda db: db["groups"].clear())
    assert chat.ctrl("restore", payload).status_code == 200
    assert chat.state()["ledger"][0][2] == 100


def test_verified_member_photo(monkeypatch):
    monkeypatch.setenv("CHANNEL_ACCESS_TOKEN", "fixture")
    response = Mock()
    monkeypatch.setattr(club.requests, "get", lambda *a, **kw: response)
    photo = "https://profile.line-scdn.net/abc"
    profile = {"userId": A, "displayName": "小明", "pictureUrl": photo}
    response.json.return_value = profile
    assert club.member(G, A) == ("小明", photo)
    assert club.member(G, B) is None
    profile["pictureUrl"] = "https://profile.line-scdn.net.example.com/abc"
    assert club.member(G, A) == ("小明", None)
    profile.pop("pictureUrl")
    assert club.member(G, A) == ("小明", None)


def test_club_membership_and_one_time_ticket(chat, monkeypatch):
    monkeypatch.setattr(club, "bot_id", lambda: "@fixture")
    monkeypatch.setattr(
        club,
        "member",
        lambda gid, uid: {
            A: ("小明", "https://profile.line-scdn.net/abc"),
            B: ("眾人", None),
        }.get(uid),
    )
    chat("開通")
    assert "oaMessage" in dump(chat("遊戲廳"))
    code = next(iter(bot.store.read()["invites"]))
    assert "成員資格" in dump(chat("入桌 " + code, C, None))
    assert "私訊" in dump(chat("入桌 " + code, B))
    assert "限擁有者" in dump(chat("網頁關", B))

    def send(token, op, expect=200, **values):
        res = chat.client.post(
            "/club/api",
            json={"op": op, **values},
            headers={"Authorization": "Bearer " + token},
        )
        assert res.status_code == expect, res.json
        return res.json

    def visit(uid):
        reply = chat("入桌 " + code, uid, None)
        key = reply[0]["contents"]["footer"]["contents"][0]["contents"][0]["action"][
            "uri"
        ].split("#ticket=")[1]
        out = send("", "ticket", key=key)
        send("", "ticket", 401, key=key)
        return out["token"]

    a, b = visit(A), visit(B)
    v = send(a, "state")["state"]
    send(a, "open", 409, id=v["id"], round=v["round"], mode="baccarat")
    t = send(a, "open", id=v["id"], round=v["round"], mode="niu")["state"]
    assert [p["name"] for p in t["seats"]] == ["小明", "眾人"]
    assert t["seats"][0]["photo"] == "https://profile.line-scdn.net/abc"
    args = {"id": t["id"], "round": 1}
    assert A not in dump(t) and B not in dump(t)
    send(b, "bet", **args, amount=100)
    send(b, "lock", 409, **args)
    send(a, "lock", **args)
    out = send(a, "deal", **args)
    assert len(out["state"]["private"]) == 5 and not out["state"]["hands"]
    assert not chat.state()["ledger"]
    groups = chat.state()["club"]["pending"]["cards"]
    for token, who in [(b, B), (a, A)]:
        out = send(
            token,
            "confirm",
            **args,
            pick=next(iter(casino.combinations(groups[who])), []),
        )
    send(a, "deal", 409, **args)
    player = send(b, "state")["state"]
    assert player["hands"] == out["state"]["hands"]
    assert player["delta"] == -out["state"]["delta"]
    assert len(chat.state()["ledger"]) == int(bool(player["delta"]))
    assert chat("網頁關")
    send(a, "state", 401)
    send(b, "state", 401)
    assert "已關閉" in dump(chat("遊戲廳"))
    chat("網頁開")
    assert "oaMessage" in dump(chat("遊戲廳"))


def test_weather_commands_and_menu(chat):
    chat("開通")
    for raw, arg in [
        ("天氣", ""),
        ("平鎮天氣", "平鎮"),
        ("今天天氣", ""),
        ("天氣 桃園市平鎮區", "桃園市平鎮區"),
        ("台北天气", "台北"),
    ]:
        assert "查到資料" in dump(chat(raw, B))
        bot.lookup.assert_called_with("天氣", arg)
    assert "查到資料" in dump(
        chat(extra={"type": "postback", "postback": views.action("天氣", "天氣")})
    )
    bot.lookup.assert_called_with("天氣", "")
    assert commands.parse("好喜歡今天的天氣") == ("", "")


def test_solo_is_always_isolated(chat):
    client = chat.client
    assert client.get("/club").status_code == 200
    assert client.get("/club/art/sA.png").status_code == 200
    assert client.get("/club/art/m9.png").status_code == 200
    assert client.get("/club/art/secret.png").status_code == 404
    assert client.post("/club/api", json={"op": "state"}).status_code == 401
    entry = client.post("/club/api", json={"op": "practice"}).json
    before = bot.store.read()
    s = entry["state"]
    for op in ["open", "bet", "next", "close", "roll"]:
        res = client.post(
            "/club/api",
            json={
                "op": op,
                "mode": "niu",
                "id": s["id"],
                "round": s["round"],
                "amount": 100,
            },
            headers={"Authorization": "Bearer " + entry["token"]},
        )
        assert res.status_code == 200, res.json
        s = res.json["state"]
        assert s["practice"]
        if op == "bet":
            assert s["size"] == 52 and s["deal"] and s["left"] == 27
            assert len(s["private"]) == 5 and not s["hands"]
            pick = next(
                iter(
                    casino.combinations(
                        club.demos[entry["token"]][1]["club"]["pending"]["cards"]["me"]
                    )
                ),
                [],
            )
            res = client.post(
                "/club/api",
                json={
                    "op": "confirm",
                    "pick": pick,
                    "id": s["id"],
                    "round": s["round"],
                },
                headers={"Authorization": "Bearer " + entry["token"]},
            )
            assert res.status_code == 200
            s = res.json["state"]
            assert s["finished"] and s["left"] == 27
    assert 1 <= s["roll"] <= 6
    assert before == bot.store.read()


@pytest.mark.parametrize("redis", [False, True])
def test_persistence(tmp_path, redis):
    kwargs = (
        {"client": fakeredis.FakeRedis(decode_responses=True)}
        if redis
        else {"path": tmp_path / "test.db"}
    )
    s = Store(**kwargs)
    s.mutate(lambda db: db["groups"].update({G: room()}))
    assert G in Store(**kwargs).read()["groups"]

    def fail(db):
        db["groups"].clear()
        raise ValueError()

    with pytest.raises(ValueError):
        s.mutate(fail)
    assert G in s.read()["groups"]


def test_retired_game_absent(chat):
    chat("開通")
    for cmd in ("百家樂", "百家乐", "百家樂廳", "百家樂桌", "baccarat"):
        assert not chat(cmd)
    for view in (chat("選單"), chat("牌數"), chat("遊戲廳", gid=None)):
        assert "百家樂" not in dump(view)
    html = chat.client.get("/club").get_data(as_text=True)
    assert "百家樂" not in html and "baccarat" not in html
    assert html.count("data-mode=") == 5


def test_poker_invite(chat, monkeypatch):
    monkeypatch.setattr(club, "bot_id", lambda: "@fixture")
    monkeypatch.setattr(club, "member", lambda gid, uid: ("玩家", None))
    chat("開通")
    assert "game=poker" in dump(chat("德州撲克"))
    assert "game=poker" in dump(chat("德撲", gid=None))
    code = next(iter(bot.store.read()["invites"]))
    assert "?game=poker#ticket=" in dump(chat("入桌 " + code, A, None))


def test_holdem_group_api(chat, monkeypatch):
    import time

    import poker

    chat("開通")
    monkeypatch.setattr(poker.secrets, "choice", lambda order: order[0])
    visits = bot.store.mutate(
        lambda db: {uid: club.session(db, G, uid, time.time()) for uid in (A, B, C)}
    )

    def call(user, op, status=200, **args):
        current = chat.state()["club"]
        res = chat.client.post(
            "/club/api",
            headers={"Authorization": "Bearer " + visits[user]["token"]},
            json={
                "id": current["id"],
                "round": current["round"],
                "seq": current.get("poker", {}).get("seq"),
                "op": op,
                **args,
            },
        )
        assert res.status_code == status
        assert all(uid not in dump(res.json) for uid in (A, B, C))
        return res.json.get("state")

    call(A, "open", mode="poker", buy=200, small=2, big=4)
    call(B, "join")
    own = call(A, "start")
    assert len(own["seats"][0]["cards"]) == 2 and not own["seats"][1]["cards"]
    assert all(not x["cards"] for x in call(C, "state")["seats"])
    call(C, "join", 409)
    call(B, "allin", 409)
    call(A, "raise", amount=36)
    call(A, "close", 409)
    result = call(B, "fold")
    assert result["finished"] and result["seats"][1]["delta"] == -4
    assert chat.state()["ledger"][0][:3] == [B, A, 4]
    call(B, "fold", 409)
    call(A, "close")
    assert len(chat.state()["ledger"]) == 1


def test_half_invite(chat, monkeypatch):
    monkeypatch.setattr(club, "bot_id", lambda: "@fixture")
    monkeypatch.setattr(club, "member", lambda gid, uid: ("玩家", None))
    chat("開通")
    assert "game=half" in dump(chat("10點半"))
    assert "game=half" in dump(chat("十點半", gid=None))
    code = next(iter(bot.store.read()["invites"]))
    assert "?game=half#ticket=" in dump(chat("入桌 " + code, A, None))


@pytest.mark.parametrize(
    "ext,codec", [("webm", "libopus"), ("mp4", "aac"), ("ogg", "libopus")]
)
def test_table_chat_isolated(chat, ext, codec, tmp_path):
    import subprocess
    import time

    import imageio_ffmpeg

    import table_chat

    chat("開通")

    def visit(db):
        return [club.session(db, G, who, time.time()) for who in (A, B)]

    one, two = bot.store.mutate(visit)
    tid = one["state"]["id"]

    def req(who, table=tid, **opts):
        return chat.client.post(
            "/club/chat",
            headers={"Authorization": "Bearer " + who["token"], "X-Table": table},
            **opts,
        )

    assert req(one, "wrong", json={"text": "hi"}).status_code == 403
    assert req({"token": "demo-123"}, json={"text": "hi"}).status_code == 403
    assert req(one, json={"text": " " * 5}).status_code == 400
    assert req(one, json={"text": "a" * 201}).status_code == 400
    assert (
        req(
            one, data=b"invalid voice", content_type="application/octet-stream"
        ).status_code
        == 400
    )
    text = "桌聊測試 <b>123</b>"
    message = req(one, json={"text": text, "name": "fake"})
    assert message.json["items"][0]["me"] and message.json["items"][0]["name"] != "fake"
    assert req(one, json={"text": "spam"}).status_code == 400
    state = chat.client.post(
        "/club/api",
        headers={"Authorization": "Bearer " + two["token"]},
        json={"op": "state"},
    ).json["state"]
    assert (
        state["chat"]["items"][0]["text"] == text
        and not state["chat"]["items"][0]["me"]
    )
    assert A not in dump(state) and B not in dump(state)
    speaker = state["chat"]["items"][0]["speaker"]
    assert speaker == message.json["items"][0]["speaker"]
    assert speaker == next(p for p in state["seats"] if not p["me"])["speaker"]
    assert speaker != next(p for p in state["seats"] if p["me"])["speaker"]
    assert speaker != table_chat.speaker("another", A)
    path = tmp_path / ("sample." + ext)
    subprocess.run(
        [
            imageio_ffmpeg.get_ffmpeg_exe(),
            "-v",
            "error",
            "-i",
            "static/sfx/deal.mp3",
            "-t",
            "1",
            "-c:a",
            codec,
            str(path),
        ],
        check=True,
    )
    res = req(two, data=path.read_bytes(), content_type="application/octet-stream")
    assert res.status_code == 200, res.json
    item = res.json["items"][-1]
    assert item["voice"] and item["me"]
    mid = item["id"]
    voice = req(one, json={"clip": mid})
    assert (
        voice.content_type == "audio/mpeg"
        and len(voice.data) > 2000
        and "no-store" in voice.headers["Cache-Control"]
    )
    assert text not in dump(bot.store.read()) and mid not in dump(bot.store.read())
    assert not table_chat.clip(("another", tid), mid)
    assert not table_chat.clip((G, "another"), mid)
    chat("網頁關")
    assert req(one, json={"clip": mid}).status_code == 403
    table_chat.prune(time.time() + 1000)
    assert not table_chat.clip((G, tid), mid)
