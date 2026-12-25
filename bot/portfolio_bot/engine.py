"""Portfolio manager brain -- pure math, no internet, no orders. Everything here is unit-tested.

Ideas used (sources in README.md):
  * Hold a target mix of cheap index funds per "asset class" (e.g. US stocks / world stocks / bonds).
  * Threshold rebalancing (Vanguard): only trade when a class drifts 5+ percentage points off target.
  * New cash is always put into whatever is most underweight first -- buying, not selling, fixes drift.
  * Tax-loss harvesting (taxable accounts only): sell a fund that is down, buy its "twin" fund
    (same kind of index, different company) so the mix stays the same and the loss lowers taxes.
  * Wash-sale guard: never buy back a fund within 30 days of selling it at a loss.
  * Safety caps: no margin, only allowed funds, max sells per day, max single order.
"""
import calendar
from dataclasses import dataclass, field
from datetime import date, timedelta

WASH_DAYS = 30
LONG_TERM_DAYS = 365


@dataclass
class Lot:
    symbol: str
    qty: float
    cost: float          # price paid per share
    bought: date


@dataclass
class Order:
    symbol: str
    side: str            # "buy" | "sell"
    dollars: float
    reason: str
    est_tax: float = 0.0
    qty: float = 0.0     # for sells: shares to sell (0 = use dollars)


@dataclass
class Plan:
    orders: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    drift: dict = field(default_factory=dict)          # class -> actual - target (percentage points)
    blocked: list = field(default_factory=list)        # safety messages
    est_tax: float = 0.0
    harvested_loss: float = 0.0
    transition_state: dict = None                      # progress of moving out of individual stocks (runner saves it)


# ---------------------------------------------------------------- helpers
def class_of(profile, symbol):
    for cls, spec in profile["classes"].items():
        if symbol in spec["funds"]:
            return cls
    return None


def holdings_value(positions, prices):
    """positions: {symbol: shares}. Returns {symbol: dollars}. Missing price -> KeyError on purpose."""
    return {s: q * prices[s] for s, q in positions.items() if q > 1e-9}


def cash_reserve(rules, account_value):
    """Cash the bot keeps aside. A fixed amount, or, with cash_reserve_pct, that share of what the account is worth
    right now, capped at the fixed amount (so a $1,000 account keeps $10, not $1,000)."""
    cap = float(rules.get("cash_reserve", 0.0) or 0)
    pct = rules.get("cash_reserve_pct")
    if pct is None:
        return cap
    return round(min(cap, max(0.0, float(pct)) / 100 * max(0.0, account_value)), 2)


def ease_waiting(profile, today):
    """Dollars of the first deposit still waiting under "Ease in over 6 months" (#490): 1/6 goes in at the start and 1/6 on
    the same day of each month after. It only depends on the date, so a late or skipped check catches up by itself."""
    e = profile.get("ease") or {}
    try:
        amount, months, start = float(e["amount"]), int(e["months"]), date.fromisoformat(str(e["start"])[:10])
    except (KeyError, TypeError, ValueError):
        return 0.0
    if amount <= 0 or months < 1:
        return 0.0
    gone = (today.year - start.year) * 12 + today.month - start.month
    if today.day < min(start.day, calendar.monthrange(today.year, today.month)[1]):
        gone -= 1
    return round(amount * (1 - min(months, max(0, gone) + 1) / months), 2)


def cash_kept(profile, cash, account_value, today):
    """Cash the planner leaves alone: the cushion, plus what's still waiting to be eased in. Never more than the cash
    that's there, so taking money out can't make the bot sell funds to refill the waiting part."""
    cushion = cash_reserve(profile["rules"], account_value)
    return cushion + min(ease_waiting(profile, today), max(0.0, cash - cushion))


def class_values(profile, positions, prices):
    vals = {c: 0.0 for c in profile["classes"]}
    for s, v in holdings_value(positions, prices).items():
        c = class_of(profile, s)
        if c is not None:
            vals[c] += v
    return vals


def weights_check(profile):
    tot = sum(spec["target"] for spec in profile["classes"].values())
    if abs(tot - 100) > 0.01:
        raise ValueError(f"targets add up to {tot}%, must be 100%")


def recent_loss_sales(history, today, days=WASH_DAYS):
    """Symbols sold at a loss in the last `days` days (history: list of dicts)."""
    out = set()
    for h in history:
        if h["side"] == "sell" and h.get("loss", 0) > 0 and (today - h["date"]).days <= days:
            out.add(h["symbol"])
    return out


def recent_buys(history, today, days=WASH_DAYS):
    return {h["symbol"] for h in history if h["side"] == "buy" and (today - h["date"]).days <= days}


def buy_symbol(profile, cls, today, history):
    """First fund in the class that isn't wash-sale blocked. None if all are blocked."""
    blocked = recent_loss_sales(history, today)
    for s in profile["classes"][cls]["funds"]:
        if s not in blocked:
            return s
    return None


def fifo_sell(lots, symbol, qty, price, today, rates):
    """Which lots a sale of `qty` shares uses (FIFO, like most brokers). Returns (gain, est_tax)."""
    left, gain, tax = qty, 0.0, 0.0
    for lot in sorted([l for l in lots if l.symbol == symbol], key=lambda l: l.bought):
        if left <= 1e-12:
            break
        take = min(left, lot.qty)
        g = take * (price - lot.cost)
        long = (today - lot.bought).days > LONG_TERM_DAYS
        gain += g
        if g > 0:
            tax += g * (rates["long_term"] if long else rates["short_term"]) / 100
        left -= take
    return gain, tax


def apply_fill(lots, symbol, side, qty, price, today):
    """Update the lot ledger after a fill (FIFO for sells)."""
    if side == "buy":
        lots.append(Lot(symbol, qty, price, today))
        return lots
    left = qty
    for lot in sorted([l for l in lots if l.symbol == symbol], key=lambda l: l.bought):
        take = min(left, lot.qty)
        lot.qty -= take
        left -= take
        if left <= 1e-12:
            break
    return [l for l in lots if l.qty > 1e-9]


# ---------------------------------------------------------------- the planner
def transition_sells(profile, positions, prices, lots, today, tstate, day_cap, rates):
    """Move out of individual stocks / funds that aren't in the plan, the tax-smart way (tested: beats selling
    everything at once by about $6-12k per $100k). Profile: "transition": {"enabled": true, "years": 3,
    "keep": ["XYZ"], "max_gain_per_year": 0 (0 = no cap), "start_year": 2027}
      * losers (worth less than paid): sold right away -- no tax, and the loss lowers this year's tax bill
      * winners: spread over `years` tax years, smallest gain per dollar first, so the tax bill is split up
      * IRA/Roth accounts: no tax on sales, so everything is sold right away
      * never more than `day_cap` dollars a day (the rest continues on the next checks)
    Returns (orders, new_state, notes)."""
    t = profile.get("transition") or {}
    managed = {f for spec in profile["classes"].values() for f in spec["funds"]}
    keep = set(t.get("keep", []))
    unk = [s for s, q in positions.items() if q > 1e-9 and s not in managed and s not in keep and prices.get(s)]
    if not t.get("enabled") or not unk:
        return [], tstate, []
    taxable = profile.get("account_type", "taxable") == "taxable"
    years = max(1, int(t.get("years", 3)))
    start_year = int(t.get("start_year") or (tstate or {}).get("start_year") or today.year)
    end_year = start_year + years - 1
    def basis(s):                                        # cost of the shares held now (lots may lag a manual sale)
        my = [l for l in lots if l.symbol == s]
        lq = sum(l.qty for l in my)
        return sum(l.qty * l.cost for l in my) * positions[s] / lq if lq > 0 else 0.0
    losers, winners = [], []
    for s in unk:
        v = positions[s] * prices[s]
        b = basis(s)
        (losers if (b and v < b) or not taxable else winners).append(s)
    st = dict(tstate or {})
    if st.get("year") != today.year:                     # first check of the year: snapshot what's left to sell
        w_val = sum(positions[s] * prices[s] for s in winners)
        years_left = max(1, end_year - today.year + 1)
        st = {"year": today.year, "start_year": start_year, "budget": round(w_val / years_left, 2),
              "start_shares": {s: positions[s] for s in winners},
              "cost_ps": {s: basis(s) / positions[s] for s in winners},
              "gain_cap": float(t.get("max_gain_per_year", 0) or 0)}
    # progress this year = shares gone since the snapshot (works whether the bot or a person placed the sales)
    gone = {s: max(0.0, q0 - positions.get(s, 0.0)) for s, q0 in st.get("start_shares", {}).items()}
    st["sold"] = round(sum(g * prices.get(s, 0) for s, g in gone.items()), 2)
    st["gain"] = round(sum(g * (prices.get(s, 0) - st["cost_ps"].get(s, 0)) for s, g in gone.items()), 2)
    orders, notes, used = [], [], 0.0
    for s in sorted(losers, key=lambda s: positions[s] * prices[s], reverse=True):
        dollars = positions[s] * prices[s]
        if used + dollars > day_cap:
            notes.append(f"Transition: {s} waits for the next check (daily sell limit).")
            continue
        gain, tax = fifo_sell(lots, s, positions[s], prices[s], today, rates) if taxable else (0.0, 0.0)
        why = "Transition: sell at a loss (lowers taxes)" if taxable else "Transition: tax-free account, move to the plan"
        orders.append(Order(s, "sell", dollars, why, tax, qty=positions[s]))
        used += dollars
    left = st["budget"] - st["sold"]
    ratio = lambda s: (positions[s] * prices[s] - basis(s)) / max(positions[s] * prices[s], 1e-9)
    for s in sorted(winners, key=ratio):
        if left < 1 or used >= day_cap:
            break
        have = positions[s] * prices[s]
        dollars = min(have, left, day_cap - used)
        if st["gain_cap"]:
            room = st["gain_cap"] - st["gain"] - sum(max(0.0, o.dollars * ratio(o.symbol)) for o in orders if o.symbol in winners)
            if room <= 0:
                break
            dollars = min(dollars, room / max(ratio(s), 1e-9))
        if dollars < 1:
            continue
        qty = positions[s] if dollars >= have - 0.01 else dollars / prices[s]
        gain, tax = fifo_sell(lots, s, qty, prices[s], today, rates)
        orders.append(Order(s, "sell", dollars, f"Transition: {today.year} share of the gains ({years}-year plan, smallest gain first)", tax, qty=qty))
        used += dollars; left -= dollars
    if orders:
        notes.append(f"Moving out of stocks not in the plan: {', '.join(o.symbol for o in orders)}. "
                     f"This year's planned sales of winners: ${st['budget']:,.0f} (done before today: ${st['sold']:,.0f}).")
    elif winners:
        notes.append(f"Transition on track: this year's share of winners is done; the rest waits for {today.year + 1}.")
    return orders, st, notes


def plan(profile, positions, cash, prices, lots, history, today, prev_prices=None, tstate=None):
    """Decide today's orders. Nothing is sent anywhere -- the runner does that (or asks for approval)."""
    weights_check(profile)
    rules = profile["rules"]
    p = Plan()
    # #281: the afternoon check invests only the money that came in since the morning check (this many dollars at most):
    # no selling, no tax-loss swaps, and any other cash (a paycheck, a withdrawal) stays where it is
    invest_only = max(0.0, float(rules.get("invest_only") or 0))

    # --- price sanity: a missing or crazy price stops everything (bad data must never trade)
    managed = {f for spec in profile["classes"].values() for f in spec["funds"]}
    held = {s for s, q in positions.items() if q > 0}
    must = (held & managed) | {spec["funds"][0] for spec in profile["classes"].values()}
    for s in sorted(managed | held):
        if s not in prices or not prices[s] or prices[s] <= 0:
            if s in must:
                p.blocked.append(f"No price for {s} -- not trading today.")
        elif prev_prices and prev_prices.get(s) and abs(prices[s] / prev_prices[s] - 1) > rules.get("max_price_jump_pct", 25) / 100:
            p.blocked.append(f"{s} price moved {prices[s]/prev_prices[s]-1:+.0%} since last check -- looks like bad data, not trading.")
    unknown = [s for s in held if s not in managed]
    if p.blocked:
        return p
    all_pos = dict(positions)
    outside_value = sum(q * prices[s] for s, q in positions.items() if s not in managed and q > 0 and prices.get(s))
    positions = {s: q for s, q in positions.items() if s in managed}

    vals = class_values(profile, positions, prices)
    invested = sum(vals.values())
    reserve = cash_kept(profile, cash, invested + cash, today)
    total = invested + cash - reserve
    t_orders = []
    if unknown and (profile.get("transition") or {}).get("enabled") and not invest_only:
        lim = profile["limits"].get("max_sell_pct_per_day", 35) / 100
        rates0 = profile.get("tax_rates", {"short_term": 24, "long_term": 15})
        t_orders, p.transition_state, tn = transition_sells(profile, all_pos, prices, lots, today, tstate,
                                                            (0.9 * lim * (invested + cash + outside_value)) if lim < 1 else float("inf"), rates0)
        p.notes += tn
        kept = sorted(set(unknown) - {o.symbol for o in t_orders} - {s for s in unknown if s in set((profile.get("transition") or {}).get("keep", []))})
        if (profile.get("transition") or {}).get("keep"):
            p.notes.append("Kept on purpose (not in the plan): " + ", ".join((profile.get("transition") or {})["keep"]))
        proceeds = sum(o.dollars for o in t_orders)
        cash += proceeds
        total += proceeds
        p.est_tax += sum(o.est_tax for o in t_orders)
        p.harvested_loss += sum(max(0.0, sum(l.qty * l.cost for l in lots if l.symbol == o.symbol) * (o.qty / all_pos[o.symbol]) - o.dollars)
                                for o in t_orders if "loss" in o.reason)
    elif unknown:
        p.notes.append("Not managed (not in the plan, left alone): " + ", ".join(unknown))
    if total <= 0:
        p.notes.append("Nothing to invest.")
        return p
    for c, spec in profile["classes"].items():
        p.drift[c] = (vals[c] / total * 100 - spec["target"]) if total else 0.0

    min_trade = rules.get("min_trade", 25.0)
    taxable = profile.get("account_type", "taxable") == "taxable"
    rates = profile.get("tax_rates", {"short_term": 24, "long_term": 15})
    sim_cash = cash - reserve
    sim_vals = dict(vals)
    sim_hist = list(history)
    sim_lots = [Lot(l.symbol, l.qty, l.cost, l.bought) for l in lots]
    sim_pos = dict(positions)

    # --- 1) tax-loss harvesting (taxable only): swap a losing fund for its twin
    if taxable and rules.get("tax_loss_harvest", True) and not invest_only:
        bought_recently = recent_buys(history, today)
        for c, spec in profile["classes"].items():
            funds = spec["funds"]
            for s in funds:
                q = positions.get(s, 0)
                if q <= 0:
                    continue
                my_lots = [l for l in sim_lots if l.symbol == s]
                basis = sum(l.qty * l.cost for l in my_lots)
                if basis <= 0:
                    continue
                loss = basis - q * prices[s]
                if loss < rules.get("tlh_min_loss", 100) or loss / basis * 100 < rules.get("tlh_min_loss_pct", 5):
                    continue
                if s in bought_recently:
                    p.notes.append(f"Skipped harvesting {s}: bought within 30 days (wash-sale rule).")
                    continue
                twin = next((f for f in funds if f != s and f not in recent_loss_sales(sim_hist, today)), None)
                if twin is None:
                    p.notes.append(f"Skipped harvesting {s}: no twin fund available right now.")
                    continue
                dollars = q * prices[s]
                p.orders.append(Order(s, "sell", dollars, f"Tax-loss harvest: down ${loss:,.0f}, swap to {twin}", 0.0, qty=q))
                p.orders.append(Order(twin, "buy", dollars, f"Tax-loss harvest: replaces {s} (same kind of fund)"))
                p.harvested_loss += loss
                sim_pos[s] = 0.0
                sim_pos[twin] = sim_pos.get(twin, 0.0) + dollars / prices[twin]
                sim_lots = [l for l in sim_lots if l.symbol != s] + [Lot(twin, dollars / prices[twin], prices[twin], today)]
                sim_hist.append({"symbol": s, "side": "sell", "date": today, "loss": loss})
                sim_hist.append({"symbol": twin, "side": "buy", "date": today})

    # --- 2) is a rebalance needed?
    band = rules.get("band_pct", 5.0)
    out_of_band = {c: d for c, d in p.drift.items() if abs(d) >= band}
    if invest_only:                                  # the afternoon check never sells; the next morning check rebalances
        out_of_band = {}
    if out_of_band and sim_cash >= min_trade:
        # would investing the spare cash alone pull everything back inside the band? then don't sell.
        after = cash_fill(profile, sim_vals, sim_cash)
        tot = sum(after.values())
        if all(abs(after[c] / tot * 100 - spec["target"]) < band for c, spec in profile["classes"].items()):
            p.notes.append("Drift fixed with spare cash instead of selling (no taxes).")
            out_of_band = {}
    if out_of_band:
        p.notes.append("Rebalancing: " + ", ".join(f"{c} {d:+.1f} pts" for c, d in out_of_band.items()) + f" (limit {band:g})")
        targets = {c: total * spec["target"] / 100 for c, spec in profile["classes"].items()}
        # Settings -> Taxes: "most taxable gain per year". Sales that would go past it are held back; spare cash and
        # new deposits fix the drift instead. Sales at a loss are always fine.
        gain_cap = float(rules.get("max_gain_per_year", 0) or 0) if taxable else 0.0
        gain_room = gain_cap - float(rules.get("gain_so_far", 0) or 0)
        held_back = 0.0
        # sells: overweight classes, newest-funded fund last... sell from the fund with the smallest tax hit
        for c, spec in profile["classes"].items():
            excess = sim_vals[c] - targets[c]
            if excess < min_trade:
                continue
            for s in sorted([f for f in spec["funds"] if sim_pos.get(f, 0) > 0],
                            key=lambda f: fifo_sell(sim_lots, f, sim_pos[f], prices[f], today, rates)[1] / max(sim_pos[f] * prices[f], 1)):
                if excess < min_trade:
                    break
                have = sim_pos[s] * prices[s]
                dollars = min(have, excess)
                qty = sim_pos[s] if dollars >= have - 0.01 else dollars / prices[s]
                gain, tax = fifo_sell(sim_lots, s, qty, prices[s], today, rates) if taxable else (0.0, 0.0)
                if gain_cap and gain > 0 and gain > gain_room:
                    keep_share = max(0.0, gain_room) / gain     # sell only as much as fits under the limit
                    held_back += dollars * (1 - keep_share)
                    dollars *= keep_share
                    if dollars < min_trade:
                        continue
                    qty = dollars / prices[s]
                    gain, tax = fifo_sell(sim_lots, s, qty, prices[s], today, rates)
                if gain_cap and gain > 0:
                    gain_room -= gain
                p.orders.append(Order(s, "sell", dollars, f"Rebalance: {c} is overweight", tax, qty=qty))
                p.est_tax += tax
                sim_cash += dollars
                sim_vals[c] -= dollars
                excess -= dollars
                sim_pos[s] -= qty
                if gain < 0:
                    sim_hist.append({"symbol": s, "side": "sell", "date": today, "loss": -gain})
    if out_of_band and held_back >= min_trade:
        p.notes.append(f"Held back about ${held_back:,.0f} of sales to stay under your ${gain_cap:,.0f} yearly limit on "
                       "taxable gains. New deposits will fix the rest of the drift.")
    # --- 3) put spare cash to work, most-underweight first (this alone fixes most drift)
    if invest_only:
        sim_cash = min(sim_cash, invest_only)
        p.notes.append(f"Afternoon check: investing the ${invest_only:,.2f} that came in since this morning. No selling.")
    if sim_cash >= min_trade:
        total_after = sum(sim_vals.values()) + sim_cash
        gaps = {c: total_after * spec["target"] / 100 - sim_vals[c] for c, spec in profile["classes"].items()}
        need = {c: g for c, g in gaps.items() if g > 0}
        tot_need = sum(need.values())
        for c, g in sorted(need.items(), key=lambda kv: -kv[1]):
            dollars = sim_cash * g / tot_need if tot_need > sim_cash else g
            dollars = min(dollars, sim_cash)
            if dollars < min_trade:
                continue
            s = buy_symbol(profile, c, today, sim_hist)
            if s is None:
                p.notes.append(f"Can't buy {c} today: every fund in it is wash-sale blocked. Cash waits.")
                continue
            p.orders.append(Order(s, "buy", dollars, f"Invest cash: {c} is underweight"))
            sim_vals[c] += dollars
        if not out_of_band and need:
            p.notes.append("Investing spare cash into the most underweight funds.")
    if ease_waiting(profile, today) and not invest_only:
        p.notes.append(f"Easing in: ${min(ease_waiting(profile, today), max(0.0, cash)):,.0f} waits in cash and goes in monthly.")

    p.orders = merge(t_orders + p.orders)
    proceeds_t = sum(o.dollars for o in t_orders)
    have = cash - proceeds_t                         # the account's own cash, before today's sales
    if have < -0.01:
        p.blocked.append(f"The account's cash is below zero (-${-have:,.2f}) -- needs a human look.")
    safety(profile, p, invested + cash + outside_value - proceeds_t, have - reserve, all_pos, prices,
           extra_allowed={o.symbol for o in t_orders})
    return p


def cash_fill(profile, vals, cash):
    """Class values after spreading `cash` over the underweight classes (no selling)."""
    vals = dict(vals)
    total_after = sum(vals.values()) + cash
    gaps = {c: total_after * spec["target"] / 100 - vals[c] for c, spec in profile["classes"].items()}
    need = {c: g for c, g in gaps.items() if g > 0}
    tot_need = sum(need.values())
    for c, g in need.items():
        vals[c] += cash * g / tot_need if tot_need > cash else g
    return vals


def merge(orders):
    """Buy and sell of the same fund on the same day cancel out (keeps trades and wash-sale risk low)."""
    by = {}
    for o in orders:
        by.setdefault(o.symbol, []).append(o)
    out = []
    for s, os_ in by.items():
        buys = sum(o.dollars for o in os_ if o.side == "buy")
        sells = sum(o.dollars for o in os_ if o.side == "sell")
        if buys and sells:
            net = buys - sells
            if abs(net) < 1:
                continue
            side = "buy" if net > 0 else "sell"
            first = next(o for o in os_ if o.side == side)
            out.append(Order(s, side, abs(net), first.reason + " (netted)", first.est_tax if side == "sell" else 0.0))
        else:
            out.extend(os_)
    return sorted(out, key=lambda o: 0 if o.side == "sell" else 1)


def safety(profile, p, equity, cash, positions, prices, extra_allowed=()):
    lim = profile["limits"]
    allowed = {f for spec in profile["classes"].values() for f in spec["funds"]}
    sell_only = set(extra_allowed)                     # transition: may SELL these, never buy them
    keep = []
    sells = sum(o.dollars for o in p.orders if o.side == "sell")
    if equity > 0 and sells / equity * 100 > lim.get("max_sell_pct_per_day", 35):
        p.blocked.append(f"Plan sells {sells/equity:.0%} of the account in one day (limit {lim.get('max_sell_pct_per_day', 35)}%) -- needs a human look.")
    for o in p.orders:
        if o.symbol in sell_only and o.side == "sell" and o.symbol not in allowed:
            if o.qty > positions.get(o.symbol, 0) + 1e-6:
                p.blocked.append(f"Tried to sell more {o.symbol} than owned -- order dropped.")
                continue
            keep.append(o)
            continue
        if o.symbol not in allowed:
            p.blocked.append(f"{o.symbol} isn't on the allowed list -- order dropped.")
            continue
        if o.side == "sell" and o.qty > positions.get(o.symbol, 0) + 1e-6:
            p.blocked.append(f"Tried to sell more {o.symbol} than owned -- order dropped.")
            continue
        if o.side == "sell" and equity > 0 and o.dollars / equity * 100 > lim.get("max_order_pct", 60):
            p.blocked.append(f"{o.side} {o.symbol} ${o.dollars:,.0f} is over {lim.get('max_order_pct', 60)}% of the account -- needs a human look.")
        keep.append(o)
    buys = sum(o.dollars for o in keep if o.side == "buy")
    sells_ok = sum(o.dollars for o in keep if o.side == "sell")
    # `cash` is what's spare after the cushion. Below the cushion (the account grew after its cash was invested, so 1%
    # of it is now a few cents more than what's left) nothing is spare, and buys may use only today's sales. This used
    # to stop even a plan with no trades, with a "needs a look" alert to the owners and the client (Dec 17, 2026).
    if buys > max(0.0, cash) + sells_ok + 0.01:
        p.blocked.append("Buys would need more cash than the account has (no borrowing allowed).")
    p.orders = keep


# ---------------------------------------------------------------- taking money out
def raise_cash(profile, positions, cash, prices, lots, amount, today):
    """Which sells free up `amount` dollars with the least tax and the least damage to the mix.
    Sells come out of whatever is most overweight AFTER the withdrawal, and inside each group from the
    fund whose sale costs the least tax (losses first, then long-term gains)."""
    rates = profile.get("tax_rates", {"short_term": 24, "long_term": 15})
    taxable = profile.get("account_type", "taxable") == "taxable"
    managed = {f for spec in profile["classes"].values() for f in spec["funds"]}
    pos = {s: q for s, q in positions.items() if s in managed and q > 0}
    reserve = cash_reserve(profile["rules"], cash + sum(q * prices.get(s, 0) for s, q in pos.items()))
    need = max(0.0, amount - max(0.0, cash - reserve))       # spare cash covers part of it first
    p = Plan()
    if need <= 0:
        p.notes.append(f"Spare cash already covers ${amount:,.0f}. Nothing to sell.")
        return p
    vals = class_values(profile, pos, prices)
    total_after = sum(vals.values()) + cash - reserve - amount
    if total_after < 0:
        p.blocked.append(f"Asking for ${amount:,.0f} but the managed funds and cash only add up to ${sum(vals.values()) + cash - reserve:,.0f}.")
        return p
    excess = {c: vals[c] - total_after * spec["target"] / 100 for c, spec in profile["classes"].items()}
    left = need
    sim_pos = dict(pos)
    while left > 0.5:
        c = max(excess, key=excess.get)
        funds = [f for f in profile["classes"][c]["funds"] if sim_pos.get(f, 0) > 1e-9]
        if not funds:
            excess[c] = -1e18
            if all(v == -1e18 for v in excess.values()):
                break
            continue
        f = min(funds, key=lambda s: fifo_sell(lots, s, sim_pos[s], prices[s], today, rates)[1] / max(sim_pos[s] * prices[s], 1))
        take = min(left, sim_pos[f] * prices[f], max(excess[c], 0) or left)
        if take <= 0.5:
            take = min(left, sim_pos[f] * prices[f])
        qty = take / prices[f]
        gain, tax = fifo_sell(lots, f, qty, prices[f], today, rates) if taxable else (0.0, 0.0)
        p.orders.append(Order(f, "sell", take, f"Raise cash: {c} is the most overweight after the withdrawal", tax, qty=qty))
        p.est_tax += tax
        sim_pos[f] -= qty
        excess[c] -= take
        left -= take
    p.orders = merge(p.orders)
    after = {c: (vals[c] - sum(o.dollars for o in p.orders if class_of(profile, o.symbol) == c)) for c in vals}
    tot = sum(after.values()) + max(0.0, cash - reserve - amount + need)
    p.drift = {c: (after[c] / tot * 100 - spec["target"]) if tot else 0 for c, spec in profile["classes"].items()}
    p.notes.append(f"Sells ${need:,.0f}" + (f" and uses ${amount - need:,.0f} of spare cash" if amount > need else "") + f". Estimated tax ${p.est_tax:,.0f}.")
    return p
