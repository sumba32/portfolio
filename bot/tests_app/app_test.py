"""Browser test of the whole app against a fake database (no real accounts, no network).
Run from the repo root:  python bot/tests_app/app_test.py     (needs: pip install playwright && playwright install chromium)
It serves the repo on localhost, swaps the Supabase library for tests_app/sbmock.js, then walks through:
owner sign-up + two-step code, Admin (notice, invite-only sign-ups, invite code, CSV export, test clients, pause-all,
terminal), a client blocked without an invite then signing up with one, the 17 questions, funding, Home, updates,
approving trades, and the admin client view + practice cash. It prints ERRORS: [] when the page threw nothing."""
import asyncio, json, os, subprocess, sys, time
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(os.path.dirname(HERE))
B = "http://localhost:8811/"
SNAP = "window.__SNAP=" + json.dumps(json.load(open(os.path.join(REPO, "view", "data.json")))["data"][0]) + ";\n"
MOCK = SNAP + open(os.path.join(HERE, "sbmock.js")).read()
SERVER = subprocess.Popen([sys.executable, "-m", "http.server", "8811"], cwd=REPO, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1)
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); errs=[]
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, service_workers="block", accept_downloads=True)
        pg = await ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type=="error" and errs.append("console: "+m.text))
        pg.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
        await pg.route("**/vendor/supabase-2.119.2.js", lambda r: r.fulfill(body=MOCK, content_type="application/javascript"))
        await pg.goto(B, wait_until="networkidle"); await pg.wait_for_timeout(900)
        async def check_appearance(selector):
            await pg.wait_for_selector(selector)
            for width in (1280, 390, 320):
                await pg.set_viewport_size({"width": width, "height": 844})
                for _ in range(2):
                    before = await pg.evaluate("document.documentElement.dataset.theme")
                    await pg.click("#appearance")
                    await pg.wait_for_timeout(100)
                    assert await pg.evaluate("""old => {
                        const theme = document.documentElement.dataset.theme;
                        return theme !== old && theme === localStorage.getItem('ballastline.theme');
                    }""", before)
                    assert await pg.evaluate("""sel => {
                        const nodes = document.querySelectorAll(sel + ', .top, .mixBox, .performance, #appearance');
                        return [...nodes].every(el => el.scrollWidth <= el.clientWidth + 1 &&
                            el.getBoundingClientRect().right <= innerWidth + 1);
                    }""", selector), (selector, width)
            await pg.set_viewport_size({"width": 390, "height": 844})
            print("Appearance OK", selector, "both themes at 320, 390 and 1280px")

        await check_appearance(".intro")
        await pg.click("#appearance")
        saved = await pg.evaluate("document.documentElement.dataset.theme")
        await pg.reload(wait_until="networkidle")
        assert await pg.evaluate("document.documentElement.dataset.theme") == saved
        await pg.click("#appearance")
        # --- owner signs up, two-step, admin
        await pg.click("text=Get started"); await pg.wait_for_timeout(300)
        await pg.fill("#nm","Sam Owner"); await pg.fill("#em","electrichockey10@gmail.com"); await pg.fill("#st","California"); await pg.fill("#pw","correcthorse1")
        # --- legal pages open without signing in; sign-up refuses until the terms box is checked
        for page, head in (("terms", "Terms of use"), ("privacy", "Privacy policy"), ("disclosures", "Disclosures")):
            await pg.goto(B+"#"+page); await pg.wait_for_timeout(400)
            h1 = await pg.inner_text("h1"); n = await pg.evaluate("document.querySelectorAll('.legal h2').length")
            print("LEGAL:", page, h1, n, "sections, footer:", await pg.evaluate("!!document.querySelector('footer.site a[href=\"#terms\"]')")); assert h1 == head and n >= 5
        await pg.goto(B+"#signup"); await pg.wait_for_timeout(400)
        await pg.fill("#nm","Sam Owner"); await pg.fill("#em","electrichockey10@gmail.com"); await pg.fill("#st","California"); await pg.fill("#pw","correcthorse1")
        await pg.click("#go"); await pg.wait_for_timeout(400)
        print("NO TERMS TOAST:", await pg.evaluate("[...document.querySelectorAll('.toast')].map(t=>t.textContent).join(' / ')"))
        assert "#signup" in pg.url
        await pg.check("#tos")
        await pg.click("#go"); await pg.wait_for_timeout(600)
        await pg.goto(B+"#code"); await pg.wait_for_timeout(700); await pg.fill("#c","123456"); await pg.click("button[type=submit]"); await pg.wait_for_timeout(1000)
        await pg.goto(B+"#admin"); await pg.wait_for_timeout(1200); await pg.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
        print("SYSTEM:", (await pg.inner_text("#sys"))[:260].replace("\n"," | "))
        await pg.fill("#nt","Markets closed Thursday for the holiday."); await pg.check("#na"); await pg.select_option("#nl","warn"); await pg.click("#ns"); await pg.wait_for_timeout(500)
        await pg.select_option("#smode","invite"); await pg.click("#ssave"); await pg.wait_for_timeout(500)
        await pg.fill("#inote","Jake"); await pg.fill("#iuses","1"); await pg.click("#imake"); await pg.wait_for_timeout(600)
        code = await pg.evaluate("window.__mockDB().invites[0].code"); print("INVITE:", code)
        print("SIGNUPS:", (await pg.inner_text("#signups"))[:200].replace("\n"," | "))
        async with pg.expect_download() as dl: await pg.click("#csv")
        d = await dl.value; path = await d.path(); print("CSV:", open(path).read().splitlines()[:2])
        await pg.click("#tmake"); await pg.wait_for_timeout(500)
        print("TESTCMD:", await pg.evaluate("window.__mockDB().commands.map(c=>c.portfolio_id+' '+c.action+' '+(c.value||'')).join(', ')"))
        await pg.click("#kill"); await pg.wait_for_timeout(500)
        await pg.fill("#cmd","health"); await pg.press("#cmd","Enter"); await pg.wait_for_timeout(300)
        print("TERM:", (await pg.inner_text("#out"))[-260:].replace("\n"," | "))
        await pg.screenshot(path=os.path.join(HERE, "admin1.png"), full_page=True)
        await pg.evaluate("const S=window.__mockDB(); S.session=null; localStorage.MOCKDB=JSON.stringify(S)"); await pg.goto(B+"#welcome"); await pg.reload(); await pg.wait_for_timeout(800)
        # --- client: no code refused, with code ok
        await pg.goto(B+"#signup"); await pg.wait_for_timeout(400)
        await pg.fill("#nm","Jake Client"); await pg.fill("#em","jake@x.com"); await pg.fill("#st","Texas"); await pg.fill("#pw","correcthorse1")
        await pg.check("#tos")
        await pg.click("#go"); await pg.wait_for_timeout(500)
        print("NO CODE TOAST:", await pg.evaluate("[...document.querySelectorAll('.toast')].map(t=>t.textContent).join(' / ')"))
        await pg.fill("#inv", code.lower()); await pg.click("#go"); await pg.wait_for_timeout(900)
        print("after code signup at:", pg.url.split("#")[-1])
        A={"born":"1990","retire":"65","goal":"retire","amount":"20000","monthly":"500","target":"900000","lump":"never","share":"half","pension":"half","emergency":"yes","debt":"no","income":"steady","drop":"hold","past":"held","swing":"growth","experience":"some","account":"roth"}
        for k in ["born","retire","goal","amount","monthly","target","lump","share","pension","emergency","debt","income","drop","past","swing","experience","account"]:
            if k in ("born","retire","amount","monthly","target"): await pg.fill("#num",A[k]); await pg.click("button[type=submit]")
            else: await pg.click(f'.opt[data-v="{A[k]}"]')
            await pg.wait_for_timeout(120)
        await pg.wait_for_timeout(300); await pg.click("#ok"); await pg.wait_for_timeout(300)
        for cb in await pg.query_selector_all("[data-k]"): await cb.check()
        await pg.fill("#sig","Jake Client"); await pg.click("#sign"); await pg.wait_for_timeout(300)
        await pg.click('[data-m="bank"]'); await pg.wait_for_timeout(200); await pg.fill("#amt","20000"); await pg.click("#done"); await pg.wait_for_timeout(900)
        print("SETTING UP:", (await pg.inner_text("main"))[:330].replace("\n"," | "))
        await pg.evaluate("window.__mockAddClientPortfolio('jake@x.com'); window.__mockAlert('jake@x.com','Plan ready'); window.__mockAlert('electrichockey10@gmail.com','not for jake')")
        await pg.goto(B+"#home"); await pg.reload(); await pg.wait_for_timeout(1500)
        await check_appearance(".balance")
        if await pg.locator("#ch").count():
            await pg.locator("#compare").uncheck()
            await pg.locator("#inspect").press("Home")
            assert await pg.locator("#marketKey").is_hidden()
            assert "Portfolio" in await pg.inner_text("#reading")
            await pg.locator("#compare").check()
        txt = await pg.inner_text("main"); print("HOME:", txt[:900].replace("\n"," | "))
        await pg.screenshot(path=os.path.join(HERE, "home.png"), full_page=True)
        await pg.wait_for_timeout(4500)
        print("SEEN:", await pg.evaluate("window.__mockDB().alerts.map(a=>a.title+':'+a.seen).join(', ')"))
        await pg.goto(B+"#activity"); await pg.wait_for_timeout(500); print("ACTIVITY:", (await pg.inner_text("main"))[:160].replace("\n"," | "))
        await pg.goto(B+"#approve"); await pg.wait_for_timeout(500); await pg.click("#ya"); await pg.wait_for_timeout(500)
        print("APPROVE TOAST:", await pg.evaluate("[...document.querySelectorAll('.toast')].map(t=>t.textContent).join(' / ')"))
        await pg.goto(B+"#settings"); await pg.wait_for_timeout(400); await pg.click("#out1"); await pg.wait_for_timeout(600)
        # --- owner again: client detail, practice cash
        await pg.goto(B+"#signin"); await pg.wait_for_timeout(400); await pg.fill("#em","electrichockey10@gmail.com"); await pg.fill("#pw","correcthorse1"); await pg.click("#go"); await pg.wait_for_timeout(900)
        print("owner after sign-in at:", pg.url.split("#")[-1])
        if "code" in pg.url: await pg.fill("#c","123456"); await pg.click("button[type=submit]"); await pg.wait_for_timeout(1000)
        await pg.goto(B+"#admin"); await pg.wait_for_timeout(1300); await pg.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
        await pg.fill("#cq","jake"); await pg.wait_for_timeout(200)
        await pg.click("[data-cl]"); await pg.wait_for_timeout(400)
        print("DETAIL:", (await pg.inner_text("#cdetail"))[:420].replace("\n"," | "))
        await pg.click("#cgo"); await pg.wait_for_timeout(600)
        await pg.fill("#cash","2500"); await pg.click('#ctl [data-a="add_cash"]'); await pg.wait_for_timeout(600)
        print("CMDS:", await pg.evaluate("window.__mockDB().commands.map(c=>c.portfolio_id+' '+c.action+' '+(c.value||'')).join(', ')"))
        print("ALERTS CARD:", (await pg.inner_text("#alerts"))[:200].replace("\n"," | "))
        await pg.screenshot(path=os.path.join(HERE, "admin2.png"), full_page=True)
        print("ERRORS:", errs)
        await b.close()
try:
    asyncio.run(main())
finally:
    SERVER.terminate()
