"""Builds the read-only phone app (a PWA) from the bot's records: a folder you can host anywhere static.

    py -m portfolio_bot.build_site OUTPUT_FOLDER [--profile dad_practice]

Only the read-only page and its numbers go in the folder: no code, keys or settings files.
The page has no buttons that trade or change anything."""
import argparse
import json
import os
import re
import shutil
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from portfolio_bot import portfolio_dashboard as PD  # noqa: E402

NAME = "Ellesmont"
BG = "#05090E"

SW = r"""const C = self.registration.scope + "static-pf-v3";
const scope = self.registration.scope;
self.addEventListener("install", e => e.waitUntil(self.skipWaiting()));
self.addEventListener("activate", e => e.waitUntil((async () => {
  const keys = await caches.keys();
  await Promise.all(keys.filter(k => k !== C && (k.startsWith(scope + "static-") || /^pf-v\d+$/.test(k))).map(k => caches.delete(k)));
  await self.clients.claim();
})()));
self.addEventListener("fetch", e => {
  const req = e.request, u = new URL(req.url);
  if (req.method !== "GET" || !u.href.startsWith(scope) || req.headers.has("authorization") ||
      (u.search && !/^\?v=\d+$/.test(u.search)) || req.cache === "no-store") return;
  e.respondWith((async () => {
    let response;
    try { response = await fetch(req); }
    catch (error) {
      const stored = await caches.match(req, {cacheName: C});
      if (stored) return stored;
      throw error;
    }
    if (response.status === 200 && !response.redirected && response.type === "basic" &&
        !/private|no-store/i.test(response.headers.get("cache-control") || "")) {
      try { await (await caches.open(C)).put(req, response.clone()); } catch {}
    }
    return response;
  })());
});
"""


def public_copy(d):
    """The public page shows what the practice portfolio holds and how the bot works, never how it has done.
    Returns, gains, comparisons with the S&P 500 or a fund, and backtested averages are performance claims:
    for an adviser they're advertising that the law limits (testimonials-and-performance rules), and a stranger
    could read them as a promise. They stay inside the signed-in app. Risk facts (worst drops) stay public."""
    d["growth"], d["twin"] = [], []
    d["bench"] = {"label": (d.get("bench") or {}).get("label", "")}
    if isinstance(d.get("last"), dict):
        d["last"] = {k: v for k, v in d["last"].items() if k not in ("deposits", "gain", "return")}
    ins = d.get("insights")
    if isinstance(ins, dict):
        ins.pop("record", None)
    for p in d.get("pilots") or []:
        for k in ("cagr", "up10", "median", "growth", "final"):
            if k in p:
                p[k] = None
    d.pop("tuned", None)                                 # how our settings did against others in tests: also a performance claim
    d["public"] = True
    return d


def build(out, profiles=None):
    data = [d for d in PD.data() if d.get("enabled", True) and (not profiles or d["name"] in profiles)]
    for d in data:                                   # nothing private or internal leaves the PC
        d.pop("log", None)
        d["log"] = public_log(d["name"])
        public_copy(d)
    html = open(os.path.join(HERE, "dashboard.html"), encoding="utf-8").read()
    stamp = datetime.now().strftime("%b %d, %Y %I:%M %p").replace(" 0", " ")
    blob = json.dumps({"updated": stamp, "data": data}, default=str).replace("</", "<\\/")
    head = ('<meta charset="utf-8">\n<meta name="robots" content="noindex, nofollow">\n'
            '<meta name="description" content="Read-only view of a long-term portfolio bot.">')
    html = html.replace('<meta charset="utf-8">', head, 1)
    html = html.replace('href="/manifest.json"', 'href="manifest.json"').replace('href="/apple-touch-icon.png"', 'href="apple-touch-icon.png"')
    html = html.replace("<script>\nconst COLORS", "<script>window.STATIC_DATA=" + blob + ";</script>\n<script>\nconst COLORS", 1)
    html = html.replace("</body>", '<script>if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});</script>\n</body>', 1)
    html = html.replace('\n    <a class="viewbtn" id="opslink" href="/admin" style="text-decoration:none">Ops terminal</a>',
                        '\n    <a class="viewbtn" href="../" style="text-decoration:none;display:inline-flex;align-items:center">Back to Ellesmont</a>')
    assert "window.STATIC_DATA=" in html
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
    with open(os.path.join(out, "manifest.json"), "w") as f:
        json.dump({"name": NAME, "short_name": "Ellesmont", "start_url": "./", "scope": "./", "display": "standalone",
                   "background_color": BG, "theme_color": BG,
                   "icons": [{"src": "icon.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
                             {"src": "icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"}]}, f, indent=1)
    with open(os.path.join(out, "sw.js"), "w") as f:
        f.write(SW)
    icon = os.path.join(HERE, "icon.png")
    shutil.copy(icon, os.path.join(out, "icon.png"))
    try:
        from PIL import Image
        im = Image.open(icon).convert("RGB")
        im.resize((192, 192), Image.LANCZOS).save(os.path.join(out, "icon-192.png"))
        im.resize((180, 180), Image.LANCZOS).save(os.path.join(out, "apple-touch-icon.png"))
    except ImportError:
        shutil.copy(icon, os.path.join(out, "icon-192.png"))
        shutil.copy(icon, os.path.join(out, "apple-touch-icon.png"))
    open(os.path.join(out, ".nojekyll"), "w").close()
    with open(os.path.join(out, "data.json"), "w", encoding="utf-8") as f:     # the client app reads this
        json.dump({"updated": stamp, "data": data}, f, default=str)
    from portfolio_bot import extras as X
    for d in data:
        folder = os.path.join(PD.ROOT, "logs", "portfolio", d["name"])
        title = {"dad_practice": "Practice portfolio"}.get(d["name"], d["name"].replace("_", " ").title())
        for m in (d.get("months") or [])[:24]:
            html_s = X.monthly_statement(folder, m, title)
            if html_s:
                os.makedirs(os.path.join(out, "statements"), exist_ok=True)
                with open(os.path.join(out, "statements", f"{d['name']}-{m}.html"), "w", encoding="utf-8") as f:
                    f.write(html_s)
        for y in ((d.get("tax") or {}).get("years") or [])[:5]:
            try:
                csv_s = X.tax_report_csv(X.tax_report(folder, int(y)))
            except Exception:
                continue
            os.makedirs(os.path.join(out, "tax"), exist_ok=True)
            with open(os.path.join(out, "tax", f"{d['name']}-{y}.csv"), "w", encoding="utf-8") as f:
                f.write(csv_s)
    return stamp


def public_log(name):
    """The public page's feed: only this portfolio's own trades and dividends, nothing else the bot writes down (#501).
    A list of what may show, not of what may not: a new kind of log line stays private until someone adds it here."""
    ok = re.compile(r"^\S+ \S+ +(FILLED |plan: |dividend: |note: Rebalancing)")
    return [l for l in PD_log_lines(name) if ok.match(l)]


def PD_log_lines(name):
    """Last 40 log lines, newest first, without anything that looks like a secret or a web address, or that names another account."""
    p = os.path.join(PD.ROOT, "logs", "portfolio", name, "bot.log")
    if not os.path.exists(p):
        return []
    bad = re.compile(r"(key|token|secret|password|https?://)", re.I)
    other = lambda l: any(n != name for n in re.findall(r"\b(?:client|test)_\w+", l))   # noqa: E731
    lines = [l for l in open(p, encoding="utf-8", errors="replace").read().splitlines() if not other(l)]
    return [l for l in lines[-40:][::-1] if not bad.search(l)]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--profile", action="append")
    a = ap.parse_args()
    print("built", build(a.out, a.profile))


# ---------------------------------------------------------------- publish to GitHub Pages (no git needed)
SITE_CFG = os.path.join(HERE, "site.json")
TOKEN_VAR = "PORTFOLIO_GITHUB_TOKEN"
FORBIDDEN = ['href="/admin"', "C:\\\\", "samlh", "ntfy", "PORTFOLIO_ALPACA", "dashboard_key"]


# ---------------------------------------------------------------- publish-time hardening (#security)
# GitHub Pages can't send security headers, so the pages carry their rules in a <meta> tag. In the repo the app's
# rule allows inline scripts ('unsafe-inline') so people can edit it freely; when the site is built we swap that
# for the exact fingerprints (SHA-256) of the app's own inline scripts. A script injected by an attacker has a
# different fingerprint, so the browser refuses to run it.
import base64 as _b64
import hashlib as _hl
import re as _re

FRAME_GUARD = ("<script>if(window.top!==window.self){document.documentElement.style.display='none';"
               "try{window.top.location=window.location.href}catch(e){}}</script>")
VIEW_CSP = ("default-src 'self'; script-src 'self' {hashes}; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
            "font-src 'self'; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'none'; "
            "worker-src 'self'; manifest-src 'self'")


from html.parser import HTMLParser as _HTMLParser


class _ScriptHashes(_HTMLParser):
    """Hash the literal text of complete inline scripts for the browser policy."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.hashes = []
        self.body = None

    def handle_starttag(self, tag, attrs):
        if tag == "script" and not any(key == "src" for key, _ in attrs):
            self.body = []

    def handle_data(self, data):
        if self.body is not None:
            self.body.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.body is not None:
            digest = _hl.sha256("".join(self.body).encode("utf-8")).digest()
            self.hashes.append("'sha256-" + _b64.b64encode(digest).decode() + "'")
            self.body = None


def _script_hashes(html):
    parser = _ScriptHashes()
    parser.feed(html)
    parser.close()
    return parser.hashes


def harden(folder):
    """Lock scripts to our own on the built site. Returns a short note per page changed."""
    notes = []
    app = os.path.join(folder, "index.html")
    if os.path.exists(app):
        html = open(app, encoding="utf-8").read()
        m = _re.search(r"script-src 'self' 'unsafe-inline'", html)
        if m:
            html = html.replace("script-src 'self' 'unsafe-inline'", "script-src 'self' " + " ".join(_script_hashes(html)), 1)
            open(app, "w", encoding="utf-8").write(html)
            notes.append("index.html: inline scripts pinned by fingerprint")
    view = os.path.join(folder, "view", "index.html")
    if os.path.exists(view):
        html = open(view, encoding="utf-8").read()
        if "Content-Security-Policy" not in html:
            html = html.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n' + FRAME_GUARD, 1)
            meta = '<meta http-equiv="Content-Security-Policy" content="' + VIEW_CSP.format(hashes=" ".join(_script_hashes(html))) + '">'
            html = html.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n' + meta, 1)
            open(view, "w", encoding="utf-8").write(html)
            notes.append("view/index.html: content security policy added")
    return notes


SW_LINE = _re.compile(r'(?m)^(const C = self\.registration\.scope \+ "static-pf-v)\d+(";)')
NOT_THE_APP = {"team.json"}          # rewritten on every publish, and the app reads it fresh


def stamp_version(folder):
    """Give the built sw.js a version number made from the app's own files (#414), so nobody edits it by hand: the same
    app always gets the same number, and any change to it gets a new one, which clears the old offline copies. view/ is left
    out: its numbers change with every bot run, and that isn't an app update. Returns the number, or None without a sw.js."""
    sw = os.path.join(folder, "sw.js")
    if not os.path.exists(sw):
        return None
    text = open(sw, encoding="utf-8").read()
    plain, n = SW_LINE.subn(r"\g<1>0\2", text)
    if n != 1:
        raise SystemExit("NOT publishing: couldn't find the version line in sw.js")
    h = _hl.sha256(plain.encode("utf-8"))
    for r, ds, fs in os.walk(folder):
        ds[:] = sorted(d for d in ds if not (r == folder and d == "view"))
        for fn in sorted(fs):
            path = os.path.join(r, fn)
            rel = os.path.relpath(path, folder).replace(os.sep, "/")
            if rel == "sw.js" or rel in NOT_THE_APP:
                continue
            data = open(path, "rb").read()
            h.update(f"\0{rel}\0{len(data)}\0".encode("utf-8"))
            h.update(data)
    version = 10 ** 9 + int(h.hexdigest(), 16) % (9 * 10 ** 9)      # always 10 digits: never a number from the hand-set days
    with open(sw, "w", encoding="utf-8", newline="") as f:
        f.write(SW_LINE.sub(rf"\g<1>{version}\2", text))
    return version


def safe_to_publish(folder):
    """Refuse to publish if anything private slipped into the built files."""
    for r, _, fs in os.walk(folder):
        for fn in fs:
            if not fn.endswith((".html", ".json", ".js", ".md", ".csv")):
                continue
            text = open(os.path.join(r, fn), encoding="utf-8", errors="replace").read()
            for bad in FORBIDDEN:
                if bad in text:
                    return f"{fn} contains '{bad}'"
    return None


def git_blob_sha(data):
    import hashlib
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _gh(method, url, token, body=None):
    import urllib.request
    req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json",
                                          "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "portfolio-bot",
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return e.code, {}


def publish(token=None, cfg=None):
    """Build the client app and upload only the files that changed. Returns a short status line."""
    import base64
    import tempfile
    cfg = cfg or (json.load(open(SITE_CFG)) if os.path.exists(SITE_CFG) else None)
    token = token or os.environ.get(TOKEN_VAR)
    if not cfg or not cfg.get("repo"):
        return "client app: not set up (no site.json)"
    if not token:
        return "client app: not published (no GitHub token yet -- run set_github_token.bat)"
    out = tempfile.mkdtemp(prefix="pf_site_")
    try:
        build(out, cfg.get("profiles"))
        bad = safe_to_publish(out)
        if bad:
            return f"client app: NOT published, safety check failed ({bad})"
        api = f"https://api.github.com/repos/{cfg['repo']}/contents/"
        branch = cfg.get("branch", "main")
        sent = 0
        prefix = cfg.get("path", "").strip("/")
        files = sorted(os.path.relpath(os.path.join(r, f), out).replace(os.sep, "/") for r, _, fs in os.walk(out) for f in fs)
        for rel in files:
            fn = (prefix + "/" + rel) if prefix else rel
            data = open(os.path.join(out, rel), "rb").read()
            code, cur = _gh("GET", api + fn + "?ref=" + branch, token)
            if code == 200 and cur.get("sha") == git_blob_sha(data):
                continue                                          # unchanged
            body = {"message": f"Refresh {fn}", "content": base64.b64encode(data).decode(), "branch": branch}
            if code == 200:
                body["sha"] = cur["sha"]
            code, _ = _gh("PUT", api + fn, token, body)
            if code not in (200, 201):
                return f"client app: upload of {fn} failed (GitHub said {code}; check the token)"
            sent += 1
        return f"client app: published ({sent} file(s) changed)" if sent else "client app: already up to date"
    finally:
        shutil.rmtree(out, ignore_errors=True)
