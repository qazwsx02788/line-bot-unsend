"""Taiwan town lookup and hourly CWA township conditions."""

import csv
import re
from datetime import timedelta
from pathlib import Path
from typing import NamedTuple

from bs4 import BeautifulSoup


class Town(NamedTuple):
    county_id: str
    county: str
    default: str
    code: str
    name: str

    @property
    def full(self):
        return self.county + self.name

    @property
    def url(self):
        return "https://www.cwa.gov.tw/V8/C/W/Town/Town.html?TID=" + self.code


def normalize(value):
    return re.sub(r"\s+", "", value).translate(
        str.maketrans("臺区县镇乡坜", "台區縣鎮鄉壢")
    )


def _index():
    aliases, counties = {}, {}
    with Path(__file__).with_name("tw_towns.csv").open(encoding="utf8") as src:
        for row in csv.DictReader(src):
            town = Town(
                row["county_id"],
                row["county"],
                row["default_town"],
                row["town_id"],
                row["town"],
            )
            for prefix in ("", town.county, town.county[:-1]):
                for name in (town.name, town.name[:-1]):
                    key = normalize(prefix + name)
                    # Avoid replying to single-character abbreviations such as 東.
                    if len(key) >= 2:
                        aliases.setdefault(key, []).append(town)
            if town.code == town.default:
                counties[normalize(town.county)] = [town]
                counties.setdefault(normalize(town.county[:-1]), [town])
    aliases.update(counties)
    aliases["馬祖"] = aliases["連江縣"]
    return aliases


TOWNS = _index()


def towns(value):
    return TOWNS.get(normalize(value) or "平鎮", [])


def conditions(data, town, now):
    # Only read the named numeric fields, never execute the remote JavaScript.
    stamp = re.search(
        r"GT_Time\s*=\s*\{\s*'C':'(\d\d)/(\d\d)<br>[^']*?<br>(\d\d):(\d\d)'", data
    )
    row = re.search(rf"'{town.code}'\s*:\s*\{{([^{{}}]+)\}}", data)
    if not stamp or not row:
        raise ValueError("missing CWA data")
    month, day, hour, minute = map(int, stamp.groups())
    year = now.year - int(now.month == 1 and month == 12)
    at = now.replace(
        year=year,
        month=month,
        day=day,
        hour=hour,
        minute=minute,
        second=0,
        microsecond=0,
    )
    if not timedelta() <= now - at <= timedelta(hours=2):
        raise ValueError("stale CWA data")
    values = dict(re.findall(r"'(\w+)'\s*:\s*'(-?\d+(?:\.\d+)?)'", row[1]))
    temp = float(values["C_T"])
    if not -40 <= temp <= 60:
        raise ValueError("invalid CWA temperature")
    details = []
    if "C_AT" in values and -60 <= float(values["C_AT"]) <= 80:
        details.append(f"體感 {values['C_AT']}°C")
    if "RH" in values and 0 <= float(values["RH"]) <= 100:
        details.append(f"濕度 {values['RH']}%")
    if "Rain" in values and 0 <= float(values["Rain"]) <= 500:
        details.append(f"雨量 {values['Rain']} mm")
    return f"{town.full}   {temp:g}°C", "\n".join(
        part for part in ("  ·  ".join(details), f"{at:%Y-%m-%d %H:%M}") if part
    )


def forecast(html, now):
    """Use the date and time headers, since forecast cells span multiple hours."""
    soup = BeautifulSoup(html, "html.parser")

    def value(field, header):
        cell = soup.select_one(f'td[headers~="PC3_{field}"][headers~="{header}"]')
        return cell.get_text(strip=True) if cell else ""

    start = now.replace(hour=now.hour // 3 * 3, minute=0, second=0, microsecond=0)
    for at in (start, start + timedelta(hours=3)):
        day = next(
            (
                h
                for h in soup.find_all("th", id=re.compile(r"^PC3_D\d+$"))
                if h.get_text(strip=True).startswith(at.strftime("%m/%d"))
            ),
            None,
        )
        if day is None:
            continue
        header = f"{day['id']}H{at:%H}"

        rain, wind = value("Po", header), value("MS", header)
        if rain or wind:
            return at, rain[:-1] if rain.endswith("%") else None, wind
    raise ValueError("no matching CWA forecast period")
