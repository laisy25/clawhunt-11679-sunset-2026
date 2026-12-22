#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Static design mock for 「日落之前 · 2026」.

This script is the design reference, NOT the reference implementation: it draws
one fixed frame (上海 · 2026-06-21 · 夏至) as plain SVG + HTML, using the same
input data and the design tokens in design.css, and exports:

    input/design/design-desktop.png   (1440 wide, full page)
    input/design/design-mobile.png    (390 wide, full page)

It has no playback, no state, no exports, no interactions.  The runnable
reference lives in reference/ and implements the full brief.

    python input/design/make_design.py
"""
from __future__ import annotations

import csv
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
DATA = ROOT / "input" / "data"

YEAR = 2026
DAYS = 365
Y_MIN, Y_MAX = 930, 1180
MONTH_STARTS = [1, 32, 60, 91, 121, 152, 182, 213, 244, 274, 305, 335]
SERIF = "&quot;Noto Serif SC&quot;,&quot;Songti SC&quot;,&quot;STSong&quot;,&quot;SimSun&quot;,Georgia,serif"
SANS = "&quot;PingFang SC&quot;,&quot;Microsoft YaHei&quot;,&quot;Segoe UI&quot;,system-ui,sans-serif"
INK, MUTED, FAINT = "#F6F0E4", "#A7AFD0", "#6F78A2"
SUN, AMBER = "#FFB454", "#FFD27A"
CITY_COLORS = {"shanghai": "#F7B267", "harbin": "#8ECAE6", "sanya": "#EF7C8E"}

# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------
CITIES = json.loads((DATA / "cities.json").read_text("utf8"))
CITY = {c["id"]: c for c in CITIES}
TERMS = json.loads((DATA / "solar-terms.json").read_text("utf8"))
TERM_BY_DAY = {t["day"]: t for t in TERMS}
ROWS: dict[str, list[dict]] = {c["id"]: [] for c in CITIES}
with (DATA / "sunset-2026.csv").open(encoding="utf8", newline="") as fh:
    for r in csv.DictReader(fh):
        def m(v):
            h, mm = v.split(":")
            return int(h) * 60 + int(mm)
        ROWS[r["city"]].append({
            "day": int(r["day"]), "date": r["date"], "sunrise": m(r["sunrise"]), "sunset": m(r["sunset"]),
            "solar_noon": m(r["solar_noon"]), "day_length": int(r["day_length_minutes"]),
            "eot": float(r["equation_of_time_minutes"]), "declination": float(r["declination_deg"]),
        })


def fmt_hm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def fmt_dur(minutes: int) -> str:
    return f"{minutes // 60} 时 {minutes % 60:02d} 分"


def day_date(day: int) -> date:
    return date(YEAR, 1, 1) + timedelta(days=day - 1)


def fmt_date(day: int) -> str:
    d = day_date(day)
    return f"{d.month}月{d.day}日"


def md(day: int) -> str:
    d = day_date(day)
    return f"{d.month}/{d.day}"


def fmt_range(a: int, b: int) -> str:
    return md(a) if a == b else f"{md(a)}–{md(b)}"


def extremes(cid: str) -> dict:
    rows = ROWS[cid]
    min_s = min(r["sunset"] for r in rows)
    max_s = max(r["sunset"] for r in rows)
    max_d = max(r["day_length"] for r in rows)
    min_d = min(r["day_length"] for r in rows)

    def win(pred):
        ds = [r["day"] for r in rows if pred(r)]
        return ds[0], ds[-1]

    es, ee = win(lambda r: r["sunset"] == min_s)
    ls, le = win(lambda r: r["sunset"] == max_s)
    lgs, lge = win(lambda r: r["day_length"] == max_d)
    shs, she = win(lambda r: r["day_length"] == min_d)
    return {
        "earliest": (es, ee, min_s), "latest": (ls, le, max_s),
        "longest": (lgs, lge, max_d), "shortest": (shs, she, min_d),
    }


EXT = {c["id"]: extremes(c["id"]) for c in CITIES}

# ---------------------------------------------------------------------------
# svg helpers
# ---------------------------------------------------------------------------
def polar(cx, cy, r, deg):
    a = (deg - 90) * math.pi / 180
    return cx + r * math.cos(a), cy + r * math.sin(a)


def arc_path(cx, cy, r, a0, a1):
    x0, y0 = polar(cx, cy, r, a0)
    x1, y1 = polar(cx, cy, r, a1)
    large = 1 if (a1 - a0) > 180 else 0
    return f"M {x0:.2f} {y0:.2f} A {r} {r} 0 {large} 1 {x1:.2f} {y1:.2f}"


def smooth_path(points):
    n = len(points)
    h = [points[i + 1][0] - points[i][0] for i in range(n - 1)]
    d = [(points[i + 1][1] - points[i][1]) / h[i] for i in range(n - 1)]
    m = [0.0] * n
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, n - 1):
        if d[i - 1] * d[i] <= 0:
            m[i] = 0.0
        else:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]
            m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    s = f"M {points[0][0]:.2f} {points[0][1]:.2f}"
    for i in range(n - 1):
        hh = h[i]
        c1x, c1y = points[i][0] + hh / 3, points[i][1] + m[i] * hh / 3
        c2x, c2y = points[i + 1][0] - hh / 3, points[i + 1][1] - m[i + 1] * hh / 3
        s += f" C {c1x:.2f} {c1y:.2f} {c2x:.2f} {c2y:.2f} {points[i + 1][0]:.2f} {points[i + 1][1]:.2f}"
    return s


def catmull_path(points):
    n = len(points)
    s = f"M {points[0][0]:.2f} {points[0][1]:.2f}"
    for i in range(n - 1):
        p0 = points[max(0, i - 1)]
        p1, p2 = points[i], points[i + 1]
        p3 = points[min(n - 1, i + 2)]
        c1x, c1y = p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6
        c2x, c2y = p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6
        s += f" C {c1x:.2f} {c1y:.2f} {c2x:.2f} {c2y:.2f} {p2[0]:.2f} {p2[1]:.2f}"
    return s


def esc(s: str) -> str:
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---------------------------------------------------------------------------
# views (static frame: Shanghai, day 172, single city)
# ---------------------------------------------------------------------------
CITY_ID = "shanghai"
DAY = 172
ROW = ROWS[CITY_ID][DAY - 1]
TERM = TERM_BY_DAY[DAY]
EXT_SH = EXT[CITY_ID]


def dial_svg() -> str:
    cx = cy = 210
    r = 148
    sa, ea = ROW["sunrise"] / 1440 * 360, ROW["sunset"] / 1440 * 360
    p = [f'<svg data-testid="dial-svg" viewBox="0 0 420 420" role="img" aria-label="24 小时日落时钟">']
    p.append('<defs><radialGradient id="dialBg" cx="38%" cy="28%" r="82%">'
             '<stop offset="0%" stop-color="#252E69"/><stop offset="52%" stop-color="#161C48"/><stop offset="100%" stop-color="#0B1030"/></radialGradient>'
             '<linearGradient id="dayGrad" x1="0%" y1="0%" x2="100%" y2="100%">'
             '<stop offset="0%" stop-color="#FFE4AC"/><stop offset="52%" stop-color="#FFB454"/><stop offset="100%" stop-color="#FF7A45"/></linearGradient></defs>')
    p.append(f'<circle cx="{cx}" cy="{cy}" r="200" fill="url(#dialBg)" stroke="rgba(246,240,228,0.12)"/>')
    p.append(f'<circle cx="{cx}" cy="{cy}" r="148" fill="none" stroke="rgba(246,240,228,0.06)" stroke-width="15"/>')
    p.append(f'<circle cx="{cx}" cy="{cy}" r="112" fill="none" stroke="rgba(246,240,228,0.08)" stroke-dasharray="1 6"/>')
    for h in range(24):
        a = h * 15
        major = h % 6 == 0
        x1, y1 = polar(cx, cy, 183 if major else 190, a)
        x2, y2 = polar(cx, cy, 200, a)
        p.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{"rgba(246,240,228,0.55)" if major else "rgba(246,240,228,0.20)"}" stroke-width="{2 if major else 1.3}" stroke-linecap="round"/>')
    for hh in (0, 6, 12, 18):
        x, y = polar(cx, cy, 127, hh * 15)
        p.append(f'<text x="{x:.1f}" y="{y + 4:.1f}" text-anchor="middle" font-family="{SANS}" font-size="11.5" fill="rgba(167,175,208,0.82)" letter-spacing="1">{hh:02d}:00</text>')
    p.append(f'<path d="{arc_path(cx, cy, r, ea, sa + 360)}" fill="none" stroke="#2C3468" stroke-width="14" stroke-linecap="round"/>')
    p.append(f'<path d="{arc_path(cx, cy, r, sa, ea)}" fill="none" stroke="url(#dayGrad)" stroke-width="14" stroke-linecap="round"/>')
    sx, sy = polar(cx, cy, r, sa)
    ex, ey = polar(cx, cy, r, ea)
    p.append(f'<circle cx="{sx:.2f}" cy="{sy:.2f}" r="5.4" fill="#0B1030" stroke="{AMBER}" stroke-width="2.2"/>')
    p.append(f'<circle cx="{ex:.2f}" cy="{ey:.2f}" r="6" fill="{SUN}" stroke="#0B1030" stroke-width="2"/>')
    rays = ""
    for k in range(8):
        ra = k * 45 * math.pi / 180
        rays += (f'<line x1="{math.cos(ra) * 12:.1f}" y1="{math.sin(ra) * 12:.1f}" x2="{math.cos(ra) * 16.5:.1f}" y2="{math.sin(ra) * 16.5:.1f}" '
                 f'stroke="{SUN}" stroke-width="2" stroke-linecap="round" opacity="0.85"/>')
    p.append(f'<g transform="translate({ex:.2f} {ey:.2f})"><circle r="24" fill="{SUN}" opacity="0.13"/><circle r="13" fill="{SUN}" opacity="0.18"/>{rays}'
             f'<circle r="7.5" fill="#FFE1A1"/><circle r="7.5" fill="none" stroke="{SUN}" stroke-width="1.6"/></g>')
    p.append(f'<text x="{cx}" y="178" text-anchor="middle" font-family="{SERIF}" font-size="27" font-weight="600" fill="{INK}" letter-spacing="2">{esc(fmt_date(DAY))}</text>')
    p.append(f'<text x="{cx}" y="202" text-anchor="middle" font-family="{SANS}" font-size="12" fill="{SUN}" letter-spacing="4">{esc(TERM["name"])}</text>')
    p.append(f'<text x="{cx}" y="230" text-anchor="middle" font-family="{SANS}" font-size="10.5" fill="{FAINT}" letter-spacing="3">昼 长</text>')
    p.append(f'<text x="{cx}" y="261" text-anchor="middle" font-family="{SERIF}" font-size="29" font-weight="600" fill="{INK}" letter-spacing="1">{esc(fmt_dur(ROW["day_length"]))}</text>')
    p.append('</svg>')
    return "".join(p)


def chart_svg(narrow: bool) -> str:
    if narrow:
        W, H, x0, x1, y0, y1, font = 380, 292, 38, 366, 26, 244, 11
        yticks, month_step = [960, 1020, 1080, 1140], 2
    else:
        W, H, x0, x1, y0, y1, font = 760, 340, 58, 736, 38, 292, 10.5
        yticks, month_step = [930, 960, 990, 1020, 1050, 1080, 1110, 1140, 1170], 1

    def X(day):
        return x0 + (day - 1) / (DAYS - 1) * (x1 - x0)

    def Y(minutes):
        return y0 + (Y_MAX - minutes) / (Y_MAX - Y_MIN) * (y1 - y0)

    p = [f'<svg data-testid="chart-svg" viewBox="0 0 {W} {H}" role="img" aria-label="2026 年上海日落时刻曲线">']
    p.append('<defs><linearGradient id="chartFill" x1="0" y1="0" x2="0" y2="1">'
             '<stop offset="0%" stop-color="#FFB454" stop-opacity="0.30"/><stop offset="55%" stop-color="#FF8A4C" stop-opacity="0.10"/>'
             '<stop offset="100%" stop-color="#FF8A4C" stop-opacity="0"/></linearGradient></defs>')
    p.append(f'<rect x="{x0}" y="{y0}" width="{x1 - x0}" height="{y1 - y0}" fill="rgba(246,240,228,0.025)" rx="6"/>')
    for v in yticks:
        yy = Y(v)
        p.append(f'<line x1="{x0}" y1="{yy:.2f}" x2="{x1}" y2="{yy:.2f}" stroke="rgba(246,240,228,0.08)" stroke-dasharray="{"2 5" if narrow else "3 6"}"/>')
        p.append(f'<text x="{x0 - 8}" y="{yy + 3.6:.2f}" text-anchor="end" font-family="{SANS}" font-size="{font}" fill="{FAINT}">{fmt_hm(v)}</text>')
    p.append(f'<line x1="{x0}" y1="{y1}" x2="{x1}" y2="{y1}" stroke="rgba(246,240,228,0.22)"/>')
    for m in range(1, 13):
        if month_step == 2 and m % 2 == 0:
            continue
        mx = X(MONTH_STARTS[m - 1])
        p.append(f'<line x1="{mx:.2f}" y1="{y1}" x2="{mx:.2f}" y2="{y1 + 4}" stroke="rgba(246,240,228,0.22)"/>')
        p.append(f'<text x="{mx:.2f}" y="{y1 + 17}" text-anchor="middle" font-family="{SANS}" font-size="{font}" fill="{FAINT}">{m}月</text>')
    for t in TERMS:
        tx = X(t["day"])
        p.append(f'<line x1="{tx:.2f}" y1="{y0}" x2="{tx:.2f}" y2="{y1}" stroke="rgba(246,240,228,0.17)" stroke-dasharray="2 5"/>')
        label = t["name"] if narrow else f'{t["name"]} {md(t["day"])}'
        anchor = "end" if t["id"] == "winter" else "middle"
        lx = tx - 2 if t["id"] == "winter" else tx
        p.append(f'<text x="{lx:.2f}" y="{y0 - 9}" text-anchor="{anchor}" font-family="{SANS}" font-size="10.5" fill="rgba(246,240,228,0.62)" paint-order="stroke" stroke="#141A3C" stroke-width="3">{esc(label)}</text>')
    pts = [(X(d), Y(ROWS[CITY_ID][d - 1]["sunset"])) for d in range(1, DAYS + 1)]
    line_d = smooth_path(pts)
    area_d = line_d + f" L {pts[-1][0]:.2f} {y1} L {pts[0][0]:.2f} {y1} Z"
    p.append(f'<path d="{area_d}" fill="url(#chartFill)"/>')
    p.append(f'<path d="{line_d}" fill="none" stroke="{CITY_COLORS[CITY_ID]}" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"/>')
    es, ee, ev = EXT_SH["earliest"]
    ls, le, lv = EXT_SH["latest"]
    ey, ly = Y(ev), Y(lv)
    p.append(f'<line x1="{X(es):.2f}" y1="{ey:.2f}" x2="{X(ee):.2f}" y2="{ey:.2f}" stroke="{AMBER}" stroke-width="2"/>')
    p.append(f'<line x1="{X(es):.2f}" y1="{ey - 4:.2f}" x2="{X(es):.2f}" y2="{ey + 4:.2f}" stroke="{AMBER}" stroke-width="2"/>')
    p.append(f'<line x1="{X(ee):.2f}" y1="{ey - 4:.2f}" x2="{X(ee):.2f}" y2="{ey + 4:.2f}" stroke="{AMBER}" stroke-width="2"/>')
    p.append(f'<text x="{x1:.2f}" y="{ey + 17:.2f}" text-anchor="end" font-family="{SANS}" font-size="{10.5 if narrow else 11}" font-weight="600" fill="{AMBER}" paint-order="stroke" stroke="#141A3C" stroke-width="3.5">最早日落 {esc(fmt_range(es, ee))} · {fmt_hm(ev)}</text>')
    p.append(f'<line x1="{X(ls):.2f}" y1="{ly:.2f}" x2="{X(le):.2f}" y2="{ly:.2f}" stroke="#FF9A6B" stroke-width="2"/>')
    p.append(f'<line x1="{X(ls):.2f}" y1="{ly - 4:.2f}" x2="{X(ls):.2f}" y2="{ly + 4:.2f}" stroke="#FF9A6B" stroke-width="2"/>')
    p.append(f'<line x1="{X(le):.2f}" y1="{ly - 4:.2f}" x2="{X(le):.2f}" y2="{ly + 4:.2f}" stroke="#FF9A6B" stroke-width="2"/>')
    p.append(f'<text x="{X(ls):.2f}" y="{ly + 18:.2f}" text-anchor="start" font-family="{SANS}" font-size="{10.5 if narrow else 11}" font-weight="600" fill="#FFB98A" paint-order="stroke" stroke="#141A3C" stroke-width="3.5">最晚日落 {esc(fmt_range(ls, le))} · {fmt_hm(lv)}</text>')
    xd = X(DAY)
    p.append(f'<line x1="{xd:.2f}" y1="{y0}" x2="{xd:.2f}" y2="{y1}" stroke="rgba(246,240,228,0.40)" stroke-dasharray="2 4"/>')
    p.append(f'<circle cx="{xd:.2f}" cy="{Y(ROW["sunset"]):.2f}" r="4.8" fill="{CITY_COLORS[CITY_ID]}" stroke="#10152F" stroke-width="2"/>')
    p.append('</svg>')
    return "".join(p)


def analemma_svg() -> str:
    L = {"w": 420, "h": 320, "x0": 48, "x1": 398, "y0": 22, "y1": 270}
    y_min, y_max = -25, 25
    offsets = [r["solar_noon"] - 720 for r in ROWS[CITY_ID]]
    step = 10
    x_min = math.floor((min(offsets) - 4) / step) * step
    x_max = math.ceil((max(offsets) + 4) / step) * step

    def ax(v):
        return L["x0"] + (v - x_min) / (x_max - x_min) * (L["x1"] - L["x0"])

    def ay(v):
        return L["y0"] + (y_max - v) / (y_max - y_min) * (L["y1"] - L["y0"])

    p = ['<svg data-testid="analemma-svg" viewBox="0 0 420 320" role="img" aria-label="日行迹">']
    p.append(f'<rect x="{L["x0"]}" y="{L["y0"]}" width="{L["x1"] - L["x0"]}" height="{L["y1"] - L["y0"]}" fill="rgba(246,240,228,0.025)" rx="6"/>')
    for v in (-20, -10, 0, 10, 20):
        yy = ay(v)
        p.append(f'<line x1="{L["x0"]}" y1="{yy:.2f}" x2="{L["x1"]}" y2="{yy:.2f}" stroke="{"rgba(246,240,228,0.20)" if v == 0 else "rgba(246,240,228,0.08)"}" stroke-dasharray="{"0" if v == 0 else "3 6"}"/>')
        p.append(f'<text x="{L["x0"] - 7}" y="{yy + 3.4:.2f}" text-anchor="end" font-family="{SANS}" font-size="10" fill="{FAINT}">{v}°</text>')
    xv = x_min
    while xv <= x_max + 1e-9:
        xx = ax(xv)
        p.append(f'<line x1="{xx:.2f}" y1="{L["y0"]}" x2="{xx:.2f}" y2="{L["y1"]}" stroke="{"rgba(246,240,228,0.20)" if xv == 0 else "rgba(246,240,228,0.07)"}" stroke-dasharray="{"0" if xv == 0 else "3 6"}"/>')
        p.append(f'<text x="{xx:.2f}" y="{L["y1"] + 15}" text-anchor="middle" font-family="{SANS}" font-size="10" fill="{FAINT}">{("+" + str(xv)) if xv > 0 else str(xv)}</text>')
        xv += step
    p.append(f'<text x="{(L["x0"] + L["x1"]) / 2:.1f}" y="{L["y1"] + 36}" text-anchor="middle" font-family="{SANS}" font-size="9.5" fill="{FAINT}">太阳正午 · 比 12:00 早 / 晚（分钟）</text>')
    mid = (L["y0"] + L["y1"]) / 2
    p.append(f'<text x="12" y="{mid:.1f}" text-anchor="middle" font-family="{SANS}" font-size="9.5" fill="{FAINT}" transform="rotate(-90 12 {mid:.1f})">太阳直射纬度（°）</text>')
    pts = [(ax(r["solar_noon"] - 720), ay(r["declination"])) for r in ROWS[CITY_ID]]
    p.append(f'<path d="{catmull_path(pts)}" fill="none" stroke="{CITY_COLORS[CITY_ID]}" stroke-width="2.2" stroke-linecap="round"/>')
    term_off = {"vernal": (8, -6, "start"), "summer": (9, -6, "start"), "autumn": (-8, 14, "end"), "winter": (-8, 4, "end")}
    for t in TERMS:
        rr = ROWS[CITY_ID][t["day"] - 1]
        x, y = ax(rr["solar_noon"] - 720), ay(rr["declination"])
        dx, dy, anchor = term_off[t["id"]]
        p.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="3.4" fill="{AMBER}" stroke="#141A3C" stroke-width="1.6"/>')
        p.append(f'<text x="{x + dx:.2f}" y="{y + dy:.2f}" text-anchor="{anchor}" font-family="{SANS}" font-size="10" fill="{INK}" paint-order="stroke" stroke="#141A3C" stroke-width="3">{esc(t["name"])}</text>')
    x, y = ax(ROW["solar_noon"] - 720), ay(ROW["declination"])
    p.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="9.5" fill="none" stroke="{CITY_COLORS[CITY_ID]}" stroke-width="1.2" opacity="0.5"/>')
    p.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="5" fill="{CITY_COLORS[CITY_ID]}" stroke="#10152F" stroke-width="2"/>')
    p.append('</svg>')
    return "".join(p)


# ---------------------------------------------------------------------------
# page
# ---------------------------------------------------------------------------
def build_html(narrow: bool) -> str:
    strip_rows = []
    for c in CITIES:
        r = ROWS[c["id"]][DAY - 1]
        sel = c["id"] == CITY_ID
        strip_rows.append(
            f'<button type="button" class="strip-row" data-city="{c["id"]}" data-selected="{"true" if sel else "false"}" aria-pressed="{"true" if sel else "false"}">'
            f'<i class="strip-dot" style="background:{c["color"]};color:{c["color"]}"></i>'
            f'<span class="strip-name">{c["name"]}</span><span class="strip-lat">{c["lat_label"]}</span>'
            f'<span class="strip-grow"></span><span class="strip-sunset">{fmt_hm(r["sunset"])}</span>'
            f'<span class="strip-daylen">{fmt_dur(r["day_length"])}</span></button>'
        )
    spread = max(ROWS[c["id"]][DAY - 1]["sunset"] for c in CITIES) - min(ROWS[c["id"]][DAY - 1]["sunset"] for c in CITIES)
    facts = [
        ("最早日落", f'{fmt_range(EXT_SH["earliest"][0], EXT_SH["earliest"][1])} · {fmt_hm(EXT_SH["earliest"][2])}'),
        ("最晚日落", f'{fmt_range(EXT_SH["latest"][0], EXT_SH["latest"][1])} · {fmt_hm(EXT_SH["latest"][2])}'),
        ("最长昼", f'{fmt_range(EXT_SH["longest"][0], EXT_SH["longest"][1])} · {fmt_dur(EXT_SH["longest"][2])}'),
        ("最短昼", f'{fmt_range(EXT_SH["shortest"][0], EXT_SH["shortest"][1])} · {fmt_dur(EXT_SH["shortest"][2])}'),
    ]
    fact_html = "".join(f'<div class="fact"><span>{k}</span><strong>{esc(v)}</strong></div>' for k, v in facts)
    prev = ROWS[CITY_ID][DAY - 2]
    delta = ROW["day_length"] - prev["day_length"]
    delta_txt = f"{'+' if delta >= 0 else '-'}{abs(delta)} 分"
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>日落之前 · 2026 年度日落数据动画</title>
<link rel="stylesheet" href="design.css">
</head>
<body>
<div id="app">
  <header class="topbar">
    <div class="brand"><span class="brand-mark">日晷</span><span class="brand-sub">SUN-DIAL · 天文科普</span></div>
    <span class="topbar-note">2026 年度数据动画</span>
    <span class="topbar-spacer"></span>
    <nav class="city-tabs" aria-label="选择城市">
      <button type="button" aria-pressed="true">上海</button>
      <button type="button" aria-pressed="false">哈尔滨</button>
      <button type="button" aria-pressed="false">三亚</button>
    </nav>
    <button type="button" class="chip" aria-pressed="false">三城对比</button>
  </header>
  <section class="hero">
    <div class="hero-copy">
      <p class="eyebrow">2026 · 三座城市的 365 次日落</p>
      <h1>日落之前</h1>
      <p class="lede">同一天，上海、哈尔滨与三亚的日落最多相差近三小时。<br>太阳直射点南北移动，把一年的黄昏拉长又收短；拖动时间轴，看 365 次日落如何发生。</p>
    </div>
    <div class="hero-tools">
      <button type="button" class="tool">导出 SVG</button>
      <button type="button" class="tool">导出 CSV</button>
      <button type="button" class="tool">复制链接</button>
    </div>
  </section>
  <main class="grid">
    <section class="panel dial-panel">
      <div class="panel-head"><h2>日落时钟</h2><span class="panel-sub">24 小时 · 北京时间<br>昼弧随季节伸缩</span></div>
      <div class="dial-wrap">{dial_svg()}</div>
      <div class="readouts">
        <div class="readout"><span>日出</span><strong>{fmt_hm(ROW["sunrise"])}</strong></div>
        <div class="readout"><span>日落</span><strong>{fmt_hm(ROW["sunset"])}</strong></div>
        <div class="readout"><span>较昨日</span><strong>{delta_txt}</strong></div>
      </div>
    </section>
    <section class="panel chart-panel">
      <div class="panel-head">
        <div><h2>一年里的日落</h2><span class="panel-sub">横轴为日期，纵轴为北京时间；每个点是一天的日落时刻</span></div>
      </div>
      <div class="chart-wrap">{chart_svg(narrow)}</div>
      <div class="timeline">
        <button type="button" class="play" aria-pressed="false"><span class="play-icon"></span><span class="play-text">播放</span></button>
        <span class="day-label">{fmt_date(DAY)} <em>{TERM["name"]}</em></span>
        <div class="slider-wrap">
          <input type="range" min="1" max="365" step="1" value="172" aria-label="日期">
          <div class="month-ticks" aria-hidden="true">{"".join(f'<span style="left:{(MONTH_STARTS[i] - 1) / 364 * 100:.2f}%;{"transform:none" if i == 0 else "transform:translateX(-50%)"}">{i + 1}月</span>' for i in range(12))}</div>
        </div>
        <div class="speeds"><button type="button" aria-pressed="false">0.5×</button><button type="button" aria-pressed="true">1×</button><button type="button" aria-pressed="false">2×</button></div>
      </div>
      <div class="hint">空格 播放/暂停 · ←/→ 逐日 · Home/End 首尾 · 点击或悬停曲线定位日期</div>
    </section>
    <section class="panel analemma-panel">
      <div class="panel-head"><h2>日行迹</h2><span class="panel-sub">太阳正午的钟表偏差 × 太阳直射纬度<br>一年画出一个 8 字</span></div>
      <div class="ana-wrap">{analemma_svg()}</div>
    </section>
    <section class="panel strip-panel">
      <div class="panel-head"><h2>同一天的三个纬度</h2><span class="panel-sub">点击任意一行切换城市</span></div>
      <div class="strip">{"".join(strip_rows)}</div>
      <div class="strip-note"><span class="strip-spread">今日三城日落相差 {spread} 分钟</span><span>三城同用北京时间：经度决定谁先入夜，纬度决定夏天的长短。</span></div>
    </section>
  </main>
  <section class="facts">
    <div class="facts-head"><h2>年度档案</h2><span>上海 · 2026</span></div>
    <div class="fact-grid">{fact_html}</div>
  </section>
  <footer class="foot">
    <span><strong>数据</strong>：2026 年逐日太阳位置计算（NOAA 近似，UTC+8，含 -0.833° 折射修正）；合成数据，不含真实观测与个人信息。来源与许可见仓库 <code>SOURCES.md</code>。</span>
    <span>日晷 SUN-DIAL · 2026 年度数据动画</span>
  </footer>
</div>
</body>
</html>
"""


def main() -> int:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as w:
        browser = w.chromium.launch()
        for name, width, height in (("design-desktop.png", 1440, 1000), ("design-mobile.png", 390, 844)):
            narrow = width <= 720
            html_path = HERE / f"_mock-{width}.html"
            html_path.write_text(build_html(narrow), encoding="utf8", newline="\n")
            ctx = browser.new_context(viewport={"width": width, "height": height}, offline=True)
            page = ctx.new_page()
            page.goto(html_path.as_uri())
            page.wait_for_timeout(500)
            page.screenshot(path=str(HERE / name), full_page=True)
            ctx.close()
            html_path.unlink()
            print(f"wrote input/design/{name}")
        browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
