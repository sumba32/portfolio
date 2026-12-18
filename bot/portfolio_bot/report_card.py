"""Monthly report card (#232): is the bot any good? Grades every practice test account (robot testers, the 10 test
clients, Strategy Lab) on how it BEHAVED, not on market luck:
  - on plan: days the mix stayed inside its trading band
  - no errors: no ERROR or ORDER FAILED lines in its log
  - ask me first respected: for accounts that ask first, no trade on a day whose plan wasn't approved
  - kept up with the do-nothing twin (same money, same mix, never traded): within 3%
  - compared with a target-date fund (shown, not graded: a different mix, so it's context)
  - trades and estimated tax this month; robots' paydays, money taken out and requests that couldn't be done
Once a month (first run after 9 AM on or after the 1st) for the month that just ended: an Admin alert, a phone ping to
the owners, and the full card added to logs/portfolio/report_cards.md (kept in the cloud). Admin -> Bots -> "Report card
now" makes one for the month so far. Practice money only; nothing here is shown to clients."""
import csv
import os
import re
from datetime import date, datetime

from portfolio_bot import portfolio_dashboard as PD

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
CARDS = os.path.join(ROOT, "logs", "portfolio", "report_cards.md")
TWIN_OK = -0.03          # the bot may trail the never-traded twin by up to 3% (taxes, timing) and still pass
BAND_OK = 0.95           # share of days inside the band
# the line each check writes (run_portfolio.py): "2026-12-17 07:22:01  [name] value $1.00  cash $1.00  drift(pts): US stocks +0.8, ..."
DRIFT_LINE = re.compile(r"^(\d{4}-\d{2}-\d{2}) \d{2}:\d{2}:\d{2}\s+\[[^\]]*\] value .*?drift\(pts\): (.*)$")


def _csv(path):
    try:
        return list(csv.DictReader(open(path, encoding="utf-8")))
    except OSError:
        return []


def _num(x, d=0.0):
    try:
        return float(x)
    except (TypeError, ValueError):
        return d


def grade_account(name, prof, d, month):
    """One account's results for month ("YYYY-MM"). d = its logs folder."""
    snaps = [r for r in _csv(os.path.join(d, "snapshots.csv")) if r.get("date", "")[:7] == month]
    trades = [r for r in _csv(os.path.join(d, "trades.csv")) if r.get("time", "")[:7] == month]
    band = (prof.get("rules") or {}).get("band_pct", 5)
    classes = prof.get("classes") or {}
    inside = total = 0
    worst = 0.0
    for r in snaps:
        eq = _num(r.get("equity")) - _num(r.get("cash"))
        if eq <= 0:
            continue
        total += 1
        offs = [abs(_num(r.get(c)) / eq * 100 - s["target"]) for c, s in classes.items() if c in r]
        worst = max([worst] + offs)
        inside += all(o < band + 0.5 for o in offs)
    try:
        log = open(os.path.join(d, "bot.log"), encoding="utf-8").read().splitlines()
    except OSError:
        log = []
    errs = sum(1 for line in log if line[:7] == month and ("ERROR" in line or "ORDER FAILED" in line))
    rule = bool(prof.get("trend"))
    if rule:
        # A Strategy Lab rule (lab.py: trend or momentum) moves the mix on purpose, so the usual targets above aren't what the
        # bot aimed at. Grade it on the drift the bot logged at each day's first check, which is measured against that day's
        # targets (#304). A later check the same day (an approval, a retry) doesn't count again.
        inside = total = 0
        worst, seen = 0.0, set()
        for line in log:
            m = DRIFT_LINE.match(line)
            if not m or m.group(1)[:7] != month or m.group(1) in seen:
                continue
            seen.add(m.group(1))
            offs = [abs(_num(x.rsplit(" ", 1)[-1])) for x in m.group(2).split(", ") if " " in x.strip()]
            if offs:
                total += 1
                worst = max([worst] + offs)
                inside += all(o < band + 0.5 for o in offs)
    asks = (prof.get("control") or ("approve" if prof.get("approval") else "auto")) == "approve"
    approved = {r["date"] for r in _csv(os.path.join(d, "decisions.csv")) if r.get("choice") == "approved"}
    trade_days = {r["time"][:10] for r in trades}
    unapproved = sorted(trade_days - approved) if asks else []
    twin = {r["date"]: _num(r.get("twin")) for r in _csv(os.path.join(d, "twin.csv"))}
    both = [r for r in snaps if r.get("date") in twin and twin[r["date"]] > 0]
    gap = (_num(both[-1]["equity"]) / twin[both[-1]["date"]] - 1) if both else None
    bench = _csv(os.path.join(d, "bench.csv"))
    vs_fund = (_num(snaps[-1]["equity"]) - _num(bench[-1].get("value"))) if snaps and bench and bench[-1].get("value") else None
    life = [r for r in _csv(os.path.join(d, "robot.csv")) if r.get("date", "")[:7] == month]
    return {
        "name": name, "label": prof.get("client_label") or name, "days": total,
        "on_plan": (inside / total) if total else None, "worst_drift": round(worst, 1), "rule": rule,
        "errors": errs, "asks": asks, "unapproved_trade_days": unapproved,
        "twin_gap": gap, "vs_fund": vs_fund,
        "trades": len(trades), "traded": round(sum(_num(r.get("dollars")) for r in trades), 2),
        "est_tax": round(sum(_num(r.get("est_tax")) for r in trades), 2),
        "paydays": sum(1 for r in life if r.get("action") == "add_cash" and _num(r.get("amount")) > 0),
        "took_out": sum(1 for r in life if r.get("action") == "add_cash" and _num(r.get("amount")) < 0 and r.get("ok") == "yes"),
        "couldnt": [f"{r['date']} {r.get('why')}: {r.get('result')}" for r in life if r.get("ok") == "no"],
        "end_value": _num(snaps[-1]["equity"]) if snaps else None,
    }


def checks(a):
    """(label, passed or None if not enough data yet, detail) for one account."""
    out = [
        ("On plan", None if a["on_plan"] is None or a["days"] < 5 else a["on_plan"] >= BAND_OK,
         f"{a['on_plan']:.0%} of {a['days']} days, worst drift {a['worst_drift']} pts"
         + (" (against each day's targets: its Strategy Lab rule moves the mix on purpose)" if a.get("rule") else "")
         if a["on_plan"] is not None else "no days yet"),
        ("No errors", a["errors"] == 0, f"{a['errors']} error line(s)"),
        ("Kept up with the do-nothing twin", None if a["twin_gap"] is None else a["twin_gap"] >= TWIN_OK,
         f"{a['twin_gap']:+.1%}" if a["twin_gap"] is not None else "not enough history"),
    ]
    if a["asks"]:
        out.append(("Ask me first respected", not a["unapproved_trade_days"],
                    "every trade day was approved" if not a["unapproved_trade_days"]
                    else "traded without an OK on " + ", ".join(a["unapproved_trade_days"][:5])))
    return out


def build(now=None, month=None, profiles_dir=None, logs_dir=None):
    """The card for month ("YYYY-MM"; default: this month so far). Returns {"title", "text", "accounts", "pass", "fail"}."""
    now = now or datetime.now()
    month = month or now.strftime("%Y-%m")
    profiles_dir = profiles_dir or os.path.join(HERE, "profiles")
    logs_dir = logs_dir or os.path.join(ROOT, "logs", "portfolio")
    import json
    names = sorted(f[:-5] for f in os.listdir(profiles_dir) if f.startswith("test_") and f.endswith(".json")) \
        if os.path.isdir(profiles_dir) else []
    rows, passed, failed, lines = [], 0, 0, []
    for n in names:
        try:
            prof = json.load(open(os.path.join(profiles_dir, n + ".json")))
        except (OSError, ValueError):
            continue
        a = grade_account(n, prof, os.path.join(logs_dir, n), month)
        rows.append(a)
        cs = checks(a)
        p = sum(1 for _, ok, _ in cs if ok is True)
        f = sum(1 for _, ok, _ in cs if ok is False)
        passed += p
        failed += f
        mark = "PASS" if not f else "LOOK"
        lines.append(f"### {a['label']} ({n}): {mark}")
        for label, ok, detail in cs:
            lines.append(f"- {'✓' if ok else '✗' if ok is False else '·'} {label}: {detail}")
        extra = f"- Trades: {a['trades']} (${a['traded']:,.0f}, est. tax ${a['est_tax']:,.0f})"
        if a["vs_fund"] is not None:
            extra += f"; vs target-date fund {'+' if a['vs_fund'] >= 0 else '-'}${abs(a['vs_fund']):,.0f} (context, not graded)"
        lines.append(extra)
        if n.startswith("test_robot_"):
            lines.append(f"- Life: {a['paydays']} payday(s) invested, {a['took_out']} withdrawal(s)"
                         + (f"; couldn't do: {'; '.join(a['couldnt'][:3])}" if a["couldnt"] else ""))
        lines.append("")
    look = [r for r in rows if any(ok is False for _, ok, _ in checks(r))]
    if not rows:
        title = f"Bot report card {month}: no test accounts yet"
    elif look:
        title = f"Bot report card {month}: {len(look)} of {len(rows)} account(s) to look at"
    elif passed == 0:
        title = f"Bot report card {month}: too early to grade ({len(rows)} account(s), not enough days yet)"
    else:
        title = f"Bot report card {month}: all {len(rows)} test account(s) passed"
    head = [f"## {title}", f"Made {now.strftime('%Y-%m-%d %H:%M')}. Practice money. Graded on behavior, not market luck: "
            f"{passed} checks passed, {failed} failed, the rest need more days.", ""]
    if look:
        head.append("To look at: " + ", ".join(r["label"] for r in look[:10]))
        head.append("")
    return {"title": title, "text": "\n".join(head + lines), "accounts": rows, "pass": passed, "fail": failed, "month": month}


def save(card, path=CARDS, keep=24):
    """Add the card to the top of report_cards.md, keeping the newest `keep` cards."""
    old = ""
    try:
        old = open(path, encoding="utf-8").read()
    except OSError:
        pass
    parts = [p for p in old.split("\n<!-- card -->\n") if p.strip()]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n<!-- card -->\n".join([card["text"]] + parts[:keep - 1]) + "\n")


def monthly(cloud, meta, now, ping):
    """First run after 9 AM on or after the 1st: the card for the month that just ended. Returns the title or None."""
    if now.hour < 9:
        return None
    last = date(now.year - (now.month == 1), 12 if now.month == 1 else now.month - 1, 1).strftime("%Y-%m")
    if meta.get("report_month") == last:
        return None
    card = build(now=now, month=last)
    meta["report_month"] = last
    if not card["accounts"]:
        return None
    save(card)
    try:
        cloud.add_alert("report_card", "warn" if card["fail"] else "info", card["title"], card["text"], None)
    except Exception:
        pass
    short = card["text"].split("\n")
    ping(card["title"], "\n".join(short[1:4]) + "\nFull card: Admin, alerts.")
    return card["title"]
