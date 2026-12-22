#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Rebuild the visual evidence in evidence/ from the reference deliverable.

    python scripts/make_evidence.py

Outputs:
    evidence/desktop-1440.png     full page, 上海 / 6月21日 / 单城
    evidence/compare-1440.png     full page, 三城对比 (Harbin selected)
    evidence/mobile-390.png       full page, 390x844, narrow chart
    evidence/export-sample.svg    downloaded via the page's 导出 SVG button
    evidence/export-poster.png    the downloaded SVG opened on its own
    evidence/export-sample.csv    downloaded via the page's 导出 CSV button
"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
REF = ROOT / "reference" / "index.html"
OUT = ROOT / "evidence"
URI = REF.as_uri()


def main() -> int:
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as w:
        browser = w.chromium.launch()
        # --- desktop: single city + compare
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, offline=True)
        page = ctx.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(URI)
        page.wait_for_timeout(500)
        page.screenshot(path=str(OUT / "desktop-1440.png"), full_page=True)
        page.click('[data-testid="compare-toggle"]')
        page.wait_for_timeout(350)
        page.click('[data-testid="city-tabs"] button[data-city="harbin"]')
        page.wait_for_timeout(850)
        page.screenshot(path=str(OUT / "compare-1440.png"), full_page=True)
        # export from the single-city default frame (Shanghai, 6/21)
        page.click('[data-testid="compare-toggle"]')
        page.click('[data-testid="city-tabs"] button[data-city="shanghai"]')
        page.wait_for_timeout(850)
        with page.expect_download() as dl:
            page.click('[data-testid="export-svg"]')
        svg_bytes = Path(dl.value.path()).read_bytes()
        (OUT / "export-sample.svg").write_bytes(svg_bytes)
        with page.expect_download() as dl2:
            page.click('[data-testid="export-csv"]')
        (OUT / "export-sample.csv").write_bytes(Path(dl2.value.path()).read_bytes())
        ctx.close()
        assert not errors, errors

        # --- the exported poster on its own
        ctx2 = browser.new_context(viewport={"width": 1200, "height": 960}, offline=True)
        p2 = ctx2.new_page()
        p2.goto((OUT / "export-sample.svg").as_uri())
        p2.wait_for_timeout(450)
        # full_page screenshots of standalone SVG documents hang in Chromium; the viewport is 1200x960
        p2.screenshot(path=str(OUT / "export-poster.png"))
        ctx2.close()

        # --- mobile
        ctx3 = browser.new_context(viewport={"width": 390, "height": 844}, offline=True)
        p3 = ctx3.new_page()
        p3.goto(URI)
        p3.wait_for_timeout(500)
        p3.screenshot(path=str(OUT / "mobile-390.png"), full_page=True)
        ctx3.close()
        browser.close()
    for name in ("desktop-1440.png", "compare-1440.png", "mobile-390.png", "export-poster.png",
                 "export-sample.svg", "export-sample.csv"):
        p = OUT / name
        print(f"{name}: {p.stat().st_size} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
