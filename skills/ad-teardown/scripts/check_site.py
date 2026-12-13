"""check_site.py BASE_URL OUT_DIR

Renders every page of a built research site in headless Chromium (light, plus dark for three pages), reports JS
errors per page, checks the ad page's video loads and seeks, checks block clicks and arrow-key navigation, and saves
screenshots to OUT_DIR. Then look at a few screenshots: this checks behaviour, not layout.
Run with the repo venv's Python (Playwright): /ssd/projects/ecom/meta-ads-library-mcp/venv/bin/python
BASE_URL is the site root, e.g. http://127.0.0.1:8765/site/
"""
import os, sys
from playwright.sync_api import sync_playwright

base, out = sys.argv[1].rstrip("/") + "/", sys.argv[2]
os.makedirs(out, exist_ok=True)
bad = 0
with sync_playwright() as p:
    b = p.chromium.launch()
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    pg.goto(base)
    pg.wait_for_timeout(800)
    ids = pg.evaluate("""() => ({ ads: DATA.ads.map(a => a.id), mods: Object.keys(DATA.modules),
                                  fmts: DATA.formats.map(f => f.id) })""")
    ad = ids["ads"][min(5, len(ids["ads"]) - 1)]
    routes = ["#/", "#/ads", "#/ads?view=table&sort=impr", f"#/ad/{ad}?t=8", "#/formats", "#/hooks", "#/modules",
              f"#/module/{ids['mods'][0]}", "#/mechanism", "#/patterns", "#/funnel", "#/template", "#/port",
              "#/method", "#/report", "#/search?q=the"] + [f"#/format/{f}" for f in ids["fmts"]]
    for scheme in ("light", "dark"):
        pg = b.new_page(viewport={"width": 1440, "height": 900}, color_scheme=scheme)
        errs = []
        pg.on("pageerror", lambda e: errs.append(f"pageerror: {e}"))
        pg.on("console", lambda m: m.type == "error" and errs.append(f"console: {m.text}"))
        for r in routes:
            if scheme == "dark" and r not in ("#/", f"#/ad/{ad}?t=8", "#/hooks"):
                continue
            n0 = len(errs)
            pg.goto(base + r)
            pg.wait_for_timeout(700)
            name = r.strip("#/").replace("/", "-").replace("?", "-").replace("&", "-").replace("=", "") or "overview"
            pg.screenshot(path=os.path.join(out, f"{scheme}-{name}.png"))
            empty = "Not found" in pg.locator("main").inner_text()
            print(f"{scheme:5} {r:34} errors={len(errs) - n0}{'  NOT FOUND' if empty else ''}")
            bad += (len(errs) - n0) + empty
            if r.startswith("#/ad/"):
                v = pg.evaluate("""() => { const v = document.getElementById('vid');
                    return v ? {ready: v.readyState, error: v.error && v.error.code, t: Math.round(v.currentTime)} : 'no video'; }""")
                print("      video:", v, "| highlighted line:", pg.locator(".tr-line.active").count())
        for e in errs:
            print("   ", e)
        if scheme == "light":
            pg.goto(base + "#/")
            pg.wait_for_timeout(500)
            pg.locator(".tl .seg").nth(2).click()
            pg.wait_for_timeout(500)
            print("      block click ->", pg.url.split("#", 1)[1])
            pg.keyboard.press("ArrowRight")
            pg.wait_for_timeout(300)
            print("      → key       ->", pg.url.split("#", 1)[1])
        pg.close()
    b.close()
print("OK" if not bad else f"{bad} problem(s)")
sys.exit(1 if bad else 0)
