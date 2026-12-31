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
    now = datetime.now(q.TZ)
    get = Mock(
        side_effect=[error, Mock(text=cwa_data(now)), Mock(text=forecast_html(now))]
    )
    monkeypatch.setattr(q, "get", get)
    reply = q.weather("")
    assert "桃園市平鎮區" in reply["altText"]
    assert "中央氣象署" in str(reply)
    assert get.call_args_list[1].args[0] == q.CWA.format("68")
    assert get.call_args.args[0] == q.CWA_FORECAST.format("6801000")
    assert "降雨機率 70%" in reply["altText"] and "預報風速 4 m/s" in reply["altText"]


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


def forecast_html(at):
    hour = at.hour // 3 * 3
    header = f"PC3_D1 PC3_D1H{hour:02d} PC3_D1H{hour + 1:02d} PC3_D1H{hour + 2:02d}"
    return f"""
    <th id="PC3_D1">{at:%m/%d}<br>星期四</th>
    <td headers="PC3_Po PC3_D2 PC3_D2H{hour:02d}">0%</td>
    <td headers="PC3_BF {header}">2</td>
    <td headers="PC3_Po {header}">70%</td>
    <td headers="PC3_MS {header}">4</td>"""


def test_cwa_time_and_units():
    now = datetime(2026, 12, 31, 23, 59, tzinfo=q.TZ)
    start, rain, wind = tw.forecast(forecast_html(now), now)
    assert (start.hour, rain, wind) == (21, "70", "4")
    with pytest.raises(ValueError):
        tw.forecast(forecast_html(now).replace("12/31", "12/28"), now)


def test_cwa_missing_forecast_preserves_observations(monkeypatch):
    monkeypatch.setattr(
        q,
        "get",
        Mock(side_effect=[Mock(text=cwa_data(datetime.now(q.TZ))), requests.Timeout()]),
    )
    card = q.cwa(tw.towns("平鎮")[0])
    assert "21°C" in card["altText"] and "降雨機率 暫無資料" in card["altText"]
    assert "雨量 0.5 mm" in str(card)


@pytest.mark.parametrize(
    "rain,wind,expected_rain,expected_wind",
    [
        (0, 0, "0%", "0 m/s"),
        (65, 3.83, "65%", "3.8 m/s"),
        (None, None, "暫無資料", "暫無資料"),
        (105, -99, "暫無資料", "暫無資料"),
    ],
)
def test_hourly_end_time_at_midnight(
    monkeypatch, rain, wind, expected_rain, expected_wind
):
    now = datetime(2026, 12, 31, 23, 45, tzinfo=q.TZ)
    monkeypatch.setattr(q, "datetime", Mock(wraps=datetime))
    q.datetime.now.return_value = now
    resp = Mock()
    resp.json.return_value = {
        "current": {
            "time": now.isoformat(),
            "temperature_2m": 17,
            "weather_code": 1,
            "wind_speed_10m": wind,
        },
        "current_units": {"wind_speed_10m": "m/s"},
        "hourly": {
            "time": ["2026-12-31T23:00", "2027-01-01T00:00", "2027-01-01T01:00"],
            "precipitation_probability": [44, rain, 32],
        },
    }
    get = Mock(return_value=resp)
    monkeypatch.setattr(q, "get", get)
    card = q.weather("平鎮")
    assert get.call_args.kwargs["wind_speed_unit"] == "ms"
    assert get.call_args.kwargs["hourly"] == "precipitation_probability"
    assert f"23:00–00:00 降雨機率 {expected_rain}" in card["altText"]
    assert f"目前風速 {expected_wind}" in card["altText"]
    cells = card["contents"]["body"]["contents"][1]["contents"]
    assert [tile["contents"][1]["text"] for tile in cells] == [
        expected_rain,
        expected_wind,
    ]
