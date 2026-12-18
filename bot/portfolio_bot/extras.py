"""Extra features around the core engine: run safety, missed-check alarms, weekly phone summary, a yearly tax
report for the CPA, a target-date-fund comparison, a fee finder, and retirement paychecks (+ RMD estimate).
Everything here is plain bookkeeping -- the trading decisions stay in engine.py."""
import csv
import json
import os
from datetime import date, datetime, timedelta

from portfolio_bot import brokers as B

# ---------------------------------------------------------------- one copy only
_LOCK_HANDLES = []


def instance_lock(path):
    """True if this is the only running copy for this profile. Held until the process exits (Windows + Linux)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fh = open(path, "a+")
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return False
    _LOCK_HANDLES.append(fh)
    return True


# ---------------------------------------------------------------- market days / missed checks
def is_market_day(d):
    return d.weekday() < 5 and d.isoformat() not in B.NYSE_HOLIDAYS


def missed_market_days(last_run, today):
    """Market days strictly between the last check and today (the bot should have checked on those)."""
    if not last_run:
        return []
    d = date.fromisoformat(last_run) + timedelta(days=1)
    out = []
    while d < today:
        if is_market_day(d):
            out.append(d)
        d += timedelta(days=1)
    return out


def ping_healthcheck(root):
    """Optional outside watchdog: put a free healthchecks.io ping URL in logs/portfolio/healthcheck_url.txt.
    The bot pings it after every check; if the PC is off and no ping arrives, healthchecks.io alerts you."""
    p = os.path.join(root, "logs", "portfolio", "healthcheck_url.txt")
    if not os.path.exists(p):
        return False
    try:
        import requests
        url = open(p).read().strip()
        if url.startswith("https://"):
            requests.get(url, timeout=10)
            return True
    except Exception:
        pass
    return False


# ---------------------------------------------------------------- realized gains (for taxes)
LONG_TERM_DAYS = 365


def realized_rows(lots, symbol, qty, price, today):
    """Split a sale across the lots it uses (FIFO) -> one row per lot piece, like a broker's 1099-B."""
    rows, left = [], qty
    for lot in sorted([l for l in lots if l.symbol == symbol], key=lambda l: l.bought):
        if left <= 1e-12:
            break
        take = min(left, lot.qty)
        proceeds, cost = take * price, take * lot.cost
        rows.append({"sold": today.isoformat(), "symbol": symbol, "shares": round(take, 6),
                     "bought": lot.bought.isoformat(), "proceeds": round(proceeds, 2), "cost": round(cost, 2),
                     "gain": round(proceeds - cost, 2),
                     "term": "long" if (today - lot.bought).days > LONG_TERM_DAYS else "short"})
        left -= take
    return rows


REALIZED_COLS = ["sold", "symbol", "shares", "bought", "proceeds", "cost", "gain", "term"]


def read_csv(path):
    if not os.path.exists(path):
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def tax_report(folder, year, twins=None):
    """Totals + rows for one tax year from realized.csv, dividends.csv and trades.csv.
    Wash-sale check: a sale at a loss with a buy of the same fund 30 days before or after."""
    realized = [r for r in read_csv(os.path.join(folder, "realized.csv")) if r["sold"].startswith(str(year))]
    divs = [r for r in read_csv(os.path.join(folder, "dividends.csv")) if r["date"].startswith(str(year))]
    buys = [r for r in read_csv(os.path.join(folder, "trades.csv")) if r["side"] == "buy"]
    twins = twins or {}
    flagged = []
    for r in realized:
        g = float(r["gain"])
        if g >= 0:
            continue
        sold = date.fromisoformat(r["sold"])
        for b in buys:
            bd = date.fromisoformat(b["time"][:10])
            if abs((bd - sold).days) <= 30 and (b["symbol"] == r["symbol"] or twins.get(b["symbol"]) == r["symbol"]):
                flagged.append({"sold": r["sold"], "symbol": r["symbol"], "loss": g, "buy": b["time"][:10],
                                "bought_symbol": b["symbol"]})
                break
    tot = lambda term, sign: round(sum(float(r["gain"]) for r in realized
                                       if r["term"] == term and (float(r["gain"]) > 0) == (sign > 0)), 2)
    out = {"year": year, "sales": len(realized),
           "short_gains": tot("short", 1), "short_losses": tot("short", -1),
           "long_gains": tot("long", 1), "long_losses": tot("long", -1),
           "dividends": round(sum(float(d["amount"]) for d in divs), 2),
           "possible_wash_sales": flagged, "rows": realized, "dividend_rows": divs}
    out["net_short"] = round(out["short_gains"] + out["short_losses"], 2)
    out["net_long"] = round(out["long_gains"] + out["long_losses"], 2)
    out["net"] = round(out["net_short"] + out["net_long"], 2)
    return out


def tax_report_csv(rep):
    """One CSV a CPA can read: a line per sale piece, then dividends, then the totals."""
    lines = ["Date sold,Symbol,Shares,Date acquired,Proceeds,Cost basis,Gain or loss,Term"]
    for r in rep["rows"]:
        lines.append(",".join(str(r[k]) for k in REALIZED_COLS))
    lines += ["", "Dividend date,Symbol,Amount"]
    for d in rep["dividend_rows"]:
        lines.append(f"{d['date']},{d['symbol']},{d['amount']}")
    lines += ["", "Totals", f"Short-term net,{rep['net_short']}", f"Long-term net,{rep['net_long']}",
              f"Net realized,{rep['net']}", f"Dividends,{rep['dividends']}",
              f"Possible wash sales (loss + buy of same fund within 30 days),{len(rep['possible_wash_sales'])}",
              "", "Estimates from the bot's own records. The broker's 1099 is the official copy -- give both to the CPA."]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- weekly summary
def weekly_summary(folder, profile, state):
    snaps = read_csv(os.path.join(folder, "snapshots.csv"))
    if not snaps:
        return None
    last = snaps[-1]
    eq = float(last["equity"])
    d_last = date.fromisoformat(last["date"])
    week_ago = [s for s in snaps if date.fromisoformat(s["date"]) <= d_last - timedelta(days=7)]
    base = week_ago[-1] if week_ago else snaps[0]
    first = snaps[0]
    flows = lambda a, b: float(b["deposits"]) - float(a["deposits"])
    wk = eq - float(base["equity"]) - flows(base, last)
    wk_pct = wk / float(base["equity"]) * 100 if float(base["equity"]) else 0
    spy_wk = (float(last["spy"]) / float(base["spy"]) - 1) * 100 if float(base.get("spy") or 0) else 0
    total = eq - float(state.get("deposits") or first["deposits"])
    trades = [t for t in read_csv(os.path.join(folder, "trades.csv")) if t["time"][:10] > base["date"]]
    plan = {}
    pp = os.path.join(folder, "plan.json")
    if os.path.exists(pp):
        plan = json.load(open(pp))
    lines = [f"Value ${eq:,.0f} ({'+' if wk >= 0 else '-'}${abs(wk):,.0f}, {wk_pct:+.1f}% this week; S&P 500 {spy_wk:+.1f}%)",
             f"Since start: {'+' if total >= 0 else '-'}${abs(total):,.0f}"]
    bench = read_csv(os.path.join(folder, "bench.csv"))
    if bench:
        bv = float(bench[-1]["value"])
        lines.append(f"Target-date fund from the same start: ${bv:,.0f} ({'ahead' if eq >= bv else 'behind'} by ${abs(eq - bv):,.0f})")
    lines.append(f"Trades this week: {len(trades)}" + (" -- " + ", ".join(f"{t['side']} {t['symbol']} ${float(t['dollars']):,.0f}" for t in trades[:5]) if trades else ""))
    # the plan's own status words (run_portfolio.py): it used to look for "waiting for approval" and "suggested", which
    # never happen, so it said "Nothing needs you this week" while trades were waiting for the client's OK
    need = {"pending approval": "Trades are waiting for your OK. Open the app to approve or decline them.",
            "blocked": "The bot held off on trades for safety. It tries again at the next check.",
            "suggestion (you make the trades)": "Suggested trades are ready for you to place yourself."}.get(plan.get("status"))
    lines.append(need or "Nothing needs you this week.")
    return f"Portfolio weekly: {profile['name']}", "\n".join(lines)


# ---------------------------------------------------------------- target-date fund comparison
def update_benchmark(state, profile, prices, equity, deposits):
    """'What if all of it had simply gone into the target-date fund for the same retirement year?'
    Same start money, same later deposits/withdrawals, never touched. Returns its value (or None)."""
    b = profile.get("benchmark") or {}
    sym = b.get("symbol")
    if not sym or not prices.get(sym):
        return None
    st = state.setdefault("bench", {})
    if st.get("symbol") != sym:
        st.clear()
        st.update({"symbol": sym, "units": equity / prices[sym], "deposits": deposits})
    flow = deposits - st["deposits"]
    if abs(flow) > 0.005:
        st["units"] = max(0.0, st["units"] + flow / prices[sym])
        st["deposits"] = deposits
    return st["units"] * prices[sym]


# ---------------------------------------------------------------- fee finder
FEE_CACHE = {}


def expense_ratio(sym, known, cache_path=None):
    """Yearly fund fee in % -- from the built-in table, else Yahoo's fund data (cached for 30 days)."""
    if sym in known:
        return known[sym]
    cache = FEE_CACHE
    if cache_path and not cache and os.path.exists(cache_path):
        try:
            cache.update(json.load(open(cache_path)))
        except Exception:
            pass
    hit = cache.get(sym)
    if hit and (date.today() - date.fromisoformat(hit["day"])).days < 30:
        return hit["er"]
    er = None
    try:
        import yfinance as yf
        info = yf.Ticker(sym).info or {}
        v = info.get("netExpenseRatio") or info.get("annualReportExpenseRatio")
        if v is not None:
            er = float(v) if float(v) > 0.05 else float(v) * 100      # Yahoo mixes 0.0003 and 0.03 styles
        elif info.get("quoteType") == "EQUITY":
            er = 0.0                                                    # a single stock has no fund fee
    except Exception:
        pass
    cache[sym] = {"er": er, "day": date.today().isoformat()}
    if cache_path:
        try:
            json.dump(cache, open(cache_path, "w"))
        except Exception:
            pass
    return er


def fee_findings(holdings, known, lots_by_sym, taxable, cheap=0.05, flag_over=0.20, cache_path=None):
    """Funds costing more than `flag_over`% a year: yearly cost, 20-year cost vs a ~0.05% index fund,
    and the tax to switch (taxable accounts). holdings = [{"symbol","value"}]."""
    out = []
    for h in holdings:
        er = expense_ratio(h["symbol"], known, cache_path)
        if er is None or er <= flag_over:
            continue
        v = h["value"]
        yearly = v * er / 100
        drag20 = v * ((1.06 - cheap / 100) ** 20 - (1.06 - er / 100) ** 20)
        gain = v - lots_by_sym.get(h["symbol"], v)
        out.append({"symbol": h["symbol"], "fee_pct": round(er, 3), "value": round(v, 2),
                    "yearly_cost": round(yearly, 2), "cost_20y": round(drag20, 0),
                    "tax_to_switch": round(max(gain, 0) * 0.15, 0) if taxable else 0.0})
    return sorted(out, key=lambda x: -x["cost_20y"])


# ---------------------------------------------------------------- retirement paychecks + RMD
# IRS Uniform Lifetime Table (used since 2022) -- distribution period by age.
ULT = {72: 27.4, 73: 26.5, 74: 25.5, 75: 24.6, 76: 23.7, 77: 22.9, 78: 22.0, 79: 21.1, 80: 20.2, 81: 19.4,
       82: 18.5, 83: 17.7, 84: 16.8, 85: 16.0, 86: 15.2, 87: 14.4, 88: 13.7, 89: 12.9, 90: 12.2, 91: 11.5,
       92: 10.8, 93: 10.1, 94: 9.5, 95: 8.9}


def rmd_age(born):
    return 75 if born >= 1960 else 73 if born >= 1951 else 72


def rmd_estimate(born, traditional_value, year):
    """Required minimum distribution for `year`, from last Dec 31's traditional-account value (estimate)."""
    age = year - born
    if age < rmd_age(born) or traditional_value <= 0:
        return 0.0, age
    return round(traditional_value / ULT.get(age, 8.9), 2), age


# Flexible paycheck ("guardrails", Guyton-Klinger style; Morningstar's retirement research finds it supports more
# spending than a fixed amount). Tested on every 30-year US retirement 1871-2026 (bot/research/paycheck_test.py):
# start near 4.5% a year, cut 10% when the withdrawal rate drifts 20% above where it started, raise 10% when it's 20%
# below and the last year didn't lose money, never below 80% of the starting amount. Reviewed once a year.
FLEX_CUT, FLEX_RAISE, FLEX_BAND, FLEX_FLOOR, FLEX_CAP = 0.10, 0.10, 0.20, 0.80, 2.0


def paycheck_review(profile, state, value, today):
    """Once a year, adjust a flexible paycheck. Returns (amount to use now, note or None). Keeps its memory in state."""
    pc = profile.get("paycheck") or {}
    amount = float(pc.get("amount") or 0)
    if not pc.get("enabled") or amount <= 0 or not pc.get("flexible") or value <= 0:
        state.pop("flex", None)
        return amount, None
    f = state.get("flex") or {}
    if not f or abs(float(f.get("base", 0)) - amount) > 0.005:    # first time, or the client changed the amount: start over
        state["flex"] = {"base": amount, "rate": amount * 12 / value, "now": amount, "year": today.year, "value": value, "paid": 0.0}
        return amount, None
    if today.year <= int(f.get("year", today.year)):
        return float(f["now"]), None
    now, base = float(f["now"]), float(f["base"])
    grew = (value + float(f.get("paid", 0))) / max(float(f.get("value", value)), 1) - 1    # last year's return, paychecks added back
    rate = now * 12 / value
    new, why = now, None
    if rate > f["rate"] * (1 + FLEX_BAND):
        new = max(now * (1 - FLEX_CUT), base * FLEX_FLOOR)
        why = "the account fell, so this year's paycheck is a little smaller to protect the years ahead"
    elif rate < f["rate"] * (1 - FLEX_BAND) and grew >= 0:
        new = min(now * (1 + FLEX_RAISE), base * FLEX_CAP)
        why = "the account grew, so this year's paycheck is bigger"
    f.update(now=round(new, 2), year=today.year, value=value, paid=0.0)
    state["flex"] = f
    if why and abs(new - now) >= 0.01:
        return new, f"Flexible paycheck: ${now:,.0f} -> ${new:,.0f} a month ({why}). It never goes below ${base * FLEX_FLOOR:,.0f}."
    return new, None


def paycheck_due(profile, state, today):
    """Dollar amount to raise today for the monthly retirement paycheck (0 if not due)."""
    pc = profile.get("paycheck") or {}
    if not pc.get("enabled") or not pc.get("amount"):
        return 0.0
    try:
        start = date.fromisoformat(pc.get("start", "2100-01-01"))
    except ValueError:
        return 0.0
    if today < start or today.day < int(pc.get("day", 1)):
        return 0.0
    if state.get("paycheck_month") == today.strftime("%Y-%m"):
        return 0.0
    return float(pc["amount"])


# ---------------------------------------------------------------- system status (is it alive? when is the next check?)
def write_heartbeat(path, now=None):
    """The running bot touches this every loop (every 5 min) so the dashboard can tell it's alive."""
    try:
        with open(path, "w") as f:
            f.write((now or datetime.now()).isoformat(timespec="seconds"))
    except OSError:
        pass


def next_check(run_time, last_run, now):
    """When the next check happens: the next market day at run_time not yet checked (now, if one is overdue)."""
    hh, mm = (int(x) for x in run_time.split(":"))
    d = now.date()
    for _ in range(15):
        if is_market_day(d) and d.isoformat() != last_run:
            at = datetime.combine(d, datetime.min.time()).replace(hour=hh, minute=mm)
            return max(at, now) if d == now.date() else at
        d += timedelta(days=1)
    return None


def system_status(folder, root, run_time, last_run, now=None):
    now = now or datetime.now()
    hb = os.path.join(folder, "heartbeat.txt")
    age = None
    if os.path.exists(hb):
        try:
            age = (now - datetime.fromisoformat(open(hb).read().strip())).total_seconds() / 60
        except ValueError:
            age = None
    alive = age is not None and age <= 12
    lr = date.fromisoformat(last_run) if last_run else None
    missed = missed_market_days(last_run, now.date()) if lr else []
    nc = next_check(run_time, last_run, now)
    errors = 0
    lp = os.path.join(folder, "bot.log")
    if os.path.exists(lp):
        cut = (now - timedelta(days=7)).strftime("%Y-%m-%d")
        for line in open(lp, encoding="utf-8", errors="replace").read().splitlines()[-2000:]:
            if line[:10] >= cut and ("ERROR" in line or "FAILED" in line):
                errors += 1
    mh = os.path.join(root, "logs", "portfolio", "market_history.csv")
    data_age = (now - datetime.fromtimestamp(os.path.getmtime(mh))).days if os.path.exists(mh) else None
    return {
        "alive": alive, "heartbeat_min": None if age is None else round(age, 1),
        "last_run": last_run, "next_check": nc.isoformat(timespec="minutes") if nc else None,
        "missed": [d.isoformat() for d in missed], "errors_7d": errors,
        "watchdog": os.path.exists(os.path.join(root, "logs", "portfolio", "healthcheck_url.txt")),
        "history_days_old": data_age,
    }


# ---------------------------------------------------------------- monthly statement (printable)
def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def monthly_statement(folder, month, title):
    """A one-page printable statement for one calendar month (YYYY-MM), built from the bot's own records."""
    snaps = read_csv(os.path.join(folder, "snapshots.csv"))
    before = [s for s in snaps if s["date"] < month + "-01"]
    inside = [s for s in snaps if s["date"].startswith(month)]
    if not inside:
        return None
    start = before[-1] if before else inside[0]
    end = inside[-1]
    v0, v1 = _f(start["equity"]), _f(end["equity"])
    dep = _f(end["deposits"]) - _f(start["deposits"])     # since the starting check, also in the first month (#306)
    change = v1 - v0 - dep
    trades = [t for t in read_csv(os.path.join(folder, "trades.csv")) if t["time"].startswith(month)]
    divs = [r for r in read_csv(os.path.join(folder, "dividends.csv")) if r["date"].startswith(month)]
    pays = [r for r in read_csv(os.path.join(folder, "paychecks.csv")) if r["date"].startswith(month)]
    real = [r for r in read_csv(os.path.join(folder, "realized.csv")) if r["sold"].startswith(month)]
    skip = {"date", "equity", "cash", "deposits", "spy"}
    groups = [(k, _f(v)) for k, v in end.items() if k not in skip]
    esc = lambda s: str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    money = lambda x: ("−$" if x < 0 else "$") + f"{abs(x):,.2f}"
    rows = lambda items: "".join(items) or '<tr><td colspan="9" class="none">None this month.</td></tr>'
    try:
        mname = datetime.strptime(month, "%Y-%m").strftime("%B %Y")
    except ValueError:
        mname = month
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>{esc(title)} statement {esc(month)}</title>
<style>
body{{font:14px/1.5 "Segoe UI",system-ui,sans-serif;color:#0B1620;max-width:820px;margin:32px auto;padding:0 20px}}
h1{{font:600 22px "Bahnschrift","Segoe UI",sans-serif;margin:0}} .sub{{color:#4A5E66;margin:2px 0 22px}}
h2{{font:600 15px "Bahnschrift","Segoe UI",sans-serif;margin:26px 0 8px;padding-bottom:4px;border-bottom:2px solid #0E8F86}}
table{{width:100%;border-collapse:collapse}} td,th{{padding:6px 8px;border-bottom:1px solid #DCE4E6;text-align:left}}
th{{font:600 11px Consolas,monospace;color:#4A5E66}} .r{{text-align:right;font-family:Consolas,monospace}}
.box{{display:grid;grid-template-columns:repeat(4,1fr);gap:10px}} .box div{{border:1px solid #DCE4E6;border-radius:8px;padding:10px 12px}}
.box b{{display:block;font:600 18px Consolas,monospace}} .box span{{font-size:12px;color:#4A5E66}}
.none{{color:#4A5E66}} .fine{{font-size:12px;color:#4A5E66;margin-top:26px}}
@media print{{body{{margin:0}} button{{display:none}}}}
</style></head><body>
<button onclick="print()" style="float:right;padding:8px 14px;border:1px solid #0E8F86;background:#fff;border-radius:6px;cursor:pointer">Print / save as PDF</button>
<h1>{esc(title)}</h1><p class="sub">Monthly statement, {esc(mname)} &nbsp;|&nbsp; {esc(start["date"])} to {esc(end["date"])}</p>
<div class="box"><div><b>{money(v0)}</b><span>starting value</span></div><div><b>{money(dep)}</b><span>added (or taken out)</span></div>
<div><b>{money(change)}</b><span>market gain or loss</span></div><div><b>{money(v1)}</b><span>ending value</span></div></div>
<h2>Mix at the month's last check <span style="font:400 12px Segoe UI,sans-serif;color:#4A5E66">(taken just before that day's trades)</span></h2><table><tbody>{rows(f'<tr><td>{esc(k)}</td><td class="r">{money(v)}</td><td class="r">{(v / v1 * 100 if v1 else 0):.1f}%</td></tr>' for k, v in groups)}
<tr><td>Cash</td><td class="r">{money(_f(end["cash"]))}</td><td class="r">{(_f(end["cash"]) / v1 * 100 if v1 else 0):.1f}%</td></tr></tbody></table>
<h2>Trades</h2><table><thead><tr><th>Date</th><th>Side</th><th>Fund</th><th class="r">Shares</th><th class="r">Price</th><th class="r">Amount</th><th>Why</th></tr></thead><tbody>
{rows(f'<tr><td>{esc(t["time"][:10])}</td><td>{esc(t["side"])}</td><td>{esc(t["symbol"])}</td><td class="r">{_f(t["shares"]):.4f}</td><td class="r">{money(_f(t["price"]))}</td><td class="r">{money(_f(t["dollars"]))}</td><td>{esc(t.get("reason", ""))}</td></tr>' for t in trades)}</tbody></table>
<h2>Gains and losses from sales</h2><table><thead><tr><th>Sold</th><th>Fund</th><th class="r">Proceeds</th><th class="r">Cost</th><th class="r">Gain</th><th>Term</th></tr></thead><tbody>
{rows(f'<tr><td>{esc(r["sold"])}</td><td>{esc(r["symbol"])}</td><td class="r">{money(_f(r["proceeds"]))}</td><td class="r">{money(_f(r["cost"]))}</td><td class="r">{money(_f(r["gain"]))}</td><td>{esc(r["term"])}</td></tr>' for r in real)}</tbody></table>
<h2>Dividends</h2><table><tbody>{rows(f'<tr><td>{esc(r["date"])}</td><td>{esc(r["symbol"])}</td><td class="r">{money(_f(r["amount"]))}</td></tr>' for r in divs)}</tbody></table>
<h2>Retirement paychecks</h2><table><tbody>{rows(f'<tr><td>{esc(r["date"])}</td><td class="r">{money(_f(r["amount"]))}</td><td>{esc(r["how"])}</td></tr>' for r in pays)}</tbody></table>
<p class="fine">Made from the portfolio bot's own records. The brokerage's statements and 1099 are the official copies.</p>
</body></html>"""


def statement_months(folder):
    return sorted({s["date"][:7] for s in read_csv(os.path.join(folder, "snapshots.csv"))}, reverse=True)


# ---------------------------------------------------------------- client billing (advisory fee invoices)
DEFAULT_BILLING = {"model": "aum", "annual_pct": 0.25, "cap_annual": 1400, "min_annual": 0, "flat_monthly": 10,
                   "schedule": "quarterly", "timing": "arrears", "method": "deduct"}


def _quarter(d):
    q = (d.month - 1) // 3
    start = date(d.year, 3 * q + 1, 1)
    end = date(d.year + (q == 3), (3 * q + 3) % 12 + 1, 1) - timedelta(days=1)
    return start, end


def fee_for_period(avg_value, start, end, cfg):
    """One period's fee. AUM model: average value x yearly % x days/365, kept within the yearly min/cap (pro-rated).
    Flat model: the monthly price x months. Returns the itemized pieces an invoice must show."""
    days = (end - start).days + 1
    share = days / 365
    if cfg.get("model") == "flat":
        months = round(days / 30.4)
        fee = round(cfg.get("flat_monthly", 0) * months, 2)
        formula = f"${cfg.get('flat_monthly', 0):,.2f} a month x {months} month(s)"
    else:
        pct = cfg.get("annual_pct", 0)
        raw = avg_value * pct / 100 * share
        cap = cfg.get("cap_annual")
        low = (cfg.get("min_annual") or 0) * share
        fee = round(max(low, min(raw, cap * share) if cap else raw), 2)
        formula = f"${avg_value:,.2f} average value x {pct}% a year x {days}/365 days"
        if cap and raw > cap * share:
            formula += f", capped at ${cap:,.0f} a year"
    return {"start": start.isoformat(), "end": end.isoformat(), "days": days, "avg_value": round(avg_value, 2),
            "fee": fee, "formula": formula}


def billing(folder, cfg=None, today=None):
    """Invoices for each finished quarter (plus an estimate for the current one) from the daily snapshots."""
    cfg = {**DEFAULT_BILLING, **(cfg or {})}
    today = today or date.today()
    snaps = [(date.fromisoformat(s["date"]), float(s["equity"])) for s in read_csv(os.path.join(folder, "snapshots.csv"))]
    out = {"config": cfg, "invoices": [], "estimate": None}
    if not snaps:
        return out
    d = snaps[0][0]
    while True:
        qs, qe = _quarter(d)
        start = max(qs, snaps[0][0])
        vals = [v for (t, v) in snaps if start <= t <= qe]
        if vals:
            inv = fee_for_period(sum(vals) / len(vals), start, min(qe, today) if qe >= today else qe, cfg)
            if qe < today:
                inv["status"] = "due" if cfg["method"] == "deduct" else "invoiced"
                inv["number"] = f"{qs.year}-Q{(qs.month - 1) // 3 + 1}"
                out["invoices"].append(inv)
            else:
                inv["status"] = "estimate so far"
                inv["number"] = f"{qs.year}-Q{(qs.month - 1) // 3 + 1}"
                full = fee_for_period(sum(vals) / len(vals), start, qe, cfg)
                inv["full_quarter_estimate"] = full["fee"]
                out["estimate"] = inv
        if qe >= today:
            break
        d = qe + timedelta(days=1)
    return out
