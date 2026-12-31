from datetime import datetime
from unittest.mock import Mock

import pytest
import requests

import queries as q
import tw_weather as tw


def cwa_data(stamp, temp="21"):
    return (
        "var GT_Time = {'C':'" + stamp.strftime("%m/%d<br>(四)<br>%H:%M") + "'};\n"
        "var GT = {'6801000':{'C_T':'"
        + temp
        + "','C_AT':'24','RH':'70','Rain':'0.5'}};"
    )


def test_taiwan_names():
    all_towns = {t for candidates in tw.TOWNS.values() for t in candidates}
    assert len(all_towns) == 368
    for t in all_towns:
        assert tw.towns(t.full) == [t]
    for name in ["", "平鎮", "桃園平鎮", "桃園市 平鎮區", "平镇区"]:
        assert tw.towns(name)[0].code == "6801000"
    assert tw.towns("嘉義縣") != tw.towns("嘉義市")
    assert tw.towns("新竹縣") != tw.towns("新竹市")
    msg = q.weather("中正區")["text"]
    assert "基隆市中正區" in msg and "臺北市中正區" in msg


def test_cwa_year_and_invalid_readings():
    town = tw.towns("平鎮")[0]
    now = datetime(2027, 1, 1, 0, 15, tzinfo=q.TZ)
    data = cwa_data(datetime(2026, 12, 31, 23))
    title, detail = tw.conditions(data, town, now)
    assert "桃園市平鎮區" in title and "21°C" in title
    assert "2026-12-31 23:00" in detail and "濕度 70%" in detail
    for invalid in [
        data.replace("23:00", "20:00"),
        cwa_data(now, "-99"),
        "bad",
        data.replace("12/31", "01/01"),
    ]:
        with pytest.raises(ValueError):
            tw.conditions(invalid, town, now)


@pytest.mark.parametrize(
    "error", [requests.Timeout(), requests.HTTPError(), ValueError()]
)
def test_default_failover(monkeypatch, error):
    get = Mock(side_effect=[error, Mock(text=cwa_data(datetime.now(q.TZ)))])
    monkeypatch.setattr(q, "get", get)
    reply = q.weather("")
    assert "桃園市平鎮區" in reply["altText"]
    assert "中央氣象署" in str(reply)
    assert get.call_args.args[0] == q.CWA.format("68")


def test_weather_retry(monkeypatch):
    q.query.cache_clear()
    stale = Mock()
    stale.json.return_value = {
        "current": {"time": "2000-01-01T00:00", "temperature_2m": 25, "weather_code": 0}
    }
    fresh = Mock()
    fresh.json.return_value = {
        "current": {
            "time": datetime.now(q.TZ).isoformat(),
            "temperature_2m": 18.5,
            "weather_code": 0,
        }
    }
    get = Mock(side_effect=[stale, requests.Timeout(), fresh])
    monkeypatch.setattr(q, "get", get)
    assert "TID=6801000" in q.lookup("天氣")["text"]
    assert "18.5°C" in q.lookup("天氣")["altText"]
    q.query.cache_clear()
