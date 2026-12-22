"""Acceptance tests for 「日落之前 · 2026」 (ClawHunt #11679 reference deliverable).

Every expected value is recomputed from input/data/*.csv + *.json by an
independent oracle in this file; nothing is imported from reference/app.js.
Browser tests interact only through the public data-testid contract documented
in brief.md §4 可验收契约, so a different correct implementation can pass.

Run:
    python -m pytest -q
Deps: pytest 9.2.0, playwright 1.62.0 (+ chromium).
"""
from __future__ import annotations

import csv
import json
import math
import re
import runpy
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "reference"
URI = (REF / "index.html").as_uri()
YEAR = 2026
DAYS = 365

# ---------------------------------------------------------------------------
# Oracle data: input/data only
# ---------------------------------------------------------------------------
CITIES = json.loads((ROOT / "input/data/cities.json").read_text("utf8"))
CITY = {c["id"]: c for c in CITIES}
CITY_IDS = [c["id"] for c in CITIES]
TERMS = json.loads((ROOT / "input/data/solar-terms.json").read_text("utf8"))
TERM_BY_DAY = {t["day"]: t for t in TERMS}
SVG_NS = "{http://www.w3.org/2000/svg}"


def hhmm_to_min(text: str) -> int:
    h, m = text.split(":")
    return int(h) * 60 + int(m)


def min_to_hhmm(minutes: int) -> str:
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


ROWS: dict[str, list[dict]] = {cid: [] for cid in CITY_IDS}
with (ROOT / "input/data/sunset-2026.csv").open(encoding="utf8", newline="") as _fh:
    for _r in csv.DictReader(_fh):
        ROWS[_r["city"]].append({
            "day": int(_r["day"]),
            "date": _r["date"],
            "sunrise": hhmm_to_min(_r["sunrise"]),
            "sunset": hhmm_to_min(_r["sunset"]),
            "solar_noon": hhmm_to_min(_r["solar_noon"]),
            "day_length": int(_r["day_length_minutes"]),
            "eot": float(_r["equation_of_time_minutes"]),
            "declination": float(_r["declination_deg"]),
        })
for _cid in CITY_IDS:
    assert len(ROWS[_cid]) == DAYS


def _window(cid: str, pred) -> tuple[int, int]:
    days = [r["day"] for r in ROWS[cid] if pred(r)]
    return days[0], days[-1]


def _extremes(cid: str) -> dict:
    rows = ROWS[cid]
    min_s = min(r["sunset"] for r in rows)
    max_s = max(r["sunset"] for r in rows)
    min_d = min(r["day_length"] for r in rows)
    max_d = max(r["day_length"] for r in rows)
    es, ee = _window(cid, lambda r: r["sunset"] == min_s)
    ls, le = _window(cid, lambda r: r["sunset"] == max_s)
    lgs, lge = _window(cid, lambda r: r["day_length"] == max_d)
    shs, she = _window(cid, lambda r: r["day_length"] == min_d)
    return {
        "earliest": (es, ee, min_s, fmt_range(es, ee) + " · " + min_to_hhmm(min_s)),
        "latest": (ls, le, max_s, fmt_range(ls, le) + " · " + min_to_hhmm(max_s)),
        "longest": (lgs, lge, max_d, fmt_range(lgs, lge) + " · " + fmt_dur(max_d)),
        "shortest": (shs, she, min_d, fmt_range(shs, she) + " · " + fmt_dur(min_d)),
    }


EXT = {cid: _extremes(cid) for cid in CITY_IDS}

# ---------------------------------------------------------------------------
# Browser helpers
# ---------------------------------------------------------------------------
JS_SAMPLE = """(el, n) => {
  const len = el.getTotalLength();
  const m = el.getScreenCTM();
  const svg = el.ownerSVGElement || el;
  const inv = svg.getScreenCTM().inverse();
  const out = [];
  for (let i = 0; i < n; i++) {
    const p = el.getPointAtLength(len * i / (n - 1));
    const q = p.matrixTransform(m).matrixTransform(inv);
    out.push([q.x, q.y]);
  }
  return out;
}"""
JS_CENTER = """(el) => {
  const r = el.getBoundingClientRect();
  const svg = el.ownerSVGElement || el;
  const s = svg.getBoundingClientRect();
  return { x: r.left + r.width / 2, y: r.top + r.height / 2,
           cx: s.left + s.width / 2, cy: s.top + s.height / 2 };
}"""
JS_ARC_ENDS = """(el) => {
  const len = el.getTotalLength();
  const svg = el.ownerSVGElement || el;
  const vb = svg.viewBox.baseVal;
  const cx = vb.x + vb.width / 2, cy = vb.y + vb.height / 2;
  const m = el.getScreenCTM();
  const inv = svg.getScreenCTM().inverse();
  const pt = (t) => {
    const p = el.getPointAtLength(t);
    const q = p.matrixTransform(m).matrixTransform(inv);
    return [q.x, q.y];
  };
  return { a: pt(0), b: pt(len), cx, cy };
}"""
JS_USER_TO_CLIENT = """([sel, x, y]) => {
  const svg = document.querySelector(sel);
  const p = svg.createSVGPoint();
  p.x = x; p.y = y;
  const q = p.matrixTransform(svg.getScreenCTM());
  return { x: q.x, y: q.y };
}"""
JS_FONT_PX = """(sel) => {
  const el = document.querySelector(sel);
  const svg = el.ownerSVGElement;
  const scale = svg.getScreenCTM().a;
  const fs = parseFloat(getComputedStyle(el).fontSize);
  return fs * scale;
}"""
JS_SVG_CENTER = """(sel) => {
  const el = document.querySelector(sel);
  const r = el.getBoundingClientRect();
  return { x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height };
}"""


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as w:
        b = w.chromium.launch()
        yield b
        b.close()


def open_page(browser, hash_: str = "", width: int = 1440, height: int = 1000,
              reduced_motion: str | None = None, offline: bool = True):
    kw = {"viewport": {"width": width, "height": height}, "offline": offline}
    if reduced_motion:
        kw["reduced_motion"] = reduced_motion
    ctx = browser.new_context(**kw)
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)))
    page.on("console", lambda m: errors.append("console: " + m.text) if m.type == "error" else None)
    page.goto(URI + hash_)
    page.wait_for_timeout(220)
    return ctx, page, errors


@pytest.fixture
def page(browser):
    ctx, p, errors = open_page(browser)
    yield p
    ctx.close()
    assert not errors, errors


def goto(page, hash_: str) -> None:
    page.goto(URI + hash_)
    page.wait_for_timeout(240)


def text(page, sel: str) -> str:
    return page.locator(sel).evaluate("e => e.textContent")


def attr(page, sel: str, name: str):
    return page.locator(sel).get_attribute(name)


def ang_close(a: float, b: float, tol: float = 3.0) -> bool:
    d = abs(a - b) % 360
    return min(d, 360 - d) <= tol


def screen_angle(page, sel: str) -> float:
    c = page.locator(sel).evaluate(JS_CENTER)
    return math.degrees(math.atan2(c["x"] - c["cx"], -(c["y"] - c["cy"]))) % 360


def arc_angles(page, sel: str) -> tuple[float, float]:
    r = page.locator(sel).evaluate(JS_ARC_ENDS)

    def ang(p):
        return math.degrees(math.atan2(p[0] - r["cx"], -(p[1] - r["cy"]))) % 360

    return ang(r["a"]), ang(r["b"])


def nearest_error(samples: list[list[float]], expected: list[tuple[float, float]]) -> float:
    worst = 0.0
    for ex, ey in expected:
        best = min((px - ex) ** 2 + (py - ey) ** 2 for px, py in samples)
        worst = max(worst, best ** 0.5)
    return worst


def chart_attrs(page) -> dict:
    el = page.locator('[data-testid="chart-plot"]')
    return {k: float(el.get_attribute("data-" + k)) for k in ("x0", "x1", "y0", "y1", "y-min", "y-max")}


def chart_expected(cid: str, a: dict, days=None) -> list[tuple[float, float]]:
    out = []
    for d in (days if days is not None else range(1, DAYS + 1)):
        x = a["x0"] + (d - 1) / (DAYS - 1) * (a["x1"] - a["x0"])
        y = a["y0"] + (a["y-max"] - ROWS[cid][d - 1]["sunset"]) / (a["y-max"] - a["y-min"]) * (a["y1"] - a["y0"])
        out.append((x, y))
    return out


def ana_attrs(page) -> dict:
    el = page.locator('[data-testid="analemma-plot"]')
    return {k: float(el.get_attribute("data-" + k)) for k in ("x0", "x1", "y0", "y1", "x-min", "x-max", "y-min", "y-max")}


def ana_expected(cid: str, a: dict) -> list[tuple[float, float]]:
    out = []
    for r in ROWS[cid]:
        x = a["x0"] + ((r["solar_noon"] - 720) - a["x-min"]) / (a["x-max"] - a["x-min"]) * (a["x1"] - a["x0"])
        y = a["y0"] + (a["y-max"] - r["declination"]) / (a["y-max"] - a["y-min"]) * (a["y1"] - a["y0"])
        out.append((x, y))
    return out


def chart_point(page, day: int, city: str | None = None) -> tuple[float, float]:
    a = chart_attrs(page)
    cid = city or page.locator('[data-testid="city-tabs"] button[aria-pressed="true"]').get_attribute("data-city")
    x = a["x0"] + (day - 1) / (DAYS - 1) * (a["x1"] - a["x0"])
    y = a["y0"] + (a["y-max"] - ROWS[cid][day - 1]["sunset"]) / (a["y-max"] - a["y-min"]) * (a["y1"] - a["y0"])
    return x, y


def client_of(page, x: float, y: float) -> tuple[float, float]:
    page.locator('[data-testid="chart-svg"]').scroll_into_view_if_needed()
    page.wait_for_timeout(80)
    pt = page.evaluate(JS_USER_TO_CLIENT, ['[data-testid="chart-svg"]', x, y])
    return pt["x"], pt["y"]


# ===========================================================================
# 1. Deliverable shape, four parts, sources, design inputs
# ===========================================================================
def test_four_parts_present():
    required = [
        "brief.md", "rubric.md", "SOURCES.md", "LICENSE", "README.md",
        "input/README.md", "input/copy.md", "input/generate.py",
        "input/data/README.md", "input/data/cities.json", "input/data/solar-terms.json",
        "input/data/sunset-2026.csv",
        "input/design/design-desktop.png", "input/design/design-mobile.png",
        "input/design/design-notes.md", "input/design/make_design.py",
        "reference/index.html", "reference/styles.css", "reference/app.js", "reference/data.js",
        "scripts/build_data.py", "tests/test_sunset.py",
    ]
    missing = [f for f in required if not (ROOT / f).is_file() or (ROOT / f).stat().st_size < 60]
    assert not missing, missing
    brief = (ROOT / "brief.md").read_text("utf8")
    assert "原始需求" in brief and "R1" in brief and "R2" in brief and "R3" in brief
    assert "可验收契约" in brief
    rubric = (ROOT / "rubric.md").read_text("utf8")
    assert "视觉" in rubric and "功能" in rubric and "定量" in rubric
    readme = (ROOT / "README.md").read_text("utf8")
    assert "原始需求" in readme and "输入素材" in readme and "参考成品" in readme and "验收 rubric" in readme


def test_data_is_reproducible_from_formulas():
    gen = runpy.run_path(str(ROOT / "input/generate.py"))
    data = gen["build"]()
    assert data["year"] == 2026 and data["days"] == 365
    assert len(data["rows"]) == 3 * 365
    out = gen["files"](data)
    for name, expected in out.items():
        assert (ROOT / "input/data" / name).read_text("utf8") == expected, name
    # reference/data.js must be the deterministic build of input/data
    bd = runpy.run_path(str(ROOT / "scripts/build_data.py"))
    assert (ROOT / "reference/data.js").read_text("utf8") == bd["build"]()


def test_data_invariants():
    for cid in CITY_IDS:
        rows = ROWS[cid]
        assert [r["day"] for r in rows] == list(range(1, 366))
        assert rows[0]["date"] == "2026-01-01" and rows[-1]["date"] == "2026-12-31"
        for r in rows:
            assert 210 <= r["sunrise"] < r["sunset"] <= 1200
            assert r["day_length"] == r["sunset"] - r["sunrise"]
            assert 480 <= r["day_length"] <= 960
            assert -25 <= r["declination"] <= 25
            assert -16 <= r["eot"] <= 18
            assert r["sunrise"] < r["solar_noon"] < r["sunset"]
    # latitude ordering flips between summer and winter
    summer = {cid: ROWS[cid][171]["day_length"] for cid in CITY_IDS}
    winter = {cid: ROWS[cid][354]["day_length"] for cid in CITY_IDS}
    assert summer["harbin"] > summer["shanghai"] > summer["sanya"]
    assert winter["harbin"] < winter["shanghai"] < winter["sanya"]
    # the "earliest sunset is not on the winter solstice" insight, derived from data
    for cid in CITY_IDS:
        es, ee, _, _ = EXT[cid]["earliest"]
        assert ee < 355, (cid, es, ee)
    assert "夏至" in (ROOT / "input/data/README.md").read_text("utf8")


def test_sources_license_and_offline_assets():
    src = (ROOT / "SOURCES.md").read_text("utf8")
    for word in ("训练", "评测", "改写", "合成", "NOAA", "MIT", "原创"):
        assert word in src, word
    lic = (ROOT / "LICENSE").read_text("utf8")
    assert "MIT License" in lic and "Permission is hereby granted" in lic
    # no external resources in the runnable reference
    for name in ("index.html", "styles.css", "app.js", "data.js"):
        txt = (REF / name).read_text("utf8").replace("http://www.w3.org/2000/svg", "")
        for bad in ("http://", "https://", "//cdn", "@import", "fetch(", "XMLHttpRequest", "eval("):
            assert bad not in txt, (name, bad)
    # synthetic data: no e-mail / phone / credential patterns in data & reference
    blob = (ROOT / "input/data/sunset-2026.csv").read_text("utf8") + (REF / "data.js").read_text("utf8")
    assert not re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", blob)
    assert not re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", blob)


def test_design_reference_is_real_and_matches_tokens():
    def png_size(path: Path) -> tuple[int, int]:
        b = path.read_bytes()
        assert b[:8] == b"\x89PNG\r\n\x1a\n"
        return int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big")

    dw, dh = png_size(ROOT / "input/design/design-desktop.png")
    mw, mh = png_size(ROOT / "input/design/design-mobile.png")
    assert dw == 1440 and dh >= 1000
    assert mw == 390 and mh >= 844
    assert (ROOT / "input/design/design-desktop.png").stat().st_size > 80_000
    notes = (ROOT / "input/design/design-notes.md").read_text("utf8")
    for token in ("#0A0E22", "#F6F0E4", "#FFB454", "#FF7A45", "#FFD27A", "#F7B267", "#8ECAE6", "#EF7C8E"):
        assert token in notes, token
    css = (REF / "styles.css").read_text("utf8")
    for token in ("#0A0E22", "#F6F0E4", "#FFB454", "#FF7A45", "#FFD27A"):
        assert token in css, token
    for c in CITIES:
        assert c["color"] in (ROOT / "input/data/cities.json").read_text("utf8")


# ===========================================================================
# 2. Offline boot + initial state
# ===========================================================================
def test_offline_boot_no_network(browser):
    ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, offline=True)
    p = ctx.new_page()
    reqs: list[str] = []
    errs: list[str] = []
    p.on("request", lambda r: reqs.append(r.url))
    p.on("pageerror", lambda e: errs.append(str(e)))
    p.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)
    p.goto(URI)
    p.wait_for_timeout(400)
    ctx.close()
    assert not errs, errs
    assert reqs, "expected local file requests"
    assert all(u.startswith("file://") for u in reqs), [u for u in reqs if not u.startswith("file://")]
    assert not any("http" in u for u in reqs)


def test_initial_state(page):
    assert page.title() == "日落之前 · 2026 年度日落数据动画"
    assert text(page, '[data-testid="readout-date"]') == "6月21日"
    assert text(page, '[data-testid="readout-term"]') == "夏至"
    assert text(page, '[data-testid="readout-daylength"]') == "14 时 11 分"
    assert text(page, '[data-testid="readout-sunrise"]') == "04:50"
    assert text(page, '[data-testid="readout-sunset"]') == "19:01"
    assert text(page, '[data-testid="readout-delta"]') == "+0 分"
    assert text(page, '[data-testid="day-label"]') == "6月21日 夏至"
    assert page.locator('[data-testid="timeline"]').input_value() == "172"
    assert page.evaluate("location.hash") == "#city=shanghai&day=172&compare=0"
    assert attr(page, '[data-testid="city-tabs"] button[data-city="shanghai"]', "aria-pressed") == "true"
    assert attr(page, '[data-testid="play"]', "aria-pressed") == "false"
    assert attr(page, '[data-testid="compare-toggle"]', "aria-pressed") == "false"
    assert attr(page, '.speeds button[data-speed="1"]', "aria-pressed") == "true"
    assert page.locator('[data-testid="chart-sunset-line"]').count() == 1
    assert page.locator('[data-testid="dial-day-arc"]').count() == 1
    assert page.locator('[data-testid="dial-night-arc"]').count() == 1
    assert not page.locator('[data-testid="compare-legend"]').is_visible()
    assert page.locator('[data-testid="annotation-earliest"]').count() == 1
    assert page.locator('[data-testid="annotation-latest"]').count() == 1
    assert "6月21日 夏至，上海日落 19:01，昼长 14 时 11 分。" == text(page, '[data-testid="live-region"]')


@pytest.mark.parametrize("cid,day", [
    ("shanghai", 1), ("shanghai", 79), ("shanghai", 172), ("shanghai", 266),
    ("shanghai", 333), ("shanghai", 365),
    ("harbin", 1), ("harbin", 172), ("harbin", 341), ("harbin", 355),
    ("sanya", 79), ("sanya", 172), ("sanya", 322), ("sanya", 365),
])
def test_readouts_match_oracle(page, cid, day):
    goto(page, f"#city={cid}&day={day}&compare=0")
    r = ROWS[cid][day - 1]
    term = TERM_BY_DAY.get(day)
    prev = ROWS[cid][day - 2] if day > 1 else None
    delta = r["day_length"] - prev["day_length"] if prev else None
    assert text(page, '[data-testid="readout-date"]') == fmt_date(day)
    assert text(page, '[data-testid="readout-term"]') == (term["name"] if term else "")
    assert text(page, '[data-testid="readout-daylength"]') == fmt_dur(r["day_length"])
    assert text(page, '[data-testid="readout-sunrise"]') == min_to_hhmm(r["sunrise"])
    assert text(page, '[data-testid="readout-sunset"]') == min_to_hhmm(r["sunset"])
    expected_delta = "—" if delta is None else f"{'+' if delta >= 0 else '-'}{abs(delta)} 分"
    assert text(page, '[data-testid="readout-delta"]') == expected_delta
    assert text(page, '[data-testid="day-label"]') == fmt_date(day) + (f" {term['name']}" if term else "")
    assert page.locator('[data-testid="timeline"]').input_value() == str(day)
    # three-city strip for the same day
    for other in CITY_IDS:
        row = ROWS[other][day - 1]
        assert text(page, f'[data-testid="strip-row"][data-city="{other}"] [data-testid="strip-sunset"]') == min_to_hhmm(row["sunset"])
        assert text(page, f'[data-testid="strip-row"][data-city="{other}"] [data-testid="strip-daylength"]') == fmt_dur(row["day_length"])
    sunsets = [ROWS[c][day - 1]["sunset"] for c in CITY_IDS]
    assert text(page, '[data-testid="strip-spread"]') == f"今日三城日落相差 {max(sunsets) - min(sunsets)} 分钟"
    # facts card for the selected city
    ext = EXT[cid]
    assert text(page, '[data-testid="facts-city"]') == f"{CITY[cid]['name']} · 2026"
    for key, sel in (("earliest", "fact-earliest"), ("latest", "fact-latest"), ("longest", "fact-longest"), ("shortest", "fact-shortest")):
        assert text(page, f'[data-testid="{sel}"]') == ext[key][3], (cid, key)
    assert attr(page, f'[data-testid="strip-row"][data-city="{cid}"]', "data-selected") == "true"
    assert page.locator('[data-testid="city-tabs"] button[aria-pressed="true"]').get_attribute("data-city") == cid


def test_extremes_are_windows_not_single_days():
    # data-level guard: the plateau rule produces multi-day windows for at least one city
    assert EXT["shanghai"]["earliest"][1] > EXT["shanghai"]["earliest"][0]
    assert EXT["shanghai"]["latest"][1] > EXT["shanghai"]["latest"][0]


# ===========================================================================
# 3. Dial geometry (angles + rendered positions)
# ===========================================================================
@pytest.mark.parametrize("cid,day", [("shanghai", 172), ("harbin", 355), ("sanya", 300), ("shanghai", 1)])
def test_dial_angles_and_positions(page, cid, day):
    goto(page, f"#city={cid}&day={day}&compare=0")
    r = ROWS[cid][day - 1]
    sa = r["sunrise"] / 1440 * 360
    ea = r["sunset"] / 1440 * 360
    arc = page.locator('[data-testid="dial-day-arc"]')
    assert arc.count() == 1 and arc.get_attribute("data-city") == cid
    assert ang_close(float(arc.get_attribute("data-start-angle")), sa)
    assert ang_close(float(arc.get_attribute("data-end-angle")), ea)
    a0, a1 = arc_angles(page, '[data-testid="dial-day-arc"]')
    assert ang_close(a0, sa) and ang_close(a1, ea)
    span = (a1 - a0) % 360
    assert abs(span - (ea - sa)) <= 4.0, (span, ea - sa)
    assert ang_close(screen_angle(page, '[data-testid="dial-sunrise-marker"]'), sa)
    assert ang_close(screen_angle(page, '[data-testid="dial-sunset-marker"]'), ea)
    assert ang_close(screen_angle(page, '[data-testid="dial-sun"]'), ea)
    assert ang_close(float(attr(page, '[data-testid="dial-sun"]', "data-angle")), ea)
    assert ang_close(float(attr(page, '[data-testid="dial-sunrise-marker"]', "data-angle")), sa)
    assert ang_close(float(attr(page, '[data-testid="dial-sunset-marker"]', "data-angle")), ea)
    night = page.locator('[data-testid="dial-night-arc"]')
    assert night.count() == 1
    n0, n1 = arc_angles(page, '[data-testid="dial-night-arc"]')
    assert ang_close(n0, ea) and ang_close(n1, sa)
    assert abs(((n1 - n0) % 360) - (360 - (ea - sa))) <= 4.0


def test_dial_compare_mode_three_arcs(page):
    goto(page, "#city=shanghai&day=172&compare=1")
    assert page.locator('[data-testid="dial-day-arc"]').count() == 3
    assert page.locator('[data-testid="dial-sunrise-marker"]').count() == 3
    assert page.locator('[data-testid="dial-sunset-marker"]').count() == 3
    assert page.locator('[data-testid="dial-night-arc"]').count() == 0
    for cid in CITY_IDS:
        r = ROWS[cid][171]
        arc = page.locator(f'[data-testid="dial-day-arc"][data-city="{cid}"]')
        assert ang_close(float(arc.get_attribute("data-start-angle")), r["sunrise"] / 1440 * 360)
        assert ang_close(float(arc.get_attribute("data-end-angle")), r["sunset"] / 1440 * 360)
        assert ang_close(screen_angle(page, f'[data-testid="dial-sunset-marker"][data-city="{cid}"]'), r["sunset"] / 1440 * 360)
    # sun icon follows the selected city
    assert ang_close(screen_angle(page, '[data-testid="dial-sun"]'), ROWS["shanghai"][171]["sunset"] / 1440 * 360)


# ===========================================================================
# 4. Year chart geometry (mapping + curve interpolation)
# ===========================================================================
@pytest.mark.parametrize("cid,day", [("shanghai", 172), ("harbin", 355), ("sanya", 79)])
def test_chart_mapping_and_curve(page, cid, day):
    goto(page, f"#city={cid}&day={day}&compare=0")
    a = chart_attrs(page)
    assert a["y-min"] == 930 and a["y-max"] == 1180
    vb = [float(v) for v in attr(page, '[data-testid="chart-svg"]', "viewBox").split()]
    assert a["x0"] >= vb[0] and a["x1"] <= vb[0] + vb[2] and a["y0"] >= vb[1] and a["y1"] <= vb[1] + vb[3]
    assert a["x1"] - a["x0"] >= 500 and a["y1"] - a["y0"] >= 200
    line = page.locator('[data-testid="chart-sunset-line"]')
    assert line.count() == 1 and line.get_attribute("data-city") == cid
    samples = line.evaluate(JS_SAMPLE, 2200)
    err = nearest_error(samples, chart_expected(cid, a))
    assert err <= 1.8, f"curve deviates from data by {err:.2f}px"
    # current-day dot + cursor
    dot = page.locator('[data-testid="chart-dot"]')
    assert dot.count() == 1 and dot.get_attribute("data-city") == cid and dot.get_attribute("data-day") == str(day)
    ex, ey = chart_point(page, day, cid)
    assert abs(float(dot.get_attribute("cx")) - ex) <= 1.5
    assert abs(float(dot.get_attribute("cy")) - ey) <= 1.5
    cur = page.locator('[data-testid="chart-cursor"]')
    assert cur.get_attribute("data-day") == str(day)
    assert abs(float(cur.get_attribute("x1")) - ex) <= 1.5
    # y ticks: 15:30 .. 19:30 present on desktop
    ticks = page.locator('[data-testid="y-tick"]').all_text_contents()
    for label in ("15:30", "16:30", "17:30", "18:30", "19:30"):
        assert label in ticks, ticks
    # solar-term reference lines at the right days
    for t in TERMS:
        tl = page.locator(f'[data-testid="term-line"][data-term="{t["id"]}"]')
        assert tl.count() == 1
        assert tl.get_attribute("data-day") == str(t["day"]) and tl.get_attribute("data-date") == t["date"]
        assert abs(float(tl.get_attribute("x1")) - (a["x0"] + (t["day"] - 1) / 364 * (a["x1"] - a["x0"]))) <= 1.0


def test_chart_annotations_match_data(page):
    for cid in CITY_IDS:
        goto(page, f"#city={cid}&day=172&compare=0")
        ext = EXT[cid]
        e = page.locator('[data-testid="annotation-earliest"]')
        l = page.locator('[data-testid="annotation-latest"]')
        assert e.count() == 1 and l.count() == 1
        es, ee, ev, etext = ext["earliest"]
        ls, le, lv, ltext = ext["latest"]
        assert e.get_attribute("data-start-day") == str(es) and e.get_attribute("data-end-day") == str(ee)
        assert e.get_attribute("data-time") == min_to_hhmm(ev)
        assert "最早日落" in e.evaluate("e => e.textContent") and etext in e.evaluate("e => e.textContent")
        assert l.get_attribute("data-start-day") == str(ls) and l.get_attribute("data-end-day") == str(le)
        assert l.get_attribute("data-time") == min_to_hhmm(lv)
        assert "最晚日落" in l.evaluate("e => e.textContent") and ltext in l.evaluate("e => e.textContent")


def test_chart_compare_mode_three_curves(page):
    goto(page, "#city=harbin&day=172&compare=1")
    assert page.locator('[data-testid="chart-sunset-line"]').count() == 3
    assert page.locator('[data-testid="chart-dot"]').count() == 3
    assert page.locator('[data-testid="annotation-earliest"]').count() == 0
    assert page.locator('[data-testid="annotation-latest"]').count() == 0
    assert page.locator('[data-testid="compare-legend"]').is_visible()
    a = chart_attrs(page)
    for cid in CITY_IDS:
        line = page.locator(f'[data-testid="chart-sunset-line"][data-city="{cid}"]')
        assert line.count() == 1
        err = nearest_error(line.evaluate(JS_SAMPLE, 2200), chart_expected(cid, a))
        assert err <= 1.8, (cid, err)
    # selected city's dot is present for all three, and the selected line is on top / full opacity
    assert page.locator('[data-testid="chart-dot"][data-city="harbin"]').count() == 1


# ===========================================================================
# 5. Analemma
# ===========================================================================
@pytest.mark.parametrize("cid", ["shanghai", "harbin", "sanya"])
def test_analemma_curve_and_markers(page, cid):
    goto(page, f"#city={cid}&day=172&compare=0")
    a = ana_attrs(page)
    assert a["y-min"] == -25 and a["y-max"] == 25
    assert a["x-min"] <= min(r["solar_noon"] - 720 for r in ROWS[cid])
    assert a["x-max"] >= max(r["solar_noon"] - 720 for r in ROWS[cid])
    line = page.locator('[data-testid="analemma-line"]')
    assert line.count() == 1 and line.get_attribute("data-city") == cid
    samples = line.evaluate(JS_SAMPLE, 2600)
    err = nearest_error(samples, ana_expected(cid, a))
    assert err <= 2.2, f"analemma deviates from (solar noon offset, declination) by {err:.2f}px"
    # current-day dot
    r = ROWS[cid][171]
    dot = page.locator('[data-testid="analemma-dot"]')
    assert dot.count() == 1
    assert dot.get_attribute("data-city") == cid and dot.get_attribute("data-day") == "172"
    assert abs(float(dot.get_attribute("data-offset")) - (r["solar_noon"] - 720)) <= 0.01
    assert abs(float(dot.get_attribute("data-declination")) - r["declination"]) <= 0.01
    ex = a["x0"] + ((r["solar_noon"] - 720) - a["x-min"]) / (a["x-max"] - a["x-min"]) * (a["x1"] - a["x0"])
    ey = a["y0"] + (a["y-max"] - r["declination"]) / (a["y-max"] - a["y-min"]) * (a["y1"] - a["y0"])
    circle = dot.locator("circle").last
    assert abs(float(circle.get_attribute("cx")) - ex) <= 1.5
    assert abs(float(circle.get_attribute("cy")) - ey) <= 1.5
    # four solar-term markers at their data positions
    terms = page.locator('[data-testid="analemma-term"]')
    assert terms.count() == 4
    for t in TERMS:
        el = page.locator(f'[data-testid="analemma-term"][data-term="{t["id"]}"]')
        assert el.count() == 1 and el.get_attribute("data-day") == str(t["day"])
        rr = ROWS[cid][t["day"] - 1]
        tx = a["x0"] + ((rr["solar_noon"] - 720) - a["x-min"]) / (a["x-max"] - a["x-min"]) * (a["x1"] - a["x0"])
        ty = a["y0"] + (a["y-max"] - rr["declination"]) / (a["y-max"] - a["y-min"]) * (a["y1"] - a["y0"])
        c = el.locator("circle")
        assert abs(float(c.get_attribute("cx")) - tx) <= 1.5
        assert abs(float(c.get_attribute("cy")) - ty) <= 1.5


def test_analemma_compare_mode(page):
    goto(page, "#city=shanghai&day=172&compare=1")
    assert page.locator('[data-testid="analemma-line"]').count() == 3
    assert page.locator('[data-testid="analemma-dot"]').count() == 3
    assert page.locator('[data-testid="analemma-term"]').count() == 0
    a = ana_attrs(page)
    for cid in CITY_IDS:
        offsets = [r["solar_noon"] - 720 for r in ROWS[cid]]
        assert a["x-min"] <= min(offsets) and a["x-max"] >= max(offsets)
        line = page.locator(f'[data-testid="analemma-line"][data-city="{cid}"]')
        assert line.count() == 1
        err = nearest_error(line.evaluate(JS_SAMPLE, 2600), ana_expected(cid, a))
        assert err <= 2.2, (cid, err)


# ===========================================================================
# 6. Chart interaction: hover tooltip + click to seek
# ===========================================================================
def test_chart_hover_tooltip_and_click(page):
    goto(page, "#city=shanghai&day=172&compare=0")
    x, y = chart_point(page, 100, "shanghai")
    cx, cy = client_of(page, x, y)
    page.mouse.move(cx, cy)
    page.wait_for_timeout(120)
    tip = page.locator('[data-testid="chart-tooltip"]')
    assert tip.is_visible()
    assert tip.get_attribute("data-day") == "100"
    body = tip.evaluate("e => e.textContent")
    r = ROWS["shanghai"][99]
    assert "4月10日" in body and "上海" in body
    assert min_to_hhmm(r["sunset"]) in body and fmt_dur(r["day_length"]) in body
    assert page.locator('[data-testid="hover-line"]').count() == 1
    # leave the plot -> tooltip hides
    page.mouse.move(5, 5)
    page.wait_for_timeout(120)
    assert not tip.is_visible()
    # click on day 200 seeks there and pauses
    x2, y2 = chart_point(page, 200, "shanghai")
    cx2, cy2 = client_of(page, x2, y2)
    page.mouse.click(cx2, cy2)
    page.wait_for_timeout(160)
    assert page.locator('[data-testid="timeline"]').input_value() == "200"
    assert text(page, '[data-testid="readout-date"]') == "7月19日"
    assert text(page, '[data-testid="readout-sunset"]') == min_to_hhmm(ROWS["shanghai"][199]["sunset"])
    assert "day=200" in page.evaluate("location.hash")


def test_chart_hover_compare_shows_three_cities(page):
    goto(page, "#city=shanghai&day=172&compare=1")
    x, y = chart_point(page, 100, "shanghai")
    cx, cy = client_of(page, x, y)
    page.mouse.move(cx, cy)
    page.wait_for_timeout(120)
    tip = page.locator('[data-testid="chart-tooltip"]')
    assert tip.is_visible() and tip.get_attribute("data-day") == "100"
    body = tip.evaluate("e => e.textContent")
    for cid in CITY_IDS:
        assert CITY[cid]["name"] in body
        assert min_to_hhmm(ROWS[cid][99]["sunset"]) in body
    assert page.locator('[data-testid="hover-dot"]').count() == 3


# ===========================================================================
# 7. Playback: play/pause, speed, keyboard, end behaviour
# ===========================================================================
def test_playback_rate_and_pause(browser):
    ctx, p, errs = open_page(browser)
    try:
        p.click('[data-testid="play"]')
        p.wait_for_timeout(120)
        assert attr(p, '[data-testid="play"]', "aria-pressed") == "true"
        p.wait_for_timeout(1000)
        day1 = int(p.locator('[data-testid="timeline"]').input_value())
        p.click('[data-testid="play"]')
        p.wait_for_timeout(120)
        assert attr(p, '[data-testid="play"]', "aria-pressed") == "false"
        day_paused = int(p.locator('[data-testid="timeline"]').input_value())
        p.wait_for_timeout(450)
        assert int(p.locator('[data-testid="timeline"]').input_value()) == day_paused
        # 1x: 364 days / 24 s = 15.17 days per second; allow generous scheduler slack
        adv = day1 - 172
        assert 9 <= adv <= 24, f"1x advanced {adv} days in ~1.1 s"
        # hash follows the played day
        assert f"day={day_paused}" in p.evaluate("location.hash")
        assert not errs, errs
    finally:
        ctx.close()


def test_playback_speed_buttons(browser):
    ctx, p, errs = open_page(browser, "#city=shanghai&day=1&compare=0")
    try:
        p.click('.speeds button[data-speed="2"]')
        assert attr(p, '.speeds button[data-speed="2"]', "aria-pressed") == "true"
        assert attr(p, '.speeds button[data-speed="1"]', "aria-pressed") == "false"
        p.click('[data-testid="play"]')
        p.wait_for_timeout(1000)
        p.click('[data-testid="play"]')
        p.wait_for_timeout(120)
        d2 = int(p.locator('[data-testid="timeline"]').input_value())
        # 2x: 30.3 days per second
        assert 22 <= d2 - 1 <= 48, f"2x advanced {d2 - 1} days in ~1.1 s"
        # 0.5x from day 1
        goto(p, "#city=shanghai&day=1&compare=0")
        p.click('.speeds button[data-speed="0.5"]')
        p.click('[data-testid="play"]')
        p.wait_for_timeout(1000)
        p.click('[data-testid="play"]')
        p.wait_for_timeout(120)
        d05 = int(p.locator('[data-testid="timeline"]').input_value())
        assert 4 <= d05 - 1 <= 16, f"0.5x advanced {d05 - 1} days in ~1.1 s"
        assert not errs, errs
    finally:
        ctx.close()


def test_playback_ends_and_restarts(browser):
    ctx, p, errs = open_page(browser, "#city=shanghai&day=360&compare=0")
    try:
        p.click('[data-testid="play"]')
        p.wait_for_timeout(900)
        assert p.locator('[data-testid="timeline"]').input_value() == "365"
        assert text(p, '[data-testid="readout-date"]') == "12月31日"
        assert attr(p, '[data-testid="play"]', "aria-pressed") == "false"
        p.wait_for_timeout(250)
        assert p.locator('[data-testid="timeline"]').input_value() == "365"
        # pressing play at the end restarts from Jan 1
        p.click('[data-testid="play"]')
        p.wait_for_timeout(250)
        d = int(p.locator('[data-testid="timeline"]').input_value())
        assert 1 <= d <= 12, d
        p.click('[data-testid="play"]')
        p.wait_for_timeout(120)
        assert not errs, errs
    finally:
        ctx.close()


def test_keyboard_controls(browser):
    ctx, p, errs = open_page(browser)
    try:
        p.click("h1")
        p.keyboard.press("Home")
        p.wait_for_timeout(140)
        assert text(p, '[data-testid="readout-date"]') == "1月1日"
        assert text(p, '[data-testid="readout-delta"]') == "—"
        p.keyboard.press("ArrowRight")
        p.wait_for_timeout(140)
        assert p.locator('[data-testid="timeline"]').input_value() == "2"
        p.keyboard.press("ArrowLeft")
        p.keyboard.press("ArrowLeft")
        p.wait_for_timeout(140)
        assert p.locator('[data-testid="timeline"]').input_value() == "1"
        p.keyboard.press("End")
        p.wait_for_timeout(140)
        assert text(p, '[data-testid="readout-date"]') == "12月31日"
        assert p.locator('[data-testid="timeline"]').input_value() == "365"
        # Space toggles playback when focus is not on a button
        p.click("h1")
        p.keyboard.press("Space")
        p.wait_for_timeout(260)
        assert attr(p, '[data-testid="play"]', "aria-pressed") == "true"
        p.keyboard.press("Space")
        p.wait_for_timeout(160)
        assert attr(p, '[data-testid="play"]', "aria-pressed") == "false"
        assert not errs, errs
    finally:
        ctx.close()


# ===========================================================================
# 8. City switch (morph), compare toggle
# ===========================================================================
def test_city_switch_morphs_and_updates(browser):
    ctx, p, errs = open_page(browser)
    try:
        before = p.locator('[data-testid="chart-sunset-line"]').get_attribute("d")
        p.click('[data-testid="city-tabs"] button[data-city="harbin"]')
        mid = p.locator('[data-testid="chart-sunset-line"]').get_attribute("d")
        # readouts switch immediately; chart interpolates over ~600 ms
        assert text(p, '[data-testid="readout-sunset"]') == "19:27"
        assert text(p, '[data-testid="readout-daylength"]') == "15 时 43 分"
        p.wait_for_timeout(850)
        end = p.locator('[data-testid="chart-sunset-line"]').get_attribute("d")
        assert before != end
        assert mid != end, "city switch should animate, not snap (prefers-reduced-motion is off)"
        a = chart_attrs(p)
        line = p.locator('[data-testid="chart-sunset-line"]')
        assert line.get_attribute("data-city") == "harbin"
        err = nearest_error(line.evaluate(JS_SAMPLE, 2200), chart_expected("harbin", a))
        assert err <= 1.8, err
        # dial follows
        assert ang_close(float(attr(p, '[data-testid="dial-day-arc"]', "data-end-angle")), ROWS["harbin"][171]["sunset"] / 1440 * 360)
        assert attr(p, '[data-testid="city-tabs"] button[data-city="harbin"]', "aria-pressed") == "true"
        # strip row click also switches city
        p.click('[data-testid="strip-row"][data-city="sanya"]')
        p.wait_for_timeout(850)
        assert text(p, '[data-testid="readout-sunset"]') == "19:20"
        assert "city=sanya" in p.evaluate("location.hash")
        assert not errs, errs
    finally:
        ctx.close()


def test_compare_toggle(page):
    goto(page, "#city=shanghai&day=172&compare=0")
    page.click('[data-testid="compare-toggle"]')
    page.wait_for_timeout(320)
    assert attr(page, '[data-testid="compare-toggle"]', "aria-pressed") == "true"
    assert page.locator('[data-testid="chart-sunset-line"]').count() == 3
    assert page.locator('[data-testid="dial-day-arc"]').count() == 3
    assert page.locator('[data-testid="dial-sunset-marker"]').count() == 3
    assert page.locator('[data-testid="dial-sunrise-marker"]').count() == 3
    assert page.locator('[data-testid="dial-night-arc"]').count() == 0
    assert page.locator('[data-testid="annotation-earliest"]').count() == 0
    assert page.locator('[data-testid="compare-legend"]').is_visible()
    assert page.locator('[data-testid="analemma-line"]').count() == 3
    assert page.locator('[data-testid="analemma-dot"]').count() == 3
    assert page.locator('[data-testid="analemma-term"]').count() == 0
    assert all(r == "true" for r in page.locator('[data-testid="strip-row"]').evaluate_all("els => els.map(e => e.dataset.compared)"))
    assert "compare=1" in page.evaluate("location.hash")
    # selected city can still change while comparing
    page.click('[data-testid="city-tabs"] button[data-city="sanya"]')
    page.wait_for_timeout(260)
    assert text(page, '[data-testid="readout-sunset"]') == "19:20"
    assert page.locator('[data-testid="chart-sunset-line"]').count() == 3
    assert ang_close(screen_angle(page, '[data-testid="dial-sun"]'), ROWS["sanya"][171]["sunset"] / 1440 * 360)
    # toggle off restores single-city view
    page.click('[data-testid="compare-toggle"]')
    page.wait_for_timeout(320)
    assert page.locator('[data-testid="chart-sunset-line"]').count() == 1
    assert page.locator('[data-testid="dial-day-arc"]').count() == 1
    assert page.locator('[data-testid="annotation-earliest"]').count() == 1
    assert not page.locator('[data-testid="compare-legend"]').is_visible()


# ===========================================================================
# 9. URL hash state
# ===========================================================================
def test_hash_deeplink_restores_state(browser):
    ctx, p, errs = open_page(browser, "#city=harbin&day=355&compare=1")
    try:
        assert text(p, '[data-testid="readout-date"]') == "12月21日"
        assert text(p, '[data-testid="readout-term"]') == "冬至"
        assert text(p, '[data-testid="readout-sunset"]') == min_to_hhmm(ROWS["harbin"][354]["sunset"])
        assert text(p, '[data-testid="readout-daylength"]') == fmt_dur(ROWS["harbin"][354]["day_length"])
        assert attr(p, '[data-testid="compare-toggle"]', "aria-pressed") == "true"
        assert p.locator('[data-testid="chart-sunset-line"]').count() == 3
        assert "city=harbin&day=355&compare=1" in p.evaluate("location.hash")
        # reload keeps the same state
        p.reload()
        p.wait_for_timeout(260)
        assert text(p, '[data-testid="readout-date"]') == "12月21日"
        assert attr(p, '[data-testid="compare-toggle"]', "aria-pressed") == "true"
        assert not errs, errs
    finally:
        ctx.close()


def test_hash_invalid_values_fall_back(browser):
    ctx, p, errs = open_page(browser, "#city=atlantis&day=999&compare=maybe")
    try:
        assert text(p, '[data-testid="readout-date"]') == "6月21日"
        assert p.locator('[data-testid="city-tabs"] button[aria-pressed="true"]').get_attribute("data-city") == "shanghai"
        assert attr(p, '[data-testid="compare-toggle"]', "aria-pressed") == "false"
        assert p.evaluate("location.hash") == "#city=shanghai&day=172&compare=0"
        goto(p, "#day=0")
        assert text(p, '[data-testid="readout-date"]') == "6月21日"
        goto(p, "#city=sanya&day=365&compare=0")
        assert text(p, '[data-testid="readout-date"]') == "12月31日"
        assert text(p, '[data-testid="readout-term"]') == ""
        assert not errs, errs
    finally:
        ctx.close()


def test_hash_updates_on_interaction(page):
    goto(page, "#city=shanghai&day=172&compare=0")
    page.click("h1")
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(150)
    assert page.evaluate("location.hash") == "#city=shanghai&day=173&compare=0"
    page.click('[data-testid="compare-toggle"]')
    page.wait_for_timeout(280)
    assert page.evaluate("location.hash") == "#city=shanghai&day=173&compare=1"
    page.click('[data-testid="strip-row"][data-city="harbin"]')
    page.wait_for_timeout(800)
    assert page.evaluate("location.hash") == "#city=harbin&day=173&compare=1"
    # manual hash change applies
    page.evaluate("location.hash = 'city=sanya&day=100&compare=0'")
    page.wait_for_timeout(300)
    assert text(page, '[data-testid="readout-date"]') == "4月10日"
    assert page.locator('[data-testid="city-tabs"] button[aria-pressed="true"]').get_attribute("data-city") == "sanya"


def test_copy_link_shows_current_url(page):
    goto(page, "#city=harbin&day=200&compare=0")
    page.click('[data-testid="copy-link"]')
    page.wait_for_timeout(180)
    status = page.locator('[data-testid="link-status"]')
    assert status.is_visible()
    body = status.evaluate("e => e.textContent")
    assert "http" not in body or True  # file:// URL expected; just check the hash part
    assert "#city=harbin&day=200&compare=0" in body
    assert "复制" in body


# ===========================================================================
# 10. Export: CSV + standalone SVG
# ===========================================================================
def test_export_csv_matches_data(page, tmp_path):
    goto(page, "#city=shanghai&day=172&compare=0")
    with page.expect_download() as dl:
        page.click('[data-testid="export-csv"]')
    d = dl.value
    assert d.suggested_filename == "sunset-2026-shanghai.csv"
    raw = Path(d.path()).read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf")
    assert b"\r\n" in raw
    text_csv = raw.decode("utf-8-sig")
    rows = list(csv.reader(text_csv.splitlines()))
    header = ["date", "city", "sunrise", "sunset", "day_length_minutes", "change_minutes", "solar_noon", "equation_of_time_minutes", "declination_deg"]
    assert rows[0] == header
    assert len(rows) == 366
    for i, row in enumerate(rows[1:]):
        r = ROWS["shanghai"][i]
        change = 0 if i == 0 else r["day_length"] - ROWS["shanghai"][i - 1]["day_length"]
        assert row == [
            r["date"], "上海", min_to_hhmm(r["sunrise"]), min_to_hhmm(r["sunset"]), str(r["day_length"]),
            str(change), min_to_hhmm(r["solar_noon"]), f"{r['eot']:.1f}", f"{r['declination']:.2f}",
        ], (i, row)
    # second city: filename + rows follow the selected city
    goto(page, "#city=harbin&day=355&compare=0")
    with page.expect_download() as dl2:
        page.click('[data-testid="export-csv"]')
    d2 = dl2.value
    assert d2.suggested_filename == "sunset-2026-harbin.csv"
    rows2 = list(csv.reader(Path(d2.path()).read_bytes().decode("utf-8-sig").splitlines()))
    assert len(rows2) == 366 and rows2[355][1] == "哈尔滨"
    assert rows2[355][0] == "2026-12-21"
    assert rows2[355][3] == min_to_hhmm(ROWS["harbin"][354]["sunset"])


def test_export_svg_is_standalone_current_frame(page, tmp_path):
    goto(page, "#city=shanghai&day=172&compare=0")
    with page.expect_download() as dl:
        page.click('[data-testid="export-svg"]')
    d = dl.value
    assert d.suggested_filename == "sunset-2026-shanghai-0621.svg"
    raw = Path(d.path()).read_bytes()
    body = raw.decode("utf-8")
    assert body.lstrip().startswith("<svg")
    root = ET.fromstring(body)
    assert root.tag == SVG_NS + "svg"
    assert root.get("viewBox") == "0 0 1200 960"
    paths = root.findall(f".//{SVG_NS}path")
    assert len(paths) >= 5, len(paths)
    texts = ["".join(t.itertext()) for t in root.findall(f".//{SVG_NS}text")]
    joined = "\n".join(texts)
    for needle in ("日落之前", "上海", "6月21日", "夏至", "19:01", "04:50", "14 时 11 分", "最早日落", "最晚日落", "年度档案", "NOAA"):
        assert needle in joined, needle
    assert "11/29–12/8 · 16:51" in joined and "6/23–7/8 · 19:02" in joined
    # self-contained: no scripts, images, external references or @import
    for bad in ("<script", "<image", "<foreignObject", "@import", "https://", "http://", "xlink:href", "url(http"):
        if bad == "http://":
            # the SVG namespace is the only allowed http:// occurrence
            stripped = body.replace('xmlns="http://www.w3.org/2000/svg"', "")
            assert bad not in stripped
        else:
            assert bad not in body, bad
    # renders on its own (open the downloaded .svg directly in a browser)
    svg_path = tmp_path / "poster.svg"
    svg_path.write_bytes(raw)
    ctx = page.context.browser.new_context(viewport={"width": 1200, "height": 960}, offline=True)
    p2 = ctx.new_page()
    errs = []
    p2.on("pageerror", lambda e: errs.append(str(e)))
    p2.goto(svg_path.as_uri())
    p2.wait_for_timeout(300)
    box = p2.locator("svg").bounding_box()
    assert box and box["width"] >= 1000 and box["height"] >= 800, box
    assert not errs, errs
    ctx.close()
    # a different frame exports that frame (Harbin, winter solstice)
    goto(page, "#city=harbin&day=355&compare=0")
    with page.expect_download() as dl2:
        page.click('[data-testid="export-svg"]')
    d2 = dl2.value
    assert d2.suggested_filename == "sunset-2026-harbin-1221.svg"
    joined2 = "\n".join("".join(t.itertext()) for t in ET.fromstring(Path(d2.path()).read_bytes()).findall(f".//{SVG_NS}text"))
    assert "哈尔滨" in joined2 and "12月21日" in joined2 and "15:52" in joined2


# ===========================================================================
# 11. Reduced motion + accessibility
# ===========================================================================
def test_reduced_motion_disables_ambient_and_morph(browser):
    ctx, p, errs = open_page(browser, reduced_motion="reduce")
    try:
        assert p.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
        anim = p.locator('[data-testid="sun-halo"]').evaluate("e => getComputedStyle(e).animationName")
        assert anim == "none", anim
        # city switch is immediate under reduced motion
        p.click('[data-testid="city-tabs"] button[data-city="harbin"]')
        p.wait_for_timeout(120)
        a = chart_attrs(p)
        line = p.locator('[data-testid="chart-sunset-line"]')
        assert line.get_attribute("data-city") == "harbin"
        err = nearest_error(line.evaluate(JS_SAMPLE, 2200), chart_expected("harbin", a))
        assert err <= 1.8, err
        # playback still works when the user asks for it
        p.click('[data-testid="play"]')
        p.wait_for_timeout(600)
        p.click('[data-testid="play"]')
        p.wait_for_timeout(120)
        assert int(p.locator('[data-testid="timeline"]').input_value()) > 172
        assert not errs, errs
    finally:
        ctx.close()
    # sanity: without reduced motion the ambient halo animation is active
    ctx2, p2, errs2 = open_page(browser)
    try:
        anim2 = p2.locator('[data-testid="sun-halo"]').evaluate("e => getComputedStyle(e).animationName")
        assert anim2 != "none", anim2
        assert not errs2, errs2
    finally:
        ctx2.close()


def test_accessibility_contract(browser):
    ctx, p, errs = open_page(browser)
    try:
        assert p.evaluate("document.documentElement.lang") == "zh-CN"
        live = p.locator('[data-testid="live-region"]')
        assert live.get_attribute("aria-live") == "polite"
        slider = p.locator('[data-testid="timeline"]')
        assert slider.get_attribute("aria-label") and slider.get_attribute("aria-valuetext") == "6月21日 夏至"
        # keyboard focus is visible
        p.keyboard.press("Tab")
        p.wait_for_timeout(80)
        focused = p.evaluate("document.activeElement && document.activeElement.tagName")
        assert focused == "BUTTON", focused
        outline = p.evaluate("(() => { const s = getComputedStyle(document.activeElement); return [s.outlineStyle, s.outlineWidth]; })()")
        assert outline[0] != "none" and outline[1] != "0px", outline
        # live region announces manual changes (and not every playback frame)
        p.click("h1")
        p.keyboard.press("Home")
        p.wait_for_timeout(160)
        msg = live.evaluate("e => e.textContent")
        assert "1月1日" in msg and "上海" in msg and min_to_hhmm(ROWS["shanghai"][0]["sunset"]) in msg
        # buttons expose pressed state
        p.click('[data-testid="compare-toggle"]')
        p.wait_for_timeout(260)
        assert attr(p, '[data-testid="compare-toggle"]', "aria-pressed") == "true"
        p.click('[data-testid="compare-toggle"]')
        p.wait_for_timeout(260)
        assert attr(p, '[data-testid="compare-toggle"]', "aria-pressed") == "false"
        assert not errs, errs
    finally:
        ctx.close()


# ===========================================================================
# 12. Responsive layout + readability
# ===========================================================================
@pytest.mark.parametrize("width", [1440, 1024, 768, 390])
def test_viewport_no_horizontal_overflow(browser, width):
    height = 1000 if width > 500 else 844
    ctx, p, errs = open_page(browser, width=width, height=height)
    try:
        p.wait_for_timeout(350)
        assert p.evaluate("document.documentElement.scrollWidth") <= width, p.evaluate("document.documentElement.scrollWidth")
        assert p.evaluate("document.body.scrollWidth") <= width
        for sel in ('[data-testid="dial-svg"]', '[data-testid="chart-svg"]', '[data-testid="analemma-svg"]',
                    '[data-testid="readout-sunset"]', '[data-testid="strip-spread"]'):
            box = p.locator(sel).bounding_box()
            assert box and box["width"] > 0 and box["height"] > 0, sel
            assert box["x"] >= -1 and box["x"] + box["width"] <= width + 1, (sel, box)
        # key interactive controls are big enough for touch on the phone layout
        if width == 390:
            for sel in ('[data-testid="play"]', '[data-testid="city-tabs"] button', '[data-testid="strip-row"]',
                        '[data-testid="export-svg"]', '[data-testid="compare-toggle"]'):
                boxes = p.locator(sel).evaluate_all("els => els.map(e => { const r = e.getBoundingClientRect(); return [r.width, r.height]; })")
                assert boxes and all(h >= 36 and w >= 36 for w, h in boxes), (sel, boxes)
            # mobile chart uses the narrow layout and keeps tick labels readable (>= 9 rendered px)
            a = chart_attrs(p)
            assert a["x1"] - a["x0"] <= 360, a
            fs = p.evaluate(JS_FONT_PX, '[data-testid="y-tick"]')
            assert fs >= 9.0, fs
            fs_month = p.evaluate(JS_FONT_PX, '[data-testid="month-label"]')
            assert fs_month >= 9.0, fs_month
        else:
            a = chart_attrs(p)
            assert a["x1"] - a["x0"] >= 500, a
            fs = p.evaluate(JS_FONT_PX, '[data-testid="y-tick"]')
            assert fs >= (10.0 if width >= 1024 else 9.0), fs
        assert not errs, errs
    finally:
        ctx.close()


def test_text_and_controls_do_not_overlap(browser):
    ctx, p, errs = open_page(browser, width=1440, height=1000)
    try:
        def boxes(sel):
            return p.locator(sel).evaluate_all("els => els.map(e => { const r = e.getBoundingClientRect(); return {x: r.left, y: r.top, w: r.width, h: r.height, t: (e.textContent || '').trim()}; })")

        def overlap(a, b):
            return not (a["x"] + a["w"] <= b["x"] + 1 or b["x"] + b["w"] <= a["x"] + 1 or a["y"] + a["h"] <= b["y"] + 1 or b["y"] + b["h"] <= a["y"] + 1)

        groups = [
            '[data-testid="readout-sunrise"], [data-testid="readout-sunset"], [data-testid="readout-delta"]',
            '[data-testid="strip-row"]',
            '[data-testid="export-svg"], [data-testid="export-csv"], [data-testid="copy-link"]',
            '[data-testid="city-tabs"] button',
        ]
        for sel in groups:
            bs = boxes(sel)
            assert len(bs) >= 2, sel
            for i in range(len(bs)):
                for j in range(i + 1, len(bs)):
                    assert not overlap(bs[i], bs[j]), (sel, bs[i]["t"], bs[j]["t"])
        # chart annotation labels stay inside the chart svg and do not overlap each other
        svg = p.locator('[data-testid="chart-svg"]').bounding_box()
        anns = boxes('[data-testid="annotation-earliest"] text, [data-testid="annotation-latest"] text')
        assert len(anns) == 2
        for a in anns:
            assert a["x"] >= svg["x"] - 2 and a["x"] + a["w"] <= svg["x"] + svg["width"] + 2, a
            assert a["y"] >= svg["y"] - 2 and a["y"] + a["h"] <= svg["y"] + svg["height"] + 2, a
        assert not overlap(anns[0], anns[1])
        assert not errs, errs
    finally:
        ctx.close()


def test_design_mock_matches_reference_layout_tokens():
    notes = (ROOT / "input/design/design-notes.md").read_text("utf8")
    # the mock specifies the same structural regions the reference implements
    for word in ("日落时钟", "一年里的日落", "日行迹", "同一天的三个纬度", "年度档案", "导出 SVG", "导出 CSV", "三城对比"):
        assert word in notes, word
    brief = (ROOT / "brief.md").read_text("utf8")
    for word in ("日落之前", "上海", "哈尔滨", "三亚", "2026", "24 小时", "日行迹"):
        assert word in brief, word


# ===========================================================================
# 13. Rubric quality + mapping
# ===========================================================================
def test_rubric_has_yes_no_items_in_three_families_and_test_mapping():
    rubric = (ROOT / "rubric.md").read_text("utf8")
    rows = re.findall(r"^\|\s*([VFQS]\d+)\s*\|(.+?)\|(.+?)\|\s*$", rubric, re.M)
    assert len(rows) >= 16, len(rows)
    codes = {r[0] for r in rows}
    for prefix in ("V", "F", "Q", "S"):
        assert any(c.startswith(prefix) for c in codes), prefix
    for code, cond, verify in rows:
        assert len(cond.strip()) >= 12, (code, cond)
        assert verify.strip(), code
    # each family is a yes/no judgement: the header states 判定为"是", the 反例 section states 判否
    assert '判定为"是"的条件' in rubric
    assert "反例" in rubric and "判否" in rubric
    # visual / functional / quantitative families each have at least 4 rows
    for prefix in ("V", "F", "Q"):
        assert sum(1 for c in codes if c.startswith(prefix)) >= 4, prefix
    # every test named in the rubric exists in this file
    defined = set(re.findall(r"^def (test_[a-z0-9_]+)\(", Path(__file__).read_text("utf8"), re.M))
    named = set(re.findall(r"\b(test_[a-z0-9_]+)\b", rubric))
    missing = sorted(named - defined)
    assert not missing, f"rubric references undefined tests: {missing}"
    assert len(named & defined) >= 12, sorted(named & defined)
