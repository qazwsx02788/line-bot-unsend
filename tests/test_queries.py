from datetime import datetime, timedelta
from unittest.mock import Mock

import pytest

import queries as q


def page(now):
    return f"""<script>{{"dateModified":"{now.isoformat()}"}}</script>
    <div>今日賣出 14,790 今日買進 14,090 新台幣／錢</div>
    <table><tr><td class="intl-td-date">{now.month}月{now.day}日</td><td>14,790</td><td>14,090</td></tr></table>"""


def test_only_today(monkeypatch):
    now = datetime.now(q.TZ)
    old = now - timedelta(days=1)
    assert q.gold_primary(page(now), now)[:2] == (14790, 14090)
    for p in [
        page(old),
        page(now + timedelta(days=1)),
        page(now).replace("新台幣／錢", "公克"),
        page(now).replace("14,790", "15,790", 1),
        page(old).replace(old.isoformat(), now.isoformat()),
    ]:
        with pytest.raises(ValueError):
            q.gold_primary(p, now)
    get = Mock(return_value=Mock(content=page(now).encode()))
    monkeypatch.setattr(q.requests, "get", get)
    for _ in range(2):
        assert "一錢 NT$ 14,790" in q.lookup("金價")["altText"]
    assert get.call_count == 2
    get.return_value.content = page(old).encode()
    value = q.lookup("金價")["text"]
    assert "14,790" not in value and "今天" in value


def test_gold_backup(monkeypatch):
    day = datetime.now(q.TZ).date()

    def quote(day):
        return f"桃園黃金牌價 {day} 9999 黃金條塊賣出 15,100 （元起/每錢） 9999 黃金條塊收購 14,600".encode()

    get = Mock(return_value=Mock(content=quote(day)))
    monkeypatch.setattr(q.requests, "get", get)
    assert "一錢 NT$ 15,100 起" in q.lookup("金價")["altText"]
    get.return_value.content = quote(day - timedelta(days=1))
    assert "15,100" not in q.lookup("金價")["text"]


def test_weather(monkeypatch):
    assert q.locate("高雄")[0] == "高雄"
    assert q.locate("臺北市")[0] == "台北"
    assert q.locate("")[0] == "桃園平鎮"
    resp = Mock()
    resp.json.return_value = {"results": [{"country_code": "CN", "name": "北城"}]}
    monkeypatch.setattr(q, "get", Mock(return_value=resp))
    assert "找不到" in q.lookup("天氣", "北城")["text"]


def test_exchange():
    html = "<table><tr><th>現鈔買入</th><th>現鈔賣出</th></tr><tr><td>臺灣銀行</td><td>0.19</td><td>0.20</td><td>0.2</td><td>0.1</td></tr></table>"
    assert str(q.bank_quote(html)) == "0.20"
    with pytest.raises(ValueError):
        q.bank_quote("<title>Challenge</title>")
