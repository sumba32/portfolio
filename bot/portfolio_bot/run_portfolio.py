"""Long-term portfolio manager -- runs one profile (e.g. Sam, Dad).

  py -m portfolio_bot.run_portfolio --profile sam             keep running, check once a day
  py -m portfolio_bot.run_portfolio --profile sam --once      run one check now
  py -m portfolio_bot.run_portfolio --profile sam --dry-run   show what it WOULD do, change nothing
  py -m portfolio_bot.run_portfolio --profile sam --add-cash 1000   (sim mode) deposit money
  py -m portfolio_bot.run_portfolio --profile dad --approve   approve today's pending plan

Profiles live in portfolio_bot/profiles/<name>.json. Files go to logs/portfolio/<name>/.
Emergency stop: create a file named STOP in the portfolio_bot folder (or set "enabled": false).
"""
import argparse
import csv
import json
import os
import sys
import time
import traceback
from dataclasses import asdict
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from portfolio_bot import engine as E
from portfolio_bot import extras as X
from portfolio_bot import brokers as B

NTFY_FILE = os.path.join(ROOT, "kalshi", "logs", "ntfy_topic.txt")
BENCH = "SPY"


# ---------------------------------------------------------------- files
class Store:
    def __init__(self, name):
        self.dir = os.path.join(ROOT, "logs", "portfolio", name)
        os.makedirs(self.dir, exist_ok=True)
        self.state_path = os.path.join(self.dir, "state.json")
        self.plan_path = os.path.join(self.dir, "plan.json")

    def p(self, f):
        return os.path.join(self.dir, f)

    def load_state(self):
        if not os.path.exists(self.state_path):
            return {"lots": [], "history": [], "prev_prices": {}, "deposits": 0.0, "last_run": None,
                    "started": None, "harvested_total": 0.0, "est_tax_total": 0.0}
        s = json.load(open(self.state_path))
        return s

    def save_state(self, s):
        tmp = self.state_path + ".tmp"
        json.dump(s, open(tmp, "w"), indent=1, default=str)
        os.replace(tmp, self.state_path)

    def log(self, msg):
        line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
        print(line)
        with open(self.p("bot.log"), "a", encoding="utf-8") as f:
            f.write(line + "\n")

    def append_csv(self, fname, row, header):
        path = self.p(fname)
        new = not os.path.exists(path)
        with open(path, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(header)
            w.writerow(row)


def lots_from(state):
    return [E.Lot(l["symbol"], l["qty"], l["cost"], date.fromisoformat(l["bought"])) for l in state["lots"]]


def lots_to(lots):
    return [{"symbol": l.symbol, "qty": l.qty, "cost": l.cost, "bought": l.bought.isoformat()} for l in lots]


def hist_from(state):
    return [dict(h, date=date.fromisoformat(h["date"])) for h in state["history"]]


def alert(title, msg):
    try:
        topic = open(NTFY_FILE).read().strip()
        import requests
        requests.post(f"https://ntfy.sh/{topic}", data=msg.encode("utf-8"),
                      headers={"Title": title}, timeout=10)
    except Exception:
        pass


def load_profile(name):
    path = os.path.join(HERE, "profiles", f"{name}.json")
    if not os.path.exists(path):
        sys.exit(f"No profile named '{name}' (looked for {path}).")
    from portfolio_bot import glide
    return glide.apply(json.load(open(path)))


def control_of(profile, kind):
    """suggest = shows trades, you place them; approve = waits for your OK; auto = autopilot.
    Read-only (shadow) portfolios can only ever suggest."""
    if kind == "shadow":
        return "suggest"
    c = profile.get("control")
    if c in ("suggest", "approve", "auto"):
        return c
    return "approve" if profile.get("approval") else "auto"


def make_broker(profile, store):
    mode = profile.get("mode", "sim")
    if mode == "sim":
        return B.SimBroker(store.p("sim_account.json"), profile.get("sim_start_cash", 10_000),
                           profile["rules"].get("sim_slippage_pct", 0.05))
    if mode == "alpaca_paper":
        return B.AlpacaBroker(store.p("alpaca_dividends.json"))
    if mode == "shadow":
        return B.ShadowBroker(os.path.join(HERE, "profiles", profile["holdings_csv"]))
    raise SystemExit(f"Unknown mode {mode!r} (use sim, alpaca_paper or shadow).")


# ---------------------------------------------------------------- one check
def check(profile, store, dry_run=False, force_execute=False, invest_only=0.0):
    """One check. invest_only > 0 is the afternoon deposits-only check (#281): invest that much new money, nothing else."""
    name = profile["name"]
    if os.path.exists(os.path.join(HERE, "STOP")) or not profile.get("enabled", True) or profile.get("paused"):
        store.log("PAUSED (emergency stop, paused, or turned off) -- doing nothing.")
        state = store.load_state()
        if state.get("last_run") and state.get("paused_on") != date.today().isoformat():
            state["paused_on"] = date.today().isoformat()     # these days weren't missed: nobody wanted a check (#496)
            store.save_state(state)
        return
    broker = make_broker(profile, store)
    state = store.load_state()
    today = date.today()
    if profile.get("trend"):                             # Strategy Lab only (admins' practice accounts): see lab.py
        from portfolio_bot import lab as LAB
        profile, lab_notes = LAB.apply_trend(profile, today=today)
        for n in lab_notes:
            store.log("   " + n)
    if invest_only:                                      # the planner invests only this much and never sells (engine.plan)
        profile = dict(profile, rules=dict(profile["rules"], invest_only=round(float(invest_only), 2)))
    funds = sorted({f for spec in profile["classes"].values() for f in spec["funds"]})
    last_seen = max(filter(None, (state.get("last_run"), state.get("paused_on"))), default=None)
    missed = X.missed_market_days(last_seen, today) if not dry_run else []
    if missed and state.get("missed_alerted") != today.isoformat():
        days = ", ".join(d.strftime("%a %b %d") for d in missed[:5]) + (" ..." if len(missed) > 5 else "")
        store.log(f"   note: missed {len(missed)} market-day check(s): {days} (computer off or asleep?). Catching up now.")
        alert(f"Portfolio {name}: missed {len(missed)} check(s)",
              f"No check on {days}. Was the computer off or asleep? Catching up now -- nothing was lost.")
        state["missed_alerted"] = today.isoformat()
    if hasattr(broker, "credit_dividends") and not dry_run:
        try:
            for sym, d, amt in broker.credit_dividends(today):
                store.append_csv("dividends.csv", [d, sym, round(amt, 2)], ["date", "symbol", "amount"])
                store.log(f"   dividend: {sym} paid ${amt:,.2f} ({d}) -- cash gets invested by the plan")
        except Exception as e:
            store.log(f"   (couldn't check dividends: {e})")
    cash, pos = broker.account()
    bench_sym = (profile.get("benchmark") or {}).get("symbol")
    B.QUOTE_INFO.clear()                                 # only judge the prices fetched for this check
    prices, prev = broker.prices(funds + list(pos) + [BENCH] + list(state.get("twin", {}).get("units", {}))
                                 + ([bench_sym] if bench_sym else []))

    # lots: bot keeps its own ledger; for holdings it didn't buy, use what the broker/CSV knows
    lots = lots_from(state)
    if broker.kind == "shadow":
        lots = [E.Lot(s, q, c if c else prices.get(s, 0), b) for s, q, c, b in broker.lot_rows]
    else:
        known = {}
        for l in lots:
            known[l.symbol] = known.get(l.symbol, 0) + l.qty
        avg = broker.avg_costs() if hasattr(broker, "avg_costs") else {}
        for s, q in pos.items():
            gap = q - known.get(s, 0)
            if gap > 1e-6:
                lots.append(E.Lot(s, gap, avg.get(s, prices.get(s, 0)), today))
        lots = [l for l in lots if pos.get(l.symbol, 0) > 1e-9]

    pay = X.paycheck_due(profile, state, today) if not dry_run and state.get("started") and not invest_only else 0.0
    if pay and (profile.get("paycheck") or {}).get("flexible"):
        value = cash + sum(q * prices.get(s, 0) for s, q in pos.items())
        pay, note = X.paycheck_review(profile, state, value, today)
        if note:
            store.log("   " + note)
            alert(f"Portfolio {name}: paycheck changed", note)
    if pay:
        pp = E.raise_cash(profile, pos, cash, prices, lots, pay, today)
        sells = ", ".join(f"sell ${o.dollars:,.0f} {o.symbol}" for o in pp.orders) or "use spare cash"
        if control_of(profile, broker.kind) == "auto" and broker.kind == "sim" and broker.market_open() and not pp.blocked:
            if pp.orders:
                execute(profile, store, broker, state, pp, prices, lots, today, "pay")
                lots = lots_from(state) if broker.kind != "shadow" else lots
            cash, pos = broker.account()
            if cash >= pay * 0.98:                              # sale proceeds land a hair short (spread)
                pay = min(pay, cash)
                broker.add_cash(-pay)
                state["deposits"] = state.get("deposits", 0) - pay
                state["paycheck_month"] = today.strftime("%Y-%m")
                if state.get("flex"):
                    state["flex"]["paid"] = round(float(state["flex"].get("paid", 0)) + pay, 2)
                store.append_csv("paychecks.csv", [today.isoformat(), round(pay, 2), sells], ["date", "amount", "how"])
                store.log(f"   PAYCHECK: ${pay:,.2f} sent to checking ({sells}, est. tax ${pp.est_tax:,.0f})")
                alert(f"Portfolio {name}: paycheck sent", f"${pay:,.2f} ({sells}). Est. tax ${pp.est_tax:,.0f}.")
            cash, pos = broker.account()
        elif not broker.market_open() and broker.kind != "shadow":
            store.log("   paycheck due -- market closed, will do it at the next check.")
        else:
            state["paycheck_month"] = today.strftime("%Y-%m")
            store.log(f"   PAYCHECK DUE: ${pay:,.2f} -- to raise it: {sells} (est. tax ${pp.est_tax:,.0f})")
            alert(f"Portfolio {name}: paycheck day", f"Move ${pay:,.2f} to checking. Least-tax way: {sells}. Est. tax ${pp.est_tax:,.0f}.")
    equity = cash + sum(q * prices.get(s, 0) for s, q in pos.items())
    if hasattr(broker, "extra_cash"):
        equity += broker.extra_cash()          # dividends the paper broker didn't pay (a real one would have)
    if state["started"] is None:
        state["started"] = today.isoformat()
        state["deposits"] = equity
        # what the account held on day one, so the owners can see the starting portfolio later
        state["start"] = {"date": today.isoformat(), "equity": round(equity, 2), "cash": round(cash, 2),
                          "positions": {s: {"shares": round(q, 6), "price": prices.get(s)} for s, q in pos.items() if q}}
    # "lazy twin": the same money put in the same target mix on day one and never touched again.
    # Comparing against it shows what the bot itself adds (rebalancing + tax savings), not just the market.
    if broker.kind != "shadow" and not dry_run:
        twin = state.setdefault("twin", {"units": {}, "deposits": 0.0})
        new_money = state["deposits"] - twin["deposits"]
        if new_money > 1:
            for cls, spec in profile["classes"].items():
                f = spec["funds"][0]
                if prices.get(f):
                    twin["units"][f] = twin["units"].get(f, 0) + new_money * spec["target"] / 100 / prices[f]
            twin["deposits"] = state["deposits"]
            twin.setdefault("mix", {c: float(spec["target"]) for c, spec in profile["classes"].items()})
        elif new_money < -1 and all(prices.get(f) for f in twin["units"]):
            # Money taken out (a withdrawal, a paycheck) leaves the twin too, from every fund in the same proportion,
            # so it still means "the same money in and out, never traded". It used to stay in the twin, so an account
            # that took money out looked like it trailed doing nothing (#299).
            tv = twin.get("cash", 0.0) + sum(q * prices[f] for f, q in twin["units"].items())
            keep = max(0.0, 1 + new_money / tv) if tv > 0 else 0.0
            twin["units"] = {f: q * keep for f, q in twin["units"].items()}
            if "cash" in twin:
                twin["cash"] = twin["cash"] * keep
            twin["deposits"] = state["deposits"]
        # When the TARGET mix is changed on purpose (a new pilot, a new age plan), the twin moves to the new mix once,
        # keeping its value, so it still answers "what if the bot never traded after the plan was set". Slow
        # age-based drift (~1-2 pts a year) and a copied real portfolio ("keep what he had") never trigger this.
        tgt = {c: float(spec["target"]) for c, spec in profile["classes"].items()}
        if twin.get("units") and "copied_from" not in state and all(prices.get(f) for f in twin["units"]):
            if "mix" not in twin:                                   # older state: read the mix it was built with
                tvals = {}
                for cls, spec in profile["classes"].items():
                    tvals[cls] = sum(q * prices[f] for f, q in twin["units"].items() if f in spec["funds"])
                tot = sum(tvals.values()) or 1
                twin["mix"] = {c: round(v / tot * 100, 1) for c, v in tvals.items()}
            if max(abs(tgt[c] - twin["mix"].get(c, 0)) for c in tgt) > 5:
                tv = sum(q * prices[f] for f, q in twin["units"].items())
                twin["units"] = {}
                for cls, spec in profile["classes"].items():
                    f = spec["funds"][0]
                    if prices.get(f) and tgt[cls] > 0:
                        twin["units"][f] = tv * tgt[cls] / 100 / prices[f]
                store.log(f"   note: do-nothing twin moved to the new target mix "
                          f"({', '.join(f'{c} {v:g}%' for c, v in tgt.items())}), value kept at ${tv:,.2f}")
                twin["mix"] = tgt
            elif twin["mix"] != tgt and max(abs(tgt[c] - twin["mix"].get(c, 0)) for c in tgt) <= 5:
                pass                                                # small drift: twin keeps its original mix
        elif twin.get("units") is not None and "mix" not in twin:
            twin["mix"] = tgt
    # daily snapshot for the dashboard chart (one row per day)
    if not dry_run and state.get("last_snapshot") != today.isoformat() and BENCH in prices:
        vals = E.class_values(profile, {s: q for s, q in pos.items() if s in prices}, prices)
        store.append_csv("snapshots.csv",
                         [today.isoformat(), round(equity, 2), round(cash, 2), round(state["deposits"], 2), prices[BENCH]]
                         + [round(vals[c], 2) for c in profile["classes"]],
                         ["date", "equity", "cash", "deposits", "spy"] + list(profile["classes"]))
        state["last_snapshot"] = today.isoformat()
        bv = X.update_benchmark(state, profile, prices, equity, state["deposits"])
        if bv is not None:
            store.append_csv("bench.csv", [today.isoformat(), round(bv, 2), (profile.get("benchmark") or {}).get("symbol")],
                             ["date", "value", "symbol"])
        if state.get("twin", {}).get("units"):
            tv = state["twin"].get("cash", 0.0) + sum(q * prices.get(f, 0) for f, q in state["twin"]["units"].items())
            store.append_csv("twin.csv", [today.isoformat(), round(tv, 2), round(state["twin"]["deposits"], 2)],
                             ["date", "twin", "deposits"])

    if (profile.get("rules") or {}).get("max_gain_per_year"):   # taxable gains already taken this year
        ytd = sum(float(r.get("gain") or 0) for r in X.read_csv(store.p("realized.csv"))
                  if str(r.get("sold", "")).startswith(str(today.year)))
        profile = dict(profile, rules=dict(profile["rules"], gain_so_far=round(ytd, 2)))
    p = E.plan(profile, pos, cash, prices, lots, hist_from(state), today, prev or state.get("prev_prices"),
               state.get("transition"))
    # don't trade on a price that's stale or that the exchange's own feed disagrees with (brokers.QUOTE_INFO)
    bad = B.price_problems(set(funds) | {s for s, q in pos.items() if q > 1e-9}) if broker.kind == "sim" else []
    if bad:
        p.blocked.append("Prices didn't pass the accuracy check, so no trades today: " + "; ".join(bad))
        p.orders = []
    if p.transition_state is not None and not dry_run:
        state["transition"] = p.transition_state
    state["prev_prices"] = {s: prices[s] for s in prices}
    plan_doc = {"date": today.isoformat(), "made": datetime.now().isoformat(timespec="seconds"),
                "equity": equity, "cash": cash, "drift": p.drift, "notes": p.notes, "blocked": p.blocked,
                "orders": [asdict(o) for o in p.orders], "est_tax": p.est_tax,
                "harvested_loss": p.harvested_loss, "mode": broker.kind, "status": "nothing to do",
                "priced_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "price_info": {s: B.QUOTE_INFO[s] for s in pos if s in B.QUOTE_INFO},
                "holdings": [{"symbol": s, "shares": round(q, 6), "price": prices.get(s),
                              "value": round(q * prices.get(s, 0), 2), "class": E.class_of(profile, s) or "not managed"}
                             for s, q in sorted(pos.items()) if q > 1e-9]}
    if invest_only:
        plan_doc["invest_only"] = round(float(invest_only), 2)      # so an approval later re-checks the same way
    drift_txt = ", ".join(f"{c} {d:+.1f}" for c, d in p.drift.items())
    store.log(f"[{name}] value ${equity:,.2f}  cash ${cash:,.2f}  drift(pts): {drift_txt}")
    for n in p.notes:
        store.log(f"   note: {n}")

    if p.blocked:
        plan_doc["status"] = "blocked"
        for b in p.blocked:
            store.log(f"   BLOCKED: {b}")
        if not dry_run:                                  # a dry run (also the re-check before an approved plan) tells no one
            alert(f"Portfolio {name}: needs a look", "\n".join(p.blocked))
    elif p.orders:
        for o in p.orders:
            store.log(f"   plan: {o.side.upper():4s} ${o.dollars:,.2f} {o.symbol}  -- {o.reason}")
        ctl = control_of(profile, broker.kind)
        if dry_run:
            plan_doc["status"] = "dry run (not sent)"
        elif ctl == "suggest" and not force_execute:
            plan_doc["status"] = "suggestion (you make the trades)"
            alert(f"Portfolio {name}: suggestion",
                  f"{len(p.orders)} trade(s) suggested, est. tax ${p.est_tax:,.0f}. See the portfolio dashboard.")
        elif ctl == "approve" and not force_execute:
            plan_doc["status"] = "pending approval"
            alert(f"Portfolio {name}: plan ready",
                  f"{len(p.orders)} trade(s), est. tax ${p.est_tax:,.0f}. Open the portfolio dashboard to approve.")
        elif not broker.market_open():
            plan_doc["status"] = "waiting for market open"
            store.log("   market closed -- will try again later.")
        else:
            execute(profile, store, broker, state, p, prices, lots, today, "dep" if invest_only else "plan")
            plan_doc["status"] = "done"
            cash, pos = broker.account()                     # show the account AFTER the trades
            vals = E.class_values(profile, {s: q for s, q in pos.items() if s in prices and E.class_of(profile, s)}, prices)
            tot = sum(vals.values()) + cash - E.cash_kept(profile, cash, cash + sum(q * prices.get(s, 0) for s, q in pos.items()), today)
            plan_doc["cash"] = cash
            plan_doc["equity"] = cash + sum(q * prices.get(s, 0) for s, q in pos.items())
            plan_doc["drift"] = {c: (vals[c] / tot * 100 - spec["target"]) if tot else 0 for c, spec in profile["classes"].items()}
            plan_doc["holdings"] = [{"symbol": s, "shares": round(q, 6), "price": prices.get(s), "value": round(q * prices.get(s, 0), 2),
                                     "class": E.class_of(profile, s) or "not managed"} for s, q in sorted(pos.items()) if q > 1e-9]
    if not dry_run:                                      # a dry run changes nothing: it must not replace an approved plan
        json.dump(plan_doc, open(store.plan_path, "w"), indent=1, default=str)
        state["last_run"] = today.isoformat()
        state["deposits_at_check"] = round(float(state.get("deposits") or 0), 2)   # money after this is "new" (#281)
        if invest_only:
            state["deposit_check"] = today.isoformat()                          # at most one afternoon check a day
        week = "%d-W%02d" % today.isocalendar()[:2]
        if state.get("summary_week") != week and profile.get("weekly_summary", True):
            try:
                s_ = X.weekly_summary(store.dir, profile, state)
                if s_:
                    alert(*s_)
                    store.log("   weekly summary sent to your phone")
            except Exception as e:
                store.log(f"   (weekly summary failed: {e})")
            state["summary_week"] = week
        store.save_state(state)
        X.ping_healthcheck(ROOT)
    return plan_doc


def order_round(state, today):
    """Today's round of orders: its number, and the IDs of the orders already written in the books."""
    r = state.get("order_round") or {}
    if r.get("date") != today.isoformat():
        r = state["order_round"] = {"date": today.isoformat(), "n": 1, "booked": []}
    return r


def order_ids(profile, n, today, kind, orders):
    """Each order's own ID number: same account, day, round and trade = same ID, so doing a run over (after a crash or
    a lost connection) can't buy or sell twice. A finished round moves the number on, so a later plan gets new IDs."""
    seen, out = {}, []
    for o in orders:
        k = f"{o.side}-{o.symbol}"
        seen[k] = seen.get(k, 0) + 1                     # a plan may hold two separate orders for the same fund
        out.append(f"bl-{profile['name']}-{today:%Y%m%d}-{kind}{n}-{k}" + (f"-{seen[k]}" if seen[k] > 1 else ""))
    return out


def execute(profile, store, broker, state, p, prices, lots, today, kind="plan"):
    hist = state["history"]
    failed, rnd = False, order_round(state, today)
    cash0, pos = broker.account()
    reserve = E.cash_kept(profile, cash0, cash0 + sum(q * prices.get(s, 0) for s, q in pos.items()), today)
    done = []
    for o, oid in zip(p.orders, order_ids(profile, rnd["n"], today, kind, p.orders)):   # sells come first (engine sorts them)
        try:
            if o.side == "buy":
                cash, _ = broker.account()
                dollars = min(o.dollars, cash - reserve)
                if dollars < profile["rules"].get("min_trade", 25):
                    store.log(f"   skip buy {o.symbol}: only ${cash:,.2f} cash left")
                    continue
            else:
                dollars = o.dollars
            qty = o.qty
            if profile.get("whole_shares"):           # many brokers can't buy fractional ETF shares
                px0 = prices[o.symbol]
                if o.side == "buy":
                    n = int(dollars // (px0 * 1.002))
                    if n < 1:
                        store.log(f"   skip buy {o.symbol}: ${dollars:,.2f} is less than one share")
                        continue
                    dollars = n * px0
                    qty = n
                else:
                    held = pos.get(o.symbol, 0)
                    want = qty if qty else dollars / px0
                    n = int(want) if want < held - 1e-6 else held
                    if n <= 0:
                        continue
                    qty, dollars = n, n * px0
            again = False
            try:
                q, px = broker.place_order(o.symbol, o.side, dollars, qty, prices[o.symbol], order_id=oid)
            except B.AlreadySent as e:                   # an earlier try got through: write it down, don't trade again
                q, px, again = e.qty, e.price, True
                store.log(f"   {o.side} {o.symbol} was already sent (order {oid}), so it was NOT sent again")
                if oid in rnd["booked"]:
                    continue                             # and already in the books
        except Exception as e:
            failed = True
            store.log(f"   ORDER FAILED {o.side} {o.symbol}: {e}")
            alert(f"Portfolio {profile['name']}: order failed", f"{o.side} {o.symbol}: {e}")
            break                                        # stop the rest -- never leave half a plan guessing
        loss = 0.0
        if o.side == "sell":
            gain, _ = E.fifo_sell(lots, o.symbol, q, px, today, profile.get("tax_rates", {"short_term": 24, "long_term": 15}))
            loss = max(0.0, -gain)
            for r in X.realized_rows(lots, o.symbol, q, px, today):
                store.append_csv("realized.csv", [r[k] for k in X.REALIZED_COLS], X.REALIZED_COLS)
        if not (again and o.side == "buy"):              # check() already counts shares the broker holds that we didn't know about
            lots = E.apply_fill(lots, o.symbol, o.side, q, px, today)
        hist.append({"symbol": o.symbol, "side": o.side, "date": today.isoformat(), "loss": round(loss, 2)})
        store.append_csv("trades.csv", [datetime.now().isoformat(timespec="seconds"), o.side, o.symbol,
                                        round(q, 6), round(px, 4), round(q * px, 2), round(o.est_tax, 2), o.reason],
                         ["time", "side", "symbol", "shares", "price", "dollars", "est_tax", "reason"])
        store.log(f"   FILLED {o.side} {q:.4f} {o.symbol} @ ${px:,.2f}")
        rnd["booked"].append(oid)
        done.append(f"{o.side} ${q*px:,.0f} {o.symbol}")
    if not failed:                                       # a failed round keeps its IDs: we can't be sure nothing got through
        rnd.update(n=rnd["n"] + 1, booked=[])
    state["lots"] = lots_to(lots)
    state["history"] = [h for h in hist if (today - date.fromisoformat(str(h["date"]))).days <= 400]
    state["harvested_total"] = state.get("harvested_total", 0) + p.harvested_loss
    state["est_tax_total"] = state.get("est_tax_total", 0) + p.est_tax
    if done:
        alert(f"Portfolio {profile['name']}: traded", "\n".join(done))


def approve(profile, store):
    if not os.path.exists(store.plan_path):
        sys.exit("No plan to approve.")
    doc = json.load(open(store.plan_path))
    if doc.get("status") != "pending approval":
        sys.exit(f"Plan status is '{doc.get('status')}', nothing to approve.")
    if doc["date"] != date.today().isoformat():
        sys.exit("That plan is from an earlier day (prices changed). A fresh one is made at the next check.")
    doc["status"] = "approved"
    json.dump(doc, open(store.plan_path, "w"), indent=1)
    print("Approved -- it will trade at the next check (within 5 minutes while the market is open).")


def run_approved(profile, store):
    """Approved plans are re-checked with fresh prices; they trade only if the plan is still the same."""
    doc = json.load(open(store.plan_path))
    if doc.get("status") != "approved" or doc["date"] != date.today().isoformat():
        return False
    if os.path.exists(os.path.join(HERE, "STOP")) or not profile.get("enabled", True) or profile.get("paused"):
        return False                                     # paused: keep the approval, trade once it's lifted
    broker = make_broker(profile, store)
    if not broker.market_open():
        return False
    inv = float(doc.get("invest_only") or 0)              # an afternoon deposits-only plan is re-checked the same way (#281)
    fresh = check(profile, store, dry_run=True, invest_only=inv)
    same = (fresh and {(o["symbol"], o["side"]) for o in fresh["orders"]} == {(o["symbol"], o["side"]) for o in doc["orders"]}
            and abs(sum(o["dollars"] for o in fresh["orders"]) - sum(o["dollars"] for o in doc["orders"]))
            <= 0.05 * max(1, sum(o["dollars"] for o in doc["orders"])))
    if not same:
        store.log("Approved plan changed with new prices -- making a new plan for you to approve.")
        check(profile, store, invest_only=inv)
        return True
    check(profile, store, force_execute=True, invest_only=inv)
    return True


def copy_from(profile, store, src_name):
    """Restart the PRACTICE account from a copy of a real (read-only) portfolio: same holdings, same cost
    basis, same cash. From then on the practice bot does exactly what it would do with the real money, and its
    'twin' becomes 'just keep what he had' -- so the dashboard shows bot vs. doing nothing, on HIS portfolio."""
    import shutil
    if profile.get("mode", "sim") != "sim":
        sys.exit("--copy-from only works on a sim (practice) profile.")
    src = load_profile(src_name)
    if src.get("mode") != "shadow":
        sys.exit(f"'{src_name}' isn't a read-only (shadow) profile -- import his positions first (import_holdings.bat).")
    real = B.ShadowBroker(os.path.join(HERE, "profiles", src["holdings_csv"]))
    cash, pos = real.account()
    if not pos and not cash:
        sys.exit("His holdings file is empty -- import his positions first (import_holdings.bat).")
    prices, _ = B.closing_prices(list(pos) + [BENCH])
    missing = [s for s in pos if not prices.get(s)]
    if missing:
        sys.exit(f"No price for {', '.join(missing)} -- check the symbols in {src['holdings_csv']}.")
    today = date.today()
    old = [f for f in os.listdir(store.dir) if os.path.isfile(store.p(f))]
    if old:
        bk = store.p(f"before_copy_{datetime.now():%Y%m%d_%H%M%S}")
        os.makedirs(bk)
        for f in old:
            shutil.move(store.p(f), os.path.join(bk, f))
    lots = []
    for s, q, c, b in real.lot_rows:
        lots.append(E.Lot(s, q, c if c else prices[s], b or (today - timedelta(days=400))))  # unknown date: assume >1 yr
    equity = cash + sum(q * prices[s] for s, q in pos.items())
    json.dump({"cash": cash, "positions": dict(pos), "div_checked": today.isoformat()},
              open(store.p("sim_account.json"), "w"), indent=1)
    st = store.load_state()
    st.update({"lots": lots_to(lots), "started": today.isoformat(), "deposits": equity,
               "twin": {"units": dict(pos), "cash": cash, "deposits": equity}, "copied_from": src_name,
               "start": {"date": today.isoformat(), "equity": round(equity, 2), "cash": round(cash, 2),
                         "positions": {s: {"shares": round(q, 6), "price": prices.get(s)} for s, q in pos.items() if q}}})
    store.save_state(st)
    store.log(f"Practice account reset to a COPY of {src_name}'s real holdings: ${equity:,.2f} "
              f"({len(pos)} holdings, ${cash:,.2f} cash). Twin = keep exactly these, never trade.")
    print(f"Done. Practice now starts from {src_name}'s real portfolio (${equity:,.2f}). Old practice files saved in {store.dir}.")


def serve(profile_name, after_check=None):
    """Run one profile's bot forever: checks once a weekday after run_time, heartbeat every 5 minutes.
    after_check(profile, store) runs after each check or approved run (used to publish the client app)."""
    profile = load_profile(profile_name)
    store = Store(profile["name"])
    if not X.instance_lock(store.p("bot.lock")):
        print(f"The {profile['name']} bot is already running in another window -- not starting a second copy.")
        time.sleep(8)
        return False
    run_at = profile.get("run_time", "07:00")
    store.log(f"Portfolio bot for {profile['name']} running ({profile.get('mode', 'sim')} mode). "
              f"Checks once a weekday after {run_at}. Close this window to stop.")
    while True:
        X.write_heartbeat(store.p("heartbeat.txt"))
        try:
            profile = load_profile(profile_name)              # pick up edits without a restart
            now = datetime.now()
            st = store.load_state()
            due = now.weekday() < 5 and now.strftime("%H:%M") >= run_at and st.get("last_run") != date.today().isoformat()
            ran = False
            if os.path.exists(store.plan_path) and run_approved(profile, store):
                ran = True
            elif due:
                check(profile, store)
                ran = True
            if ran and after_check:
                after_check(profile, store)
        except Exception as e:
            store.log(f"ERROR: {e}\n{traceback.format_exc()}")
            alert(f"Portfolio {profile_name}: error", str(e)[:300])
        time.sleep(300)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", required=True)
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--add-cash", type=float)
    ap.add_argument("--approve", action="store_true")
    ap.add_argument("--copy-from", help="restart this practice profile from a copy of a real (shadow) profile")
    a = ap.parse_args()
    profile = load_profile(a.profile)
    store = Store(profile["name"])
    if a.copy_from:
        return copy_from(profile, store, a.copy_from)
    if a.add_cash:
        broker = make_broker(profile, store)
        if broker.kind != "sim":
            sys.exit("--add-cash only works in sim mode (deposit in the broker itself otherwise).")
        broker.add_cash(a.add_cash)
        st = store.load_state(); st["deposits"] = st.get("deposits", 0) + a.add_cash; store.save_state(st)
        store.log(f"Deposited ${a.add_cash:,.2f} (sim). It gets invested at the next check.")
        return
    if a.approve:
        return approve(profile, store)
    if a.once or a.dry_run:
        check(profile, store, dry_run=a.dry_run)
        return
    serve(a.profile)

if __name__ == "__main__":
    main()
