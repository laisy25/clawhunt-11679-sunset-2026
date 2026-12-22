#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Deterministic builder for the 2026 sunset dataset used by this problem.

Everything is computed from the public-domain NOAA solar-position equations
(Meeus, "Astronomical Algorithms", as published in the NOAA Solar Calculator
spreadsheet).  No observation records, no third-party data, no network access.

Run:
    python input/generate.py            # rebuild input/data/*
    python input/generate.py --check    # rebuild in memory and compare to disk

Outputs (UTF-8, LF):
    input/data/cities.json
    input/data/solar-terms.json
    input/data/sunset-2026.csv
"""
from __future__ import annotations

import csv
import io
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"

# ---------------------------------------------------------------------------
# Cities: three latitudes on the same UTC+8 clock, so latitude is the story.
# ---------------------------------------------------------------------------
CITIES = [
    {
        "id": "shanghai",
        "name": "上海",
        "name_en": "Shanghai",
        "lat": 31.2304,
        "lon": 121.4737,
        "tz": 8,
        "tz_label": "UTC+8",
        "color": "#F7B267",
        "lat_label": "31.2°N",
    },
    {
        "id": "harbin",
        "name": "哈尔滨",
        "name_en": "Harbin",
        "lat": 45.8038,
        "lon": 126.5349,
        "tz": 8,
        "tz_label": "UTC+8",
        "color": "#8ECAE6",
        "lat_label": "45.8°N",
    },
    {
        "id": "sanya",
        "name": "三亚",
        "name_en": "Sanya",
        "lat": 18.2528,
        "lon": 109.5119,
        "tz": 8,
        "tz_label": "UTC+8",
        "color": "#EF7C8E",
        "lat_label": "18.3°N",
    },
]

YEAR = 2026
# 2026 is not a leap year: 365 days, day-of-year 1 == 2026-01-01.
DAYS_IN_YEAR = 365

# 2026 solar terms (Beijing time, UTC+8), from the standard ephemeris:
#   春分 2026-03-20 22:46, 夏至 2026-06-21 16:24,
#   秋分 2026-09-23 08:05, 冬至 2026-12-21 20:50.
SOLAR_TERMS = [
    {"id": "vernal", "name": "春分", "date": "2026-03-20", "day": 79,
     "note": "太阳直射赤道，全球昼夜等长"},
    {"id": "summer", "name": "夏至", "date": "2026-06-21", "day": 172,
     "note": "太阳直射北回归线，北半球昼最长"},
    {"id": "autumn", "name": "秋分", "date": "2026-09-23", "day": 266,
     "note": "太阳再次直射赤道，全球昼夜等长"},
    {"id": "winter", "name": "冬至", "date": "2026-12-21", "day": 355,
     "note": "太阳直射南回归线，北半球昼最短"},
]

SUNRISE_ZENITH = 90.833  # degrees: geometric horizon + standard refraction + solar radius
CSV_COLUMNS = [
    "city", "date", "day", "sunrise", "sunset", "solar_noon",
    "day_length_minutes", "equation_of_time_minutes", "declination_deg",
]


# ---------------------------------------------------------------------------
# NOAA / Meeus solar position
# ---------------------------------------------------------------------------
def _julian_day(y: int, m: int, d: int, hour_utc: float = 0.0) -> float:
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    return math.floor(365.25 * (y + 4716)) + math.floor(30.6001 * (m + 1)) + d + b - 1524.5 + hour_utc / 24.0


def solar_noon_parameters(y: int, m: int, d: int, lon: float, tz: int):
    """Return (equation_of_time_minutes, declination_degrees, solar_noon_minutes).

    Evaluated at 12:00 local standard time (the usual NOAA daily convention).
    `lon` is positive east; `tz` is the UTC offset in hours.
    """
    hour_utc = 12.0 - tz
    jd = _julian_day(y, m, d, hour_utc)
    t = (jd - 2451545.0) / 36525.0

    l0 = (280.46646 + t * (36000.76983 + t * 0.0003032)) % 360.0
    m_anom = 357.52911 + t * (35999.05029 - 0.0001537 * t)
    ecc = 0.016708634 - t * (0.000042037 + 0.0000001267 * t)

    m_rad = math.radians(m_anom)
    c = (
        math.sin(m_rad) * (1.914602 - t * (0.004817 + 0.000014 * t))
        + math.sin(2 * m_rad) * (0.019993 - 0.000101 * t)
        + math.sin(3 * m_rad) * 0.000289
    )
    true_lon = l0 + c
    omega = 125.04 - 1934.136 * t
    app_lon = true_lon - 0.00569 - 0.00478 * math.sin(math.radians(omega))

    eps0 = 23.0 + (26.0 + (21.448 - t * (46.815 + t * (0.00059 - t * 0.001813))) / 60.0) / 60.0
    eps = eps0 + 0.00256 * math.cos(math.radians(omega))

    decl = math.degrees(math.asin(math.sin(math.radians(eps)) * math.sin(math.radians(app_lon))))

    y_var = math.tan(math.radians(eps / 2.0)) ** 2
    l0_rad = math.radians(l0)
    eot = 4.0 * math.degrees(
        y_var * math.sin(2 * l0_rad)
        - 2 * ecc * math.sin(m_rad)
        + 4 * ecc * y_var * math.sin(m_rad) * math.cos(2 * l0_rad)
        - 0.5 * y_var * y_var * math.sin(4 * l0_rad)
        - 1.25 * ecc * ecc * math.sin(2 * m_rad)
    )
    solar_noon = 720.0 - 4.0 * lon - eot + tz * 60.0
    return eot, decl, solar_noon


def day_record(city: dict, day: int) -> dict:
    """Compute one row for a city and a day-of-year (1..365)."""
    d = date(YEAR, 1, 1) + timedelta(days=day - 1)
    eot, decl, solar_noon = solar_noon_parameters(d.year, d.month, d.day, city["lon"], city["tz"])
    lat_rad = math.radians(city["lat"])
    decl_rad = math.radians(decl)
    cos_ha = (
        math.cos(math.radians(SUNRISE_ZENITH)) / (math.cos(lat_rad) * math.cos(decl_rad))
        - math.tan(lat_rad) * math.tan(decl_rad)
    )
    cos_ha = max(-1.0, min(1.0, cos_ha))
    ha = math.degrees(math.acos(cos_ha))
    sunrise_exact = solar_noon - 4.0 * ha
    sunset_exact = solar_noon + 4.0 * ha

    sunrise_min = int(round(sunrise_exact))
    sunset_min = int(round(sunset_exact))
    noon_min = int(round(solar_noon))
    # normalise negative zero so CSV / JS toFixed() / tests agree on "0.0"
    eot_r = round(eot, 1)
    if eot_r == 0:
        eot_r = 0.0
    decl_r = round(decl, 2)
    if decl_r == 0:
        decl_r = 0.0
    return {
        "city": city["id"],
        "date": d.isoformat(),
        "day": day,
        "sunrise": _hhmm(sunrise_min),
        "sunset": _hhmm(sunset_min),
        "solar_noon": _hhmm(noon_min),
        "sunrise_minutes": sunrise_min,
        "sunset_minutes": sunset_min,
        "solar_noon_minutes": noon_min,
        "day_length_minutes": sunset_min - sunrise_min,
        "equation_of_time_minutes": eot_r,
        "declination_deg": decl_r,
    }


def _hhmm(minutes: int) -> str:
    minutes = int(minutes) % 1440
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def build() -> dict:
    """Build the complete dataset in memory."""
    rows = []
    for city in CITIES:
        for day in range(1, DAYS_IN_YEAR + 1):
            rows.append(day_record(city, day))
    return {
        "year": YEAR,
        "days": DAYS_IN_YEAR,
        "cities": CITIES,
        "solar_terms": SOLAR_TERMS,
        "rows": rows,
    }


# ---------------------------------------------------------------------------
# Derived facts (also the tie-break rules stated in the brief / data README)
# ---------------------------------------------------------------------------
def extremes(rows: list[dict]) -> dict:
    """Return earliest/latest sunset and shortest/longest day per city.

    Tie-break rules (must match the app and tests):
      * earliest sunset: minimum sunset minute, first date wins;
      * latest sunset:   maximum sunset minute, last date wins;
      * longest day:     maximum day length, first date wins;
      * shortest day:    minimum day length, first date wins.
    """
    by_city: dict[str, list[dict]] = {}
    for r in rows:
        by_city.setdefault(r["city"], []).append(r)
    out = {}
    for cid, items in by_city.items():
        items = sorted(items, key=lambda r: r["day"])
        earliest = min(items, key=lambda r: (r["sunset_minutes"], r["day"]))
        latest = max(items, key=lambda r: (r["sunset_minutes"], r["day"]))
        longest = max(items, key=lambda r: (r["day_length_minutes"], -r["day"]))
        shortest = min(items, key=lambda r: (r["day_length_minutes"], r["day"]))
        out[cid] = {
            "earliest_sunset": {"day": earliest["day"], "date": earliest["date"], "time": earliest["sunset"]},
            "latest_sunset": {"day": latest["day"], "date": latest["date"], "time": latest["sunset"]},
            "longest_day": {"day": longest["day"], "date": longest["date"], "minutes": longest["day_length_minutes"]},
            "shortest_day": {"day": shortest["day"], "date": shortest["date"], "minutes": shortest["day_length_minutes"]},
        }
    return out


def to_csv(rows: list[dict]) -> str:
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLUMNS)
    for r in rows:
        w.writerow([
            r["city"], r["date"], r["day"], r["sunrise"], r["sunset"], r["solar_noon"],
            r["day_length_minutes"], f'{r["equation_of_time_minutes"]:.1f}', f'{r["declination_deg"]:.2f}',
        ])
    return buf.getvalue()


def files(data: dict) -> dict[str, str]:
    return {
        "cities.json": json.dumps(data["cities"], ensure_ascii=False, indent=2) + "\n",
        "solar-terms.json": json.dumps(data["solar_terms"], ensure_ascii=False, indent=2) + "\n",
        "sunset-2026.csv": to_csv(data["rows"]),
    }


def main(argv: list[str]) -> int:
    data = build()
    out = files(data)
    if "--check" in argv:
        bad = []
        for name, text in out.items():
            p = DATA_DIR / name
            if not p.exists() or p.read_text("utf8") != text:
                bad.append(name)
        if bad:
            print("OUT OF DATE: " + ", ".join(bad))
            return 1
        print(f"OK: {len(data['rows'])} rows reproducible from formulas")
        return 0
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    for name, text in out.items():
        (DATA_DIR / name).write_text(text, encoding="utf8", newline="\n")
    ext = extremes(data["rows"])
    print(f"wrote {len(data['rows'])} rows ({len(CITIES)} cities x {DAYS_IN_YEAR} days)")
    for cid, e in ext.items():
        print(f"  {cid}: earliest sunset {e['earliest_sunset']['date']} {e['earliest_sunset']['time']}; "
              f"latest {e['latest_sunset']['date']} {e['latest_sunset']['time']}; "
              f"longest day {e['longest_day']['date']} {e['longest_day']['minutes']}m; "
              f"shortest {e['shortest_day']['date']} {e['shortest_day']['minutes']}m")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
