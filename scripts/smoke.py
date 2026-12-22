import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[1]
out = root / "evidence"
out.mkdir(exist_ok=True)
uri = (root / "reference/index.html").as_uri()

with sync_playwright() as w:
    b = w.chromium.launch()
    ctx = b.new_context(viewport={"width": 1440, "height": 1000}, offline=True)
    p = ctx.new_page()
    errs = []
    p.on("pageerror", lambda e: errs.append(str(e)))
    p.on("console", lambda m: errs.append("console:" + m.text) if m.type == "error" else None)
    p.goto(uri)
    p.wait_for_timeout(600)
    print("errors:", errs)
    print("title:", p.title())
    print("hash:", p.evaluate("location.hash"))
    for sel in ['[data-testid="readout-date"]', '[data-testid="readout-term"]', '[data-testid="readout-daylength"]',
                '[data-testid="readout-sunrise"]', '[data-testid="readout-sunset"]', '[data-testid="readout-delta"]',
                '[data-testid="day-label"]', '[data-testid="fact-earliest"]', '[data-testid="fact-latest"]',
                '[data-testid="fact-longest"]', '[data-testid="fact-shortest"]', '[data-testid="live-region"]']:
        el = p.locator(sel)
        if el.count():
            txt = el.evaluate("e => e.textContent")
        else:
            txt = None
        print(sel, "=>", repr(txt))
    print("dial arcs:", p.locator('[data-testid="dial-day-arc"]').count(),
          "sun angle:", p.locator('[data-testid="dial-sun"]').get_attribute("data-angle"))
    print("chart lines:", p.locator('[data-testid="chart-sunset-line"]').count(),
          "dots:", p.locator('[data-testid="chart-dot"]').count(),
          "ann:", p.locator('[data-testid="annotation-earliest"]').evaluate("e => e.textContent") if p.locator('[data-testid="annotation-earliest"]').count() else None,
          "|", p.locator('[data-testid="annotation-latest"]').evaluate("e => e.textContent") if p.locator('[data-testid="annotation-latest"]').count() else None)
    print("ana lines:", p.locator('[data-testid="analemma-line"]').count(),
          "terms:", p.locator('[data-testid="analemma-term"]').count(),
          "dot:", p.locator('[data-testid="analemma-dot"]').get_attribute("data-offset") if p.locator('[data-testid="analemma-dot"]').count() else None)
    print("doc height:", p.evaluate("document.documentElement.scrollHeight"), "scrollWidth:", p.evaluate("document.documentElement.scrollWidth"))
    p.screenshot(path=str(out / "smoke-desktop.png"), full_page=True)

    # interactions
    p.click('[data-testid="city-tabs"] button[data-city="harbin"]')
    p.wait_for_timeout(150)
    mid = p.locator('[data-testid="chart-sunset-line"]').get_attribute("d")
    p.wait_for_timeout(800)
    end = p.locator('[data-testid="chart-sunset-line"]').get_attribute("d")
    print("harbin morph changed:", mid != end, "len", len(mid or ""), len(end or ""))
    print("harbin sunset:", p.locator('[data-testid="readout-sunset"]').inner_text(),
          "daylen:", p.locator('[data-testid="readout-daylength"]').evaluate("e => e.textContent"))
    p.click('[data-testid="compare-toggle"]')
    p.wait_for_timeout(300)
    print("compare lines:", p.locator('[data-testid="chart-sunset-line"]').count(),
          "arcs:", p.locator('[data-testid="dial-day-arc"]').count(),
          "legend hidden:", p.locator('[data-testid="compare-legend"]').get_attribute("hidden"))
    p.screenshot(path=str(out / "smoke-compare.png"), full_page=True)
    p.click('[data-testid="compare-toggle"]')
    p.wait_for_timeout(200)
    # day change via keyboard
    p.keyboard.press("Home")
    p.wait_for_timeout(200)
    print("home:", p.locator('[data-testid="readout-date"]').evaluate("e => e.textContent"), "delta:", p.locator('[data-testid="readout-delta"]').inner_text())
    p.keyboard.press("End")
    p.wait_for_timeout(200)
    print("end:", p.locator('[data-testid="readout-date"]').evaluate("e => e.textContent"), "hash:", p.evaluate("location.hash"))

    # mobile
    ctx2 = b.new_context(viewport={"width": 390, "height": 844}, offline=True)
    p2 = ctx2.new_page()
    e2 = []
    p2.on("pageerror", lambda e: e2.append(str(e)))
    p2.goto(uri)
    p2.wait_for_timeout(500)
    print("mobile errors:", e2, "scrollWidth:", p2.evaluate("document.documentElement.scrollWidth"), "height:", p2.evaluate("document.documentElement.scrollHeight"))
    p2.screenshot(path=str(out / "smoke-mobile.png"), full_page=True)
    b.close()
