"""Only explicit queries and Thai text are sent to public providers."""

import logging
import os
import re
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from functools import lru_cache

import requests
from bs4 import BeautifulSoup

import tw_weather
from views import JADE, box, label, panel, text

logger = logging.getLogger(__name__)
TZ = timezone(timedelta(hours=8))
GOLD = "https://www.goldlegend.com/tw/price"
LOCAL = "https://99golden.tw/"
BANK = "https://www.findrate.tw/JPY/"
FX = "https://api.frankfurter.dev/v2/rate/JPY/TWD"
GEO = "https://geocoding-api.open-meteo.com/v1/search"
WEATHER = "https://api.open-meteo.com/v1/forecast"
CWA = "https://www.cwa.gov.tw/Data/js/GT/TableData_GT_T_{}.js"
CWA_FORECAST = "https://www.cwa.gov.tw/V8/C/W/Town/MOD/3hr/{}_3hr_PC.html"
CITIES = {
    "台北": (25.0375, 121.5637),
    "新北": (25.012, 121.465),
    "高雄": (22.627, 120.301),
    "台南": (22.999, 120.227),
    "台中": (24.1477, 120.674),
    "桃園": (24.993, 121.301),
    "平鎮": (24.9442, 121.2192),
    "楊梅": (24.907, 121.146),
    "中壢": (24.955, 121.225),
    "新竹": (24.804, 120.971),
    "基隆": (25.128, 121.739),
    "台東": (22.755, 121.15),
    "花蓮": (23.987, 121.601),
    "嘉義": (23.48, 120.45),
    "宜蘭": (24.755, 121.75),
}
ERRORS = (
    requests.RequestException,
    KeyError,
    ValueError,
    IndexError,
    TypeError,
    AttributeError,
    ArithmeticError,
)


def get(url, **params):
    result = requests.get(
        url,
        params=params,
        timeout=(1.5, 2.5)
        if url in (WEATHER, GEO) or url.startswith("https://www.cwa.gov.tw/")
        else (2.5, 4),
        headers={"User-Agent": "LineGroupBot/2.0 (+Taiwan price and weather lookup)"},
    )
    result.raise_for_status()
    result.encoding = "utf-8"
    return result


def gold_primary(html, now):
    soup = BeautifulSoup(html, "html.parser")
    raw = " ".join(soup.stripped_strings)
    stamp = re.search(r'"dateModified"\s*:\s*"([^"]+)"', html)
    if not stamp:
        raise ValueError
    latest = datetime.fromisoformat(stamp[1])
    if not latest.tzinfo or latest > now or latest.astimezone(TZ).date() != now.date():
        raise ValueError
    latest = latest.astimezone(TZ)
    m = re.search(r"今日賣出\s*([\d,]+).*?今日買進\s*([\d,]+)", raw)
    if not m or "新台幣／錢" not in raw:
        raise ValueError
    sell, buy = (int(v.replace(",", "")) for v in m.groups())
    # Also check the actual quote row. A recently edited page can contain old prices.
    row = soup.select_one("td.intl-td-date")
    if not row:
        raise ValueError
    dt = re.search(r"(\d+)月(\d+)日", row.get_text(strip=True))
    if not dt or (int(dt[1]), int(dt[2])) != (now.month, now.day):
        raise ValueError
    vals = [
        v.get_text(strip=True).replace(",", "")
        for v in row.find_next_siblings("td")[:2]
    ]
    if vals != [str(sell), str(buy)] or not 0 < buy <= sell:
        raise ValueError
    return sell, buy, latest.strftime("%H:%M")


def gold_local(html):
    raw = " ".join(BeautifulSoup(html, "html.parser").stripped_strings)
    m = re.search(
        r"桃園黃金牌價\s*([\d-]+)\s*9999\s*黃金條塊賣出\s*([\d,]+).{0,45}?黃金條塊收購\s*([\d,]+)",
        raw,
    )
    if not m or "元起/每錢" not in raw:
        raise ValueError
    return int(m[2].replace(",", "")), int(m[3].replace(",", "")), m[1]


def today_gold():
    def fetch(url):
        r = requests.get(
            url,
            headers={"Cache-Control": "no-cache", "Pragma": "no-cache"},
            timeout=(2.5, 4),
        )
        r.raise_for_status()
        return r.content.decode("utf-8")

    try:
        html = fetch(GOLD)
        now = datetime.now(TZ)
        sell, buy, updated = gold_primary(html, now)
        origin, url, suffix = (
            "黃金價格資訊站 · 銀樓參考價 · " + updated + " 更新",
            GOLD,
            "",
        )
    except ERRORS:
        try:
            sell, buy, date = gold_local(fetch(LOCAL))
            now = datetime.now(TZ)
            if date != now.date().isoformat() or not 0 < buy <= sell:
                raise ValueError
            origin, url, suffix = "久久銀樓桃園店 · 9999 金條 · 今日牌價", LOCAL, " 起"
        except ERRORS:
            return text(
                f"{datetime.now(TZ):%Y/%m/%d}｜查無可確認為今天的每錢金價，請稍後再查。\n"
                + GOLD
            )
    return info(
        f"黃金賣出 · {now:%Y/%m/%d}",
        f"一錢 NT$ {sell:,}{suffix}",
        f"每錢收購 NT$ {buy:,}\n台灣時間 {now:%H:%M:%S} 查詢，以店家成交價為準。",
        origin,
        url,
    )


def bank_quote(html):
    soup = BeautifulSoup(html, "html.parser")
    for table in soup.select("table"):
        header = table.get_text(" ", strip=True)
        if not re.search(r"現[金鈔]買入\s*現[金鈔]賣[出岀]", header):
            continue
        for row in table.select("tr"):
            cells = [c.get_text(strip=True) for c in row.select("td")]
            if len(cells) >= 5 and cells[0] in ("臺灣銀行", "台灣銀行"):
                val = Decimal(cells[2])
                if 0 < val < 2:
                    return val
    raise ValueError("missing cash quote")


def info(tag, title, detail, provider, url):
    return panel(
        "生活查詢    /    " + tag,
        title,
        [detail, label(provider, "xs", JADE, True)],
        [("看資料來源", url), ("回選單", "選單")],
        alt=tag + "｜" + title,
    )


def locate(q):
    q = q.strip().replace("臺", "台") or "平鎮"
    base = re.sub(r"[區市縣]$", "", q)
    if base in CITIES:
        return "桃園" + base if base in ("平鎮", "楊梅", "中壢") else base, *CITIES[
            base
        ]
    if len(q) > 40:
        raise ValueError
    for name in dict.fromkeys((q, q + "市" if len(q) == 2 else q)):
        for p in (
            get(GEO, name=name, language="zh", count=10, countryCode="TW")
            .json()
            .get("results", [])
        ):
            if p["country_code"] == "TW":
                return p["name"], p["latitude"], p["longitude"]
    return None


@lru_cache(maxsize=128)
def query(cmd, q, bucket):
    if cmd == "匯率":
        try:
            price = bank_quote(get(BANK).text)
            detail, source, url = (
                "臺灣銀行 · 現鈔賣出，未含手續費",
                "比率網 · 臺銀牌告",
                BANK,
            )
        except ERRORS:
            data = get(FX).json()
            if data["base"] != "JPY" or data["quote"] != "TWD":
                raise ValueError
            price = Decimal(str(data["rate"]))
            if not 0 < price < 2:
                raise ValueError
            detail, source, url = (
                "市場參考匯率，非銀行現鈔賣價",
                "Frankfurter · " + data["date"],
                FX,
            )
        return info(
            "日圓換算",
            f"1 日圓 ≈ {price} 台幣",
            detail + f"\n一萬日圓約 NT$ {price * 10000:,.0f}",
            source,
            url,
        )
    return weather(q)


def weather_card(
    title, detail, provider, url, rain, wind, start, hours, wind_now=False
):
    def reading(value, maximum, unit):
        try:
            num = float(value)
        except (TypeError, ValueError):
            return "暫無資料"
        if isinstance(value, bool) or not 0 <= num <= maximum:
            return "暫無資料"
        return f"{round(num, 1):g}{unit}"

    def tile(name, value, when, color):
        return box(
            "vertical",
            [
                label(name, "sm", JADE, True),
                label(value, "lg", bold=True),
                label(when, "xs", "#45635F"),
            ],
            flex=1,
            paddingAll="10px",
            cornerRadius="12px",
            backgroundColor=color,
            spacing="xs",
        )

    end = start + timedelta(hours=hours)
    period = f"{start:%H:%M}–{end:%H:%M}"
    rain = reading(rain, 100, "%")
    wind = reading(wind, 150, " m/s")
    row = box(
        "horizontal",
        [
            tile("降雨機率", rain, period, "#E4F2FE"),
            tile("風速", wind, "目前" if wind_now else period, "#E1F4ED"),
        ],
        spacing="sm",
    )
    return panel(
        "生活查詢    /    台灣天氣",
        title,
        [detail, row, label(provider + " · 台灣時間", "xs", JADE, True)],
        [("看資料來源", url), ("回選單", "選單")],
        alt=f"台灣天氣｜{title} · {period} 降雨機率 {rain} · {'目前' if wind_now else '預報'}風速 {wind}",
    )


def meteo(pos):
    loc, lat, lon = pos
    data = get(
        WEATHER,
        latitude=lat,
        longitude=lon,
        current="temperature_2m,weather_code,wind_speed_10m",
        hourly="precipitation_probability",
        forecast_hours=3,
        wind_speed_unit="ms",
        timezone="Asia/Taipei",
    ).json()
    now = data["current"]
    clock = datetime.now(TZ)
    at = datetime.fromisoformat(now["time"])
    if not at.tzinfo:
        at = at.replace(tzinfo=TZ)
    if not -timedelta(minutes=5) <= clock - at <= timedelta(hours=2):
        raise ValueError("stale weather")
    temp = float(now["temperature_2m"])
    if not -40 <= temp <= 60:
        raise ValueError("invalid temperature")
    code = now["weather_code"]
    if not isinstance(code, int) or not 0 <= code <= 99:
        raise ValueError("invalid weather code")
    sky = (
        "晴朗"
        if code == 0
        else "多雲"
        if code <= 3
        else "有霧"
        if code <= 48
        else "下雪"
        if 71 <= code <= 77 or code in (85, 86)
        else "雷雨"
        if code >= 95
        else "有雨"
    )
    # Open-Meteo labels each probability with the END of the preceding hour.
    start = clock.replace(minute=0, second=0, microsecond=0)
    end = (start + timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")
    hourly = data.get("hourly") or {}
    try:
        rain = hourly["precipitation_probability"][hourly["time"].index(end)]
    except (KeyError, ValueError, IndexError, TypeError, AttributeError):
        rain = None
    wind = now.get("wind_speed_10m")
    if data.get("current_units", {}).get("wind_speed_10m", "m/s") != "m/s":
        wind = None
    return weather_card(
        f"{loc}   {temp:g}°C",
        sky + f"  ·  {at.astimezone(TZ):%Y-%m-%d %H:%M}",
        "Open-Meteo",
        "https://open-meteo.com/",
        rain,
        wind,
        start,
        1,
        wind_now=True,
    )


def cwa(town):
    data = get(CWA.format(town.county_id)).text
    title, detail = tw_weather.conditions(data, town, datetime.now(TZ))
    try:
        html = get(CWA_FORECAST.format(town.code)).text
        start, rain, wind = tw_weather.forecast(html, datetime.now(TZ))
    except ERRORS as exc:
        logger.warning("CWA forecast unavailable (%s)", type(exc).__name__)
        now = datetime.now(TZ)
        start, rain, wind = now.replace(hour=now.hour // 3 * 3, minute=0), None, None
    return weather_card(title, detail, "中央氣象署", town.url, rain, wind, start, 3)


def weather(q):
    matches = tw_weather.towns(q)
    if len(matches) > 1:
        options = "、".join(t.full for t in matches)
        return text(
            f"有多個同名地區，請加上縣市，例如「天氣{matches[0].full}」。\n{options}"
        )
    if not matches:
        pos = locate(q)
        if pos is None:
            return text("找不到這個台灣地點，請加上縣市或區名，例如「天氣台北市」。")
        return meteo(pos)

    town = matches[0]
    key = tw_weather.normalize(q) or "平鎮"
    base = key.removesuffix("市").removesuffix("縣")
    label = town.county
    if town.county == "桃園市" and town.name in ("平鎮區", "楊梅區", "中壢區"):
        base = town.name[:-1]
        label = town.full
    coords = CITIES.get(base) if key not in ("新竹縣", "嘉義縣") else None
    try:
        if coords:
            return meteo((label, *coords))
        return cwa(town)
    except ERRORS as exc:
        logger.warning(
            "Weather %s unavailable (%s, HTTP %s)",
            "Open-Meteo" if coords else "CWA",
            type(exc).__name__,
            getattr(getattr(exc, "response", None), "status_code", "-"),
        )
    try:
        if coords:
            return cwa(town)
        pos = locate(town.name) if len(tw_weather.towns(town.name)) == 1 else None
        if pos:
            return meteo((town.full, *pos[1:]))
    except ERRORS as exc:
        logger.warning("Weather fallback unavailable (%s)", type(exc).__name__)
    # Keep failures out of the five-minute success cache.
    raise WeatherUnavailable(town.url)


class WeatherUnavailable(Exception):
    pass


def translate(q, thai):
    if not q or len(q.encode()) > 500:
        return text(
            "請輸入一小段文字，例如「泰 你好」或「中 สวัสดี」。一次最多 500 位元組。"
        )
    src, dst = ("zh-TW", "th") if thai else ("th", "zh-TW")
    common = {
        "你好": "สวัสดี",
        "謝謝": "ขอบคุณ",
        "สวัสดี": "你好",
        "สวัสดีครับ": "你好",
        "สวัสดีค่ะ": "你好",
        "ขอบคุณ": "謝謝",
    }
    value = common.get(q)
    if not value:
        key = os.getenv("GOOGLE_TRANSLATE_KEY")
        if key:
            r = requests.post(
                "https://translation.googleapis.com/language/translate/v2",
                headers={"X-Goog-Api-Key": key},
                json={"q": q, "target": dst, "format": "text"},
                timeout=5,
            )
            r.raise_for_status()
            value = r.json()["data"]["translations"][0]["translatedText"]
        else:
            data = get(
                "https://api.mymemory.translated.net/get", q=q, langpair=src + "|" + dst
            ).json()
            if str(data["responseStatus"]) != "200" or data.get("quotaFinished"):
                raise ValueError
            value = data["responseData"]["translatedText"]
    if not value or value == q:
        raise ValueError
    return text(("泰文｜" if thai else "中文｜") + value)


def lookup(cmd, q=""):
    try:
        if cmd == "金價":
            return today_gold()
        if cmd in ("泰", "中"):
            return translate(q, cmd == "泰")
        return query(cmd, q, int(time.time() // 300))
    except WeatherUnavailable as exc:
        return text(f"暫時取不到最新天氣，請直接查看中央氣象署的當地天氣。\n{exc}")
    except ERRORS:
        return text(
            ("翻譯" if cmd in ("泰", "中") else cmd)
            + "服務暫時無法取得資料，請稍後再試。"
        )
