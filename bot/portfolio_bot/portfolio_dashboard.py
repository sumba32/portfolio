"""Portfolio dashboard -- http://localhost:8795  (this computer only; family money stays off the internet).

  py -m portfolio_bot.portfolio_dashboard           this PC only
  py -m portfolio_bot.portfolio_dashboard --phone   also your own phone, through Tailscale (free, private).
       Only devices signed in to YOUR Tailscale account can reach it (addresses 100.64.0.0/10). Anyone else --
       on your Wi-Fi or the internet -- is refused. Nothing is opened to the public internet.
"""
import csv
import ipaddress
import json
import re
import os
import sys
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from portfolio_bot import planner
from portfolio_bot import glide
from portfolio_bot import extras as X
from portfolio_bot import location
PORT = 8795
PHONE = "--phone" in sys.argv
TAILNET = [ipaddress.ip_network("100.64.0.0/10"), ipaddress.ip_network("fd7a:115c:a1e0::/48")]


def from_tailnet(ip):
    try:
        a = ipaddress.ip_address(ip.split("%")[0])
        if getattr(a, "ipv4_mapped", None):
            a = a.ipv4_mapped
        return any(a in n for n in TAILNET)
    except ValueError:
        return False


def tailnet_host(host):
    """Host header must be a Tailscale address or Tailscale name (blocks DNS-rebinding tricks)."""
    if host.endswith(".ts.net") or ("." not in host and host.isascii() and host.replace("-", "").isalnum()):
        return True
    return from_tailnet(host.strip("[]"))
_mc = {}
AUDIT = os.path.join(ROOT, "logs", "portfolio", "admin_audit.csv")


def audit(ip, action, profile, value, code):
    """Every change made from the dashboard or the admin console, kept forever (advisers must keep these records)."""
    try:
        new = not os.path.exists(AUDIT)
        os.makedirs(os.path.dirname(AUDIT), exist_ok=True)
        with open(AUDIT, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time", "from", "action", "profile", "value", "result"])
            w.writerow([datetime.now().isoformat(timespec="seconds"), "this PC" if ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1") else "app" if ip == "cloud" else "phone (" + ip + ")",
                        action.replace("/api/", ""), profile, value, "ok" if code == 200 else f"refused ({code})"])
    except OSError:
        pass


def plan_defaults(prof):
    p = prof.get("plan", {})
    return (float(p.get("spend_per_month", 0)), float(p.get("years", 30)), float(p.get("add_per_month", 0)),
            bool(p.get("guardrails", False)), float(p.get("other_income_per_month", 0)), float(p.get("other_income_starts_in_years", 0)))


def managed_value(plan):
    if not plan:
        return 0.0
    return sum(h["value"] for h in plan.get("holdings", []) if h.get("class") != "not managed") + plan.get("cash", 0)


def mc(name, targets, value, spend, years, add, guard=False, income=0.0, income_in=0.0):
    key = (name, round(value, -2), spend, years, add, guard, income, income_in, tuple(sorted(targets.items())), date.today().isoformat())
    if key not in _mc:
        _mc.clear() if len(_mc) > 200 else None
        _mc[key] = planner.will_it_last(targets, value, spend, years, add, guardrails=guard, income=income, income_in=income_in)
    return _mc[key]


# Approximate yearly fund fees (expense ratios). They change -- confirm on the fund's own page.
FEES = {"VTI": 0.03, "ITOT": 0.03, "SCHB": 0.03, "VOO": 0.03, "IVV": 0.03, "SPYM": 0.02, "SPLG": 0.02, "SPY": 0.0945,
        "VXUS": 0.05, "IXUS": 0.07, "BND": 0.03, "AGG": 0.03, "QQQ": 0.20, "QQQM": 0.15, "SCHD": 0.06,
        "VTSAX": 0.04, "VFIAX": 0.04, "FXAIX": 0.015, "FZROX": 0.0, "VTIAX": 0.12, "VBTLX": 0.04,
        "FSKAX": 0.015, "FTIHX": 0.06, "FZILX": 0.0, "FSPSX": 0.035, "FXNAX": 0.025, "VEA": 0.03, "IEFA": 0.07, "SCHZ": 0.03,
        "VFORX": 0.08, "VTTVX": 0.08, "VTHRX": 0.08, "VFIFX": 0.08}
_quotes = {"t": 0, "data": {}}


def fee_report(plan):
    if not plan:
        return []
    out = []
    for h in plan.get("holdings", []):
        er = FEES.get(h["symbol"])
        out.append({"symbol": h["symbol"], "fee": er, "yearly_cost": round(h["value"] * er / 100, 2) if er is not None else None,
                    "single_stock": er is None and h.get("class") == "not managed"})
    return out


def quotes(symbols):
    import time
    if time.time() - _quotes["t"] > 60 or not set(symbols) <= set(_quotes["data"]):
        try:
            from portfolio_bot import brokers
            now, prev = brokers.closing_prices(sorted(set(symbols) | {"SPY", "QQQ", "VTI", "BND", "VXUS"}))
            _quotes["data"] = {s: {"price": now[s], "chg": (now[s] / prev[s] - 1) if prev.get(s) else 0} for s in now}
            _quotes["t"] = time.time()
        except Exception as e:
            return {"error": str(e)}
    return _quotes["data"]


def profiles():
    d = os.path.join(HERE, "profiles")
    return sorted(f[:-5] for f in os.listdir(d) if f.endswith(".json"))


def requested_profile(query):
    """Only return a canonical local profile, never a path from the request."""
    requested = (query.get("profile") or [""])[0]
    for configured in profiles():
        if configured == requested and re.fullmatch(r"[A-Za-z0-9_-]+", configured):
            return configured
    return None


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def twr(snaps, bench=None):
    """Time-weighted growth of $1 for the bot, SPY and (if tracked) the target-date fund."""
    bv = {b["date"]: float(b["value"]) for b in (bench or [])}
    bot, spy, tdf, out = 1.0, 1.0, 1.0, []
    for i, r in enumerate(snaps):
        if i:
            p = snaps[i - 1]
            dep = float(r["deposits"]) - float(p["deposits"])
            pe = float(p["equity"])
            if pe > 0:
                bot *= (float(r["equity"]) - dep) / pe
            spy *= float(r["spy"]) / float(p["spy"])
            if bv.get(p["date"]) and r["date"] in bv:
                tdf *= (bv[r["date"]] - dep) / bv[p["date"]]
        row = {"date": r["date"], "bot": round(bot, 5), "spy": round(spy, 5)}
        if bv and r["date"] in bv:
            row["tdf"] = round(tdf, 5)
        out.append(row)
    return out


def paycheck_info(prof, state):
    pc = dict(prof.get("paycheck") or {})
    g = prof.get("glide") or {}
    born = g.get("born")
    info = {"enabled": bool(pc.get("enabled")), "amount": pc.get("amount", 0), "start": pc.get("start"), "day": pc.get("day", 1),
            "last_month": state.get("paycheck_month"), "born": born}
    trad = sum(float(a.get("value", 0)) for a in prof.get("accounts", []) if a.get("type") == "traditional")
    if born:
        info["rmd_age"] = X.rmd_age(born)
        info["rmd_year"] = born + info["rmd_age"]
        if trad:
            yr = max(date.today().year, info["rmd_year"])
            info["rmd_first"] = X.rmd_estimate(born, trad, yr)[0] if yr == info["rmd_year"] else X.rmd_estimate(born, trad, yr)[0]
            info["traditional_value"] = trad
    return info


PILOTS = [
    ("Steady", "Mostly bonds. Smallest drops, slowest growth.", {"US stocks": 28, "World stocks": 12, "Bonds": 60}),
    ("Balanced", "The classic 60/40.", {"US stocks": 42, "World stocks": 18, "Bonds": 40}),
    ("Moderate", "A bit more growth than 60/40.", {"US stocks": 49, "World stocks": 21, "Bonds": 30}),
    ("Growth", "80% stocks. Bigger drops, more growth.", {"US stocks": 56, "World stocks": 24, "Bonds": 20}),
    ("All stocks", "No bonds. Only for money not needed for 10+ years.", {"US stocks": 70, "World stocks": 30, "Bonds": 0}),
]
_pilot_cache = {}


def pilots():
    key = (planner.HIST, os.path.getmtime(planner.HIST) if os.path.exists(planner.HIST) else 0)
    if key not in _pilot_cache:
        out = []
        for name, desc, t in PILOTS:
            rec = planner.track_record(t)
            st = planner.stress(t, 100) or []
            out.append({"name": name, "desc": desc, "targets": t,
                        "cagr": rec["cagr"] if rec else None,
                        "worst_crash": min([c["change"] for c in st], default=None),
                        "up10": next((w["up"] for w in (rec or {}).get("windows", []) if w["years"] == 10), None),
                        "worst1": next((w["worst"] for w in (rec or {}).get("windows", []) if w["years"] == 1), None)})
        _pilot_cache.clear(); _pilot_cache[key] = out
    return _pilot_cache[key]


def control_of(prof):
    if prof.get("mode") == "shadow":
        return "suggest"
    c = prof.get("control")
    return c if c in ("suggest", "approve", "auto") else ("approve" if prof.get("approval") else "auto")


def trust(name, prof, snaps, twin, log_lines):
    """The checklist that has to be green before Autopilot should be trusted."""
    d = os.path.join(ROOT, "logs", "portfolio", name)
    days = len(snaps)
    errs = [l for l in log_lines[-2000:] if ("ERROR" in l or "ORDER FAILED" in l) and l[:10] >= (date.fromordinal(date.today().toordinal() - 30)).isoformat()]
    band = prof["rules"].get("band_pct", 5)
    inside = total = 0
    for r in snaps:
        eq = float(r["equity"]) - float(r.get("cash") or 0)
        if eq <= 0:
            continue
        total += 1
        ok = all(abs(float(r.get(c) or 0) / eq * 100 - s["target"]) < band + 0.5 for c, s in prof["classes"].items() if c in r)
        inside += ok
    dec = read_csv(os.path.join(d, "decisions.csv"))
    yes = sum(1 for x in dec if x["choice"] == "approved")
    gap = None
    if twin:
        a = twin[-1]
        gap = (a["bot"] - a["twin"]) / a["twin"] if a["twin"] else None
    shadow = prof.get("mode") == "shadow"
    items = [
        {"id": "days", "label": "Ran for 3 months (60+ market days)", "ok": days >= 60, "detail": f"{days} days so far"},
        {"id": "errors", "label": "No errors or failed orders in the last 30 days", "ok": not errs and days >= 5, "detail": f"{len(errs)} problem(s)" if errs else "clean"},
        {"id": "band", "label": "Kept the mix inside its limits 95%+ of days", "ok": total >= 20 and inside / total >= 0.95,
         "detail": f"{inside / total:.0%} of {total} days" if total else "not enough days yet"},
        {"id": "twin", "label": "Kept up with the do-nothing twin (within 3%)", "ok": gap is not None and gap >= -0.03 and len(twin) >= 40,
         "detail": (f"{gap:+.1%} after {len(twin)} days" if gap is not None else "starts after the first check") if not shadow else "not used for read-only portfolios"},
        {"id": "agree", "label": "You reviewed 10+ plans and agreed with 90%+", "ok": len(dec) >= 10 and yes / len(dec) >= 0.9,
         "detail": f"{yes} of {len(dec)} approved" if dec else "no reviews yet -- use 'Ask me first' for a while"},
    ]
    if shadow:
        items = [i for i in items if i["id"] != "twin"]
    need_ask = [i for i in items if i["id"] in ("days", "errors")]
    return {"items": items, "ask_ready": all(i["ok"] for i in need_ask) or days >= 5 and not errs,
            "auto_ready": all(i["ok"] for i in items), "score": sum(i["ok"] for i in items), "of": len(items)}


def withdraw_plan(name, amount):
    """Advice: which sells free up `amount` with the least tax. Never places orders."""
    from portfolio_bot import run_portfolio as R, engine as E
    prof = glide.apply(json.load(open(os.path.join(HERE, "profiles", name + ".json"))))
    store = R.Store(name)
    pp = os.path.join(store.dir, "plan.json")
    if not os.path.exists(pp):
        return {"error": "No check has run yet."}
    plan = json.load(open(pp))
    prices = {h["symbol"]: h["price"] for h in plan.get("holdings", []) if h.get("price")}
    broker = R.make_broker(prof, store)
    cash, pos = broker.account()
    if broker.kind == "shadow":
        lots = [E.Lot(s, q, c if c else prices.get(s, 0), b) for s, q, c, b in broker.lot_rows]
    else:
        lots = R.lots_from(store.load_state())
    pos = {s: q for s, q in pos.items() if s in prices}
    p = E.raise_cash(prof, pos, cash, prices, lots, amount, date.today())
    return {"orders": [{"symbol": o.symbol, "dollars": round(o.dollars, 2), "est_tax": round(o.est_tax, 2), "reason": o.reason} for o in p.orders],
            "notes": p.notes, "blocked": p.blocked, "est_tax": round(p.est_tax, 2), "drift": p.drift}


def save_profile(name, prof):
    path = os.path.join(HERE, "profiles", name + ".json")
    tmp = path + ".tmp"
    json.dump(prof, open(tmp, "w"), indent=2)
    os.replace(tmp, path)


def twin_growth(snaps, twin):
    """Bot value vs. the lazy twin on the same dates (both include the same deposits)."""
    t = {r["date"]: float(r["twin"]) for r in twin}
    return [{"date": r["date"], "bot": float(r["equity"]), "twin": t[r["date"]]} for r in snaps if r["date"] in t]


def display_plan(plan):
    """Reconcile incident #325 for display only. Never edit stored decisions or orders."""
    warning = "Buys would need more cash than the account has (no borrowing allowed)."
    if not isinstance(plan, dict) or plan.get("mode") != "sim" or plan.get("status") != "blocked":
        return plan
    if plan.get("orders") != [] or plan.get("blocked") != [warning]:
        return plan
    cash = plan.get("cash")
    if type(cash) not in (int, float) or not 0 <= cash < float("inf"):
        return plan
    try:
        day = date.fromisoformat(plan["date"])
    except (ValueError, TypeError, KeyError):
        return plan
    if day > date(2026, 12, 18):
        return plan
    # The corrected check in engine.safety cannot block zero buys against nonnegative spare cash.
    return dict(plan, status="nothing to do", blocked=[],
                previous_check={"status": plan["status"], "blocked": plan["blocked"],
                                "reason": "No orders were placed. The original cash warning was a false alarm (#325)."})


def data():
    out = []
    for name in profiles():
        prof = glide.apply(json.load(open(os.path.join(HERE, "profiles", name + ".json"))))
        d = os.path.join(ROOT, "logs", "portfolio", name)
        plan = json.load(open(os.path.join(d, "plan.json"))) if os.path.exists(os.path.join(d, "plan.json")) else None
        state = json.load(open(os.path.join(d, "state.json"))) if os.path.exists(os.path.join(d, "state.json")) else {}
        snaps = read_csv(os.path.join(d, "snapshots.csv"))
        trades = read_csv(os.path.join(d, "trades.csv"))[-3000:]     # the whole history (owners see every move)
        log_all = []
        if os.path.exists(os.path.join(d, "bot.log")):
            log_all = open(os.path.join(d, "bot.log"), encoding="utf-8").read().splitlines()
        log = log_all[-40:]
        lots = state.get("lots", [])
        twin = read_csv(os.path.join(d, "twin.csv"))
        bench = read_csv(os.path.join(d, "bench.csv"))
        lots_by_sym = {}
        for l in lots:
            lots_by_sym[l["symbol"]] = lots_by_sym.get(l["symbol"], 0) + l["qty"] * l["cost"]
        try:
            fee_finds = X.fee_findings([h for h in (plan or {}).get("holdings", [])], FEES, lots_by_sym,
                                       prof.get("account_type", "taxable") == "taxable",
                                       cache_path=os.path.join(ROOT, "logs", "portfolio", "fee_cache.json"))
        except Exception:
            fee_finds = []
        yr = date.today().year
        try:
            tax = {k: v for k, v in X.tax_report(d, yr).items() if k not in ("rows", "dividend_rows")}
            tax["years"] = sorted({r["sold"][:4] for r in read_csv(os.path.join(d, "realized.csv"))} | {str(yr)}, reverse=True)
        except Exception:
            tax = None
        targets = {c: s["target"] for c, s in prof["classes"].items()}  # noqa
        mv = managed_value(plan)
        spend, years, add, guard, income, income_in = plan_defaults(prof)
        if spend <= 0 and mv > 0:
            spend = round(mv * 0.04 / 12, -1)          # starting guess: the classic 4%-a-year rule
        try:
            insights = {"record": planner.track_record(targets), "stress": planner.stress(targets, mv),
                        "panic": planner.panic(targets, mv), "fees": fee_report(plan),
                        "last": mc(name, targets, mv, spend, years, add, guard, income, income_in) if mv > 0 else None,
                        "plan": {"spend": spend, "years": years, "add": add, "guard": guard, "income": income,
                                 "income_in": income_in}, "managed_value": mv}
        except Exception as e:
            insights = {"error": str(e)}
        out.append({
            "name": name, "mode": prof.get("mode"), "approval": prof.get("approval", False),
            "account_type": prof.get("account_type"), "enabled": prof.get("enabled", True),
            "targets": {c: s["target"] for c, s in prof["classes"].items()},
            "funds": {c: s["funds"] for c, s in prof["classes"].items()},
            "band": prof["rules"].get("band_pct", 5),
            "plan": display_plan(plan), "growth": twr(snaps, bench), "last": snaps[-1] if snaps else None,
            "bench": {"label": (prof.get("benchmark") or {}).get("label"), "symbol": (prof.get("benchmark") or {}).get("symbol"),
                      "value": float(bench[-1]["value"]) if bench else None},
            "fee_finds": fee_finds, "tax": tax, "paycheck": paycheck_info(prof, state),
            "paychecks": read_csv(os.path.join(d, "paychecks.csv"))[-12:][::-1],
            "run_time": prof.get("run_time", "07:00"), "last_run": state.get("last_run"),
            "system": X.system_status(d, ROOT, prof.get("run_time", "07:00"), state.get("last_run")),
            "months": X.statement_months(d),
            "billing": X.billing(d, prof.get("billing")),
            "trades": trades[::-1], "log": log[::-1],
            "start": state.get("start") or ({"date": state.get("started") or snaps[0]["date"], "equity": float(snaps[0]["equity"]),
                                             "cash": float(snaps[0]["cash"]), "positions": None} if snaps else None),
            "deposits": round(float(state.get("deposits") or 0), 2),
            "harvested_total": state.get("harvested_total", 0), "est_tax_total": state.get("est_tax_total", 0),
            "long_term_soon": sorted([l for l in lots if 300 <= (date.today() - date.fromisoformat(l["bought"])).days <= 365],
                                     key=lambda l: l["bought"])[:10],
            "stopped": os.path.exists(os.path.join(HERE, "STOP")),
            "control": control_of(prof), "paused": bool(prof.get("paused")), "pilots": pilots(),
            "rules": prof.get("rules", {}), "limits": prof.get("limits", {}), "tuned": prof.get("_tuned"), "glide": prof.get("_glide_note"),
            "guard_default": bool(prof.get("plan", {}).get("guardrails")),
            "location": location.plan(targets, prof.get("accounts", []), planner.column_for) if prof.get("accounts") else None,
            "withdrawal_order": location.WITHDRAWAL_ORDER,
            "trust": trust(name, prof, snaps, twin_growth(snaps, twin), log_all),
            "insights": insights, "twin": twin_growth(snaps, twin),
        })
    return out


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _local(self):
        raw = self.headers.get("Host") or ""
        host = raw.rsplit(":", 1)[0] if raw.count(":") == 1 or raw.startswith("[") else raw
        host = host.lower()
        if self.headers.get("X-Forwarded-For"):
            return False
        ip = self.client_address[0]
        if ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
            return host in ("localhost", "127.0.0.1")
        return PHONE and from_tailnet(ip) and tailnet_host(host)

    def _send(self, code, body, ctype="application/json"):
        self._code = code
        b = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if not self._local():
            return self._send(403, '{"error":"local only"}')
        u = urlparse(self.path)
        if u.path == "/api/data":
            return self._send(200, json.dumps(data(), default=str))
        if u.path == "/api/plan":
            q = parse_qs(u.query)
            name = requested_profile(q)
            if name is None:
                return self._send(400, '{"error":"unknown profile"}')
            prof = glide.apply(json.load(open(os.path.join(HERE, "profiles", name + ".json"))))
            pp = os.path.join(ROOT, "logs", "portfolio", name, "plan.json")
            plan = json.load(open(pp)) if os.path.exists(pp) else None
            try:
                spend = max(0.0, min(1e6, float(q.get("spend", ["0"])[0])))
                years = max(1.0, min(60.0, float(q.get("years", ["30"])[0])))
                add = max(0.0, min(1e6, float(q.get("add", ["0"])[0])))
                guard = q.get("guard", ["0"])[0] == "1"
                income = max(0.0, min(1e5, float(q.get("income", ["0"])[0])))
                income_in = max(0.0, min(40.0, float(q.get("income_in", ["0"])[0])))
            except ValueError:
                return self._send(400, '{"error":"bad numbers"}')
            targets = {c: s["target"] for c, s in prof["classes"].items()}
            return self._send(200, json.dumps(mc(name, targets, managed_value(plan), spend, years, add, guard, income, income_in)))
        if u.path == "/api/taxreport":
            q = parse_qs(u.query)
            name = requested_profile(q)
            if name is None:
                return self._send(400, '{"error":"unknown profile"}')
            try:
                yr = int((q.get("year") or [str(date.today().year)])[0])
            except ValueError:
                return self._send(400, '{"error":"bad year"}')
            rep_ = X.tax_report(os.path.join(ROOT, "logs", "portfolio", name), yr)
            b = X.tax_report_csv(rep_).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/csv; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="tax_report_{name}_{yr}.csv"')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b)
            return
        if u.path == "/api/statement":
            q = parse_qs(u.query)
            name = requested_profile(q)
            month = (q.get("month") or [""])[0]
            if name is None or not re.fullmatch(r"\d{4}-\d{2}", month):
                return self._send(400, '{"error":"bad profile or month"}')
            title = {"dad": "Live portfolio", "dad_practice": "Practice portfolio"}.get(name, name.replace("_", " ").title())
            html = X.monthly_statement(os.path.join(ROOT, "logs", "portfolio", name), month, title)
            if html is None:
                return self._send(404, '{"error":"no records for that month"}')
            return self._send(200, html, "text/html; charset=utf-8")
        if u.path == "/api/audit":
            rows = read_csv(AUDIT)[-200:][::-1]
            return self._send(200, json.dumps(rows))
        if u.path in ("/admin", "/admin/"):
            return self._send(200, open(os.path.join(HERE, "admin.html"), encoding="utf-8").read(), "text/html; charset=utf-8")
        if u.path == "/admin.webmanifest":
            return self._send(200, json.dumps({"name": "Portfolio Ops", "short_name": "Ops", "start_url": "/admin", "scope": "/",
                                               "display": "standalone", "background_color": "#05090E", "theme_color": "#05090E",
                                               "icons": [{"src": "/icon.png", "sizes": "512x512", "type": "image/png"}]}),
                              "application/manifest+json")
        if u.path == "/api/withdraw":
            q = parse_qs(u.query)
            name = requested_profile(q)
            if name is None:
                return self._send(400, '{"error":"unknown profile"}')
            try:
                amount = max(0.0, min(1e8, float((q.get("amount") or ["0"])[0])))
            except ValueError:
                return self._send(400, '{"error":"bad amount"}')
            return self._send(200, json.dumps(withdraw_plan(name, amount), default=str))
        if u.path == "/api/quotes":
            syms = set()
            for n in profiles():
                pp = os.path.join(ROOT, "logs", "portfolio", n, "plan.json")
                if os.path.exists(pp):
                    syms |= {h["symbol"] for h in json.load(open(pp)).get("holdings", [])}
            return self._send(200, json.dumps(quotes(syms)))
        if u.path in ("/", "/index.html"):
            return self._send(200, open(os.path.join(HERE, "dashboard.html"), encoding="utf-8").read(), "text/html; charset=utf-8")
        if u.path == "/manifest.json":
            return self._send(200, json.dumps({"name": "Ballastline", "short_name": "Ballastline", "start_url": "/",
                                               "display": "standalone", "background_color": "#05090E", "theme_color": "#05090E",
                                               "icons": [{"src": "/icon.png", "sizes": "512x512", "type": "image/png"}]}),
                              "application/manifest+json")
        if u.path in ("/icon.png", "/apple-touch-icon.png"):
            p = os.path.join(HERE, "icon.png")
            if os.path.exists(p):
                return self._send(200, open(p, "rb").read(), "image/png")
        self._send(404, "{}")

    def do_POST(self):
        self._code = None
        try:
            self._post()
        finally:
            u = urlparse(self.path)
            q = parse_qs(u.query)
            audit(self.client_address[0], u.path, (q.get("profile") or [""])[0], (q.get("value") or [""])[0], self._code)

    def _post(self):
        if not self._local() or self.headers.get("X-Requested-With") != "portfolio":
            return self._send(403, '{"error":"local only"}')
        u = urlparse(self.path)
        q = parse_qs(u.query)
        name = requested_profile(q)
        if name is None:
            return self._send(400, '{"error":"unknown profile"}')
        path = os.path.join(ROOT, "logs", "portfolio", name, "plan.json")
        if u.path in ("/api/approve", "/api/reject"):
            if not os.path.exists(path):
                return self._send(400, '{"error":"no plan"}')
            doc = json.load(open(path))
            if doc.get("status") != "pending approval":
                return self._send(400, json.dumps({"error": f"plan is '{doc.get('status')}'"}))
            if doc.get("date") != date.today().isoformat():
                return self._send(400, '{"error":"plan is from an earlier day"}')
            doc["status"] = "approved" if u.path.endswith("approve") else "rejected"
            json.dump(doc, open(path, "w"), indent=1)
            dp = os.path.join(ROOT, "logs", "portfolio", name, "decisions.csv")
            new = not os.path.exists(dp)
            with open(dp, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["date", "choice", "trades", "dollars"])
                w.writerow([doc["date"], doc["status"], len(doc["orders"]), round(sum(o["dollars"] for o in doc["orders"]), 2)])
            return self._send(200, json.dumps({"ok": True, "status": doc["status"]}))
        if u.path == "/api/control":
            prof = json.load(open(os.path.join(HERE, "profiles", name + ".json")))
            v = (q.get("value") or [""])[0]
            if v in ("pause", "resume"):
                prof["paused"] = v == "pause"
            elif v in ("suggest", "approve", "auto"):
                if prof.get("mode") == "shadow" and v != "suggest":
                    return self._send(400, '{"error":"This portfolio is read-only (it reads a holdings file), so it can only suggest. Connect a brokerage account first."}')
                prof["control"] = v
                prof["approval"] = v == "approve"
            else:
                return self._send(400, '{"error":"bad value"}')
            save_profile(name, prof)
            return self._send(200, json.dumps({"ok": True}))
        if u.path == "/api/pilot":
            pick = (q.get("value") or [""])[0]
            choice = next((p for p in PILOTS if p[0] == pick), None)
            if not choice:
                return self._send(400, '{"error":"unknown pilot"}')
            prof = json.load(open(os.path.join(HERE, "profiles", name + ".json")))
            for cls, t in choice[2].items():
                if cls in prof["classes"]:
                    prof["classes"][cls]["target"] = t
            if abs(sum(c["target"] for c in prof["classes"].values()) - 100) > 0.01:
                return self._send(400, '{"error":"this pilot does not fit this portfolio\'s groups"}')
            prof["pilot"] = pick
            if prof.pop("glide", None) is not None:          # a hand-picked mix replaces the age-based one
                prof["glide_off"] = "turned off when a pilot was picked on the dashboard"
            save_profile(name, prof)
            return self._send(200, json.dumps({"ok": True}))
        if u.path == "/api/stop":
            open(os.path.join(HERE, "STOP"), "w").write("stopped from dashboard\n")
            return self._send(200, '{"ok":true}')
        if u.path == "/api/resume":
            if os.path.exists(os.path.join(HERE, "STOP")):
                os.remove(os.path.join(HERE, "STOP"))
            return self._send(200, '{"ok":true}')
        self._send(404, "{}")


def main():
    srv = ThreadingHTTPServer(("0.0.0.0" if PHONE else "127.0.0.1", PORT), H)
    print(f"Portfolio dashboard: http://localhost:{PORT}   (close this window to stop it)")
    if PHONE:
        name = os.environ.get("COMPUTERNAME", "your-pc-name").lower()
        print(f"Phone: open Tailscale on the phone, then in Safari/Chrome go to  http://{name}:{PORT}")
        print("       (or the 100.x.x.x address Tailscale shows for this PC). Share -> Add to Home Screen = app icon.")
        print("       Only devices on YOUR Tailscale account get in. Everyone else is refused.")
    try:
        import webbrowser
        webbrowser.open(f"http://localhost:{PORT}")
    except Exception:
        pass
    srv.serve_forever()


if __name__ == "__main__":
    main()
