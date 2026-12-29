import base64
import hmac
import itertools
import json
from unittest.mock import Mock

import fakeredis
import pytest
from cryptography.fernet import Fernet

import app as bot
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
    assert "尚欠 60" in dump(chat("還 @甲 @乙 40"))
    assert "還給 乙 40" in dump(chat("查帳"))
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
    assert len(chat("!推筒子")) == 2
    chat("音效開")
    out = chat("!骰子")
    assert out[1]["type"] == "audio"
    assert chat.client.get("/static/sfx/dice.mp3").status_code == 200
    chat("玩推")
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
