"""Takes the homepage's app screens again: el-assets/screen-<name>-<light|dark>.webp (#466). Run it when the questions, the
plan screen or the trade screen change:  python bot/tests_app/site_shots.py
It walks through the real app with the test's pretend database and pretend money. No screen with returns is used."""
import asyncio, io, json, os, subprocess, sys, time
from PIL import Image
from playwright.async_api import async_playwright
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); PORT = 8849; B = f"http://localhost:{PORT}/index.html"
MOCK = "window.__SNAP=" + json.dumps(json.load(open(os.path.join(ROOT, "view", "data.json"), encoding="utf-8"))["data"][0]) + ";\n" + open(os.path.join(ROOT, "bot", "tests_app", "sbmock.js"), encoding="utf-8").read()
ANSWERS = {"born": str(time.localtime().tm_year - 30), "retire": "65", "goal": "retire", "amount": "500", "monthly": "100", "target": "900000", "lump": "never",   # a 30-year-old isn't asked the two questions for people near retirement
           "emergency": "yes", "debt": "no", "income": "steady", "drop": "buy", "past": "held", "swing": "growth", "experience": "some", "account": "taxable"}


async def take(b, theme):
    c = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, service_workers="block", reduced_motion="reduce", color_scheme=theme, is_mobile=True, has_touch=True)
    g = await c.new_page()
    await g.route("**/vendor/supabase-2.119.2.js", lambda r: r.fulfill(body=MOCK, content_type="application/javascript"))
    await g.route("**/auth/v1/settings", lambda r: r.fulfill(body='{"external":{"email":true}}', content_type="application/json"))

    async def keep(name, top, tall):   # top: the element the picture starts at (None: the top of the screen)
        await g.wait_for_timeout(500)
        y = 0 if top is None else round((await g.evaluate("s => document.querySelector(s).getBoundingClientRect().top", top) - 14) * 2)
        Image.open(io.BytesIO(await g.screenshot())).convert("RGB").crop((0, y, 780, y + tall)).save(os.path.join(ROOT, "el-assets", f"screen-{name}-{theme}.webp"), quality=84, method=6)
    await g.goto(B + "#quiz/0"); await g.wait_for_timeout(2500)
    for q, v in ANSWERS.items():
        if q == "drop": await keep("question", "#view :is(h1, h2)", 860)
        if q in ("born", "retire", "amount", "monthly", "target"): await g.fill("#num", v); await g.click("button[type=submit]")
        else: await g.click(f'.opt[data-v="{v}"]')
        await g.wait_for_timeout(250)
    await keep("plan", None, 1540); await g.evaluate("scrollTo(0, 400)"); await keep("mix", "#view .ribs", 860)
    await g.click("#ok"); await g.wait_for_timeout(500)
    for q, v in (("#nm", "Alex Tester"), ("#em", "jake@x.com"), ("#st", "Texas"), ("#pw", "correcthorse1")): await g.fill(q, v)
    await g.check("#adult")
    await g.click("#go"); await g.wait_for_timeout(1000)
    for box in await g.query_selector_all("[data-k]"): await box.check()
    await g.fill("#sig", "Alex Tester"); await g.click("#sign"); await g.wait_for_timeout(1200)
    await g.click('[data-m="bank"]'); await g.fill("#amt", "20000"); await g.click("#done"); await g.wait_for_timeout(900)
    await g.evaluate("window.__mockAddClientPortfolio('jake@x.com')"); await g.reload(); await g.wait_for_timeout(2000)
    await g.goto(B + "#approve"); await g.wait_for_timeout(700); await keep("trade", ".approveLead", 860)
    await c.close()


async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        for theme in ("light", "dark"): await take(b, theme)
        await b.close()

if __name__ == "__main__":
    server = subprocess.Popen([sys.executable, "-m", "http.server", str(PORT)], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); time.sleep(1)
    try: asyncio.run(main())
    finally: server.kill()
