"""A read-only look at an existing portfolio before any transition trades (#370). Research groundwork only: nothing
calls this yet, it never places, proposes or changes orders, and it says "unknown" instead of guessing.

Why it's needed: the engine rebalances only the funds in the plan. Holdings outside the plan, including the ones a
client protects ("keep"), are left out of class_values(), so a $100k account with $40k of protected stocks and $60k
managed at 60/40 holds 76% stocks, not 60%. Nothing compares that combined exposure with the client's stock limit
(#367). And today's practice transfers start as cash: the app collects no positions, share counts, cost basis or
purchase dates, so a real review needs those first.

Tax notes (rules of thumb, not advice): in a regular (taxable) account, selling shares held more than a year is a
long-term gain or loss, a year or less is short-term (IRS Topic 409); without a known cost basis the gain can't be
estimated, so it's reported as unknown, never as $0. In an IRA or Roth, sales inside the account aren't taxed.
"""
from portfolio_bot.engine import LONG_TERM_DAYS, class_of


def _is_bond_class(name):
    return "bond" in name.lower()


def review_existing(profile, positions, prices, lots, today, stock_cap=None, keep=()):
    """profile: an engine profile (classes -> target, funds); positions: {symbol: shares}; prices: {symbol: price};
    lots: engine Lots (symbol, qty, cost, bought); stock_cap: the most stock the client's answers allow, in percent
    (#367), or None; keep: symbols the client protects. Returns a dict of plain facts and flags."""
    keep = {str(k).upper() for k in keep}
    taxable = profile.get("account_type", "taxable") == "taxable"
    managed_val = {"stock": 0.0, "bond": 0.0}
    outside, unpriced, overlap = {}, [], []
    for s, q in positions.items():
        if q <= 1e-9:
            continue
        px = prices.get(s)
        if not px or px <= 0:
            unpriced.append(s)
            continue
        v = q * px
        c = class_of(profile, s)
        if c is None:
            outside[s] = v
        else:
            managed_val["bond" if _is_bond_class(c) else "stock"] += v
            if s in keep:
                overlap.append(s)           # protected, but also a plan fund: rebalancing could still sell it
    managed = managed_val["stock"] + managed_val["bond"]
    out_total = sum(outside.values())
    protected = sum(v for s, v in outside.items() if s in keep)
    total = managed + out_total
    # outside holdings are counted as stock: we don't know what they are, and assuming stock can only overstate risk
    combined_stock = managed_val["stock"] + out_total
    pct = lambda x, of: round(100 * x / of, 1) if of > 0 else None

    missing_basis, mixed_terms, gains, unknown_gain = [], [], {}, []
    for s, q in positions.items():
        if q <= 1e-9 or s in unpriced:
            continue
        mine = [l for l in lots if l.symbol == s]
        covered = sum(l.qty for l in mine)
        if covered + 1e-6 < q:                                  # some shares have no known cost
            missing_basis.append(s)
            unknown_gain.append(s)
            continue
        terms = {(today - l.bought).days > LONG_TERM_DAYS for l in mine}
        if len(terms) > 1:
            mixed_terms.append(s)
        if taxable:
            gains[s] = round(sum(l.qty * (prices[s] - l.cost) for l in mine), 2)

    flags = []
    if stock_cap is not None and total > 0 and combined_stock / total * 100 > stock_cap + 1e-9:
        flags.append(f"All together this is {pct(combined_stock, total)}% stocks, above the {stock_cap:g}% the client's answers allow, "
                     f"although the managed part is {pct(managed_val['stock'], managed)}%.")
    if overlap:
        flags.append("Protected, but also in the plan (rebalancing could sell them): " + ", ".join(sorted(overlap)))
    if unpriced:
        flags.append("No price, so left out of every total: " + ", ".join(sorted(unpriced)))
    if missing_basis:
        flags.append("Cost basis missing for some or all shares, so the tax on selling them is unknown: " + ", ".join(sorted(missing_basis)))
    if mixed_terms and taxable:
        flags.append("Shares bought both more and less than a year ago (long- and short-term): " + ", ".join(sorted(mixed_terms)))
    if not taxable:
        flags.append("Retirement account (IRA or Roth): sales inside it aren't taxed.")
    return {"total": round(total, 2), "managed": round(managed, 2), "outside": round(out_total, 2), "protected": round(protected, 2),
            "managed_stock_pct": pct(managed_val["stock"], managed), "combined_stock_pct": pct(combined_stock, total),
            "over_cap": bool(stock_cap is not None and total > 0 and combined_stock / total * 100 > stock_cap + 1e-9),
            "overlap": sorted(overlap), "unpriced": sorted(unpriced), "missing_basis": sorted(missing_basis),
            "mixed_terms": sorted(mixed_terms), "gains_if_sold": gains if taxable else {},
            "unknown_gain": sorted(unknown_gain) if taxable else [], "taxable": taxable, "flags": flags}
