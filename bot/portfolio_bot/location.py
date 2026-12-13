"""Asset location: WHICH account each part of the mix should live in, for a household with
regular (taxable), traditional (IRA/401k) and Roth accounts. Same total mix, lower taxes.

Rules from Vanguard's asset-location research (2022-2026):
  * Bonds first in traditional accounts, then Roth, then taxable (bond interest is taxed as income).
  * International stocks prefer the taxable account (the foreign tax credit only works there).
  * Remaining stocks fill taxable and any leftover Roth space.
Advice only -- the bot never moves money between accounts. Vanguard puts the benefit at up to
~0.3% a year after tax, depending on the household.
"""
ORDER = {
    "Bonds": ["traditional", "roth", "taxable"],
    "World": ["taxable", "traditional", "roth"],
    "US": ["taxable", "roth", "traditional"],
}


def plan(targets, accounts, column_for):
    """targets: {class: pct}; accounts: [{"name","type","value"}]. Returns per-account dollars per class."""
    accts = [dict(a, left=float(a.get("value", 0)), hold={}) for a in accounts if float(a.get("value", 0)) > 0]
    total = sum(a["left"] for a in accts)
    if total <= 0:
        return None
    need = {c: total * t / 100 for c, t in targets.items()}
    # place the least tax-efficient things first: bonds, then world, then US
    for cls in sorted(need, key=lambda c: {"Bonds": 0, "World": 1, "US": 2}[column_for(c)]):
        amt = need[cls]
        for kind in ORDER[column_for(cls)]:
            for a in accts:
                if amt <= 0.5:
                    break
                if a["type"] != kind or a["left"] <= 0:
                    continue
                put = min(a["left"], amt)
                a["hold"][cls] = a["hold"].get(cls, 0) + put
                a["left"] -= put
                amt -= put
    return [{"name": a["name"], "type": a["type"], "value": round(a["value"] if isinstance(a["value"], float) else float(a["value"]), 2),
             "hold": {c: round(v, 2) for c, v in a["hold"].items()}} for a in accts]


WITHDRAWAL_ORDER = [
    "Required minimum distributions (RMDs) from traditional accounts first, once they start -- skipping them costs a penalty.",
    "Then the regular (taxable) account: only the gains are taxed, often at the lower long-term rate.",
    "Then traditional IRA/401(k): fully taxed as income. In low-income years, consider pulling some early to fill a low tax bracket.",
    "Roth last: it grows tax-free the longest and has no RMDs for the owner.",
]
