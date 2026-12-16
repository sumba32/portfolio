"""How wide should the rebalancing band be? (Dec 15, 2026)

Every client profile uses band_pct = 10 (copied from the first practice profile, never tested). This replays
US stocks / US bonds month by month, 1871-2026 (bot/logs/portfolio/long_history.csv, after inflation), over every
30-year window, for several rules, with what the bot actually does:
  - checks monthly; trades only when a class is `band` points or more away from its target
  - new money goes to whatever is underweight first (so deposits rebalance for free, like the engine does)
  - 0.05% cost on every dollar traded; in a taxable account 15% tax on gains realized when selling (average cost)
Measures, after inflation: typical and bad-case (5th percentile) ending value, worst drop, trades a year, tax paid.
Run:  python bot/research/rebalance_test.py

What it found: wider bands only "earn more" because they let the account drift into more stocks (more risk). At the
same risk the 10-point band is as good as any: it trades least, so it pays the least tax, and monthly deposits do
most of the rebalancing for free. Decision: keep band_pct = 10.
"""
import csv
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
rows = list(csv.DictReader(open(os.path.join(HERE, "..", "logs", "portfolio", "long_history.csv"))))
S = np.array([float(r["Stocks"]) for r in rows])
Bd = np.array([float(r["Bonds"]) for r in rows])
INF = np.array([float(r["Inflation"]) for r in rows])
YEARS, M = 30, 360
starts = np.arange(0, len(S) - M)
COST, TAX = 0.0005, 0.15


def simulate(target, band, annual=False, taxable=True, add=0.0, never=False):
    """Vectorized over every start month. Returns dict of arrays (one value per window)."""
    n = len(starts)
    s = np.full(n, target)                     # dollars in stocks / bonds (start with 1.0 total)
    b = np.full(n, 1 - target)
    sb, bb = s.copy(), b.copy()                # cost basis
    price = np.ones(n)                         # inflation index to turn into real dollars
    peak, worst = np.ones(n), np.zeros(n)
    trades, tax = np.zeros(n), np.zeros(n)
    put_in = np.ones(n)
    for m in range(M):
        idx = starts + m
        s *= 1 + S[idx]; b *= 1 + Bd[idx]; price *= 1 + INF[idx]
        if add:
            new = add * price                   # same real amount every month
            put_in += add
            tot = s + b + new
            want_s = np.clip(target * tot - s, 0, new)
            s += want_s; sb += want_s; b += new - want_s; bb += new - want_s
        tot = s + b
        drift = (s / tot - target) * 100
        if never:
            do = np.zeros(n, bool)
        elif annual:
            do = np.full(n, m % 12 == 11)
        else:
            do = np.abs(drift) >= band
        if do.any():
            move = (s - target * tot) * do      # >0: sell stocks
            sell_s, sell_b = np.clip(move, 0, None), np.clip(-move, 0, None)
            if taxable:
                g = sell_s * (1 - sb / np.maximum(s, 1e-12)) + sell_b * (1 - bb / np.maximum(b, 1e-12))
                t = np.clip(g, 0, None) * TAX
            else:
                t = 0
            sb *= 1 - sell_s / np.maximum(s, 1e-12); bb *= 1 - sell_b / np.maximum(b, 1e-12)
            c = np.abs(move) * COST
            s -= move; b += move
            bb += np.clip(move, 0, None); sb += np.clip(-move, 0, None)
            # tax and costs come out of the account proportionally
            hit = (t + c) / np.maximum(s + b, 1e-12)
            s *= 1 - hit; b *= 1 - hit; sb *= 1 - hit; bb *= 1 - hit
            trades += do; tax += t / price
        real = (s + b) / price
        peak = np.maximum(peak, real if not add else peak)
        if not add:
            worst = np.minimum(worst, real / peak - 1)
    real = (s + b) / price
    return {"end": real, "worst": worst, "trades": trades / YEARS, "tax": tax, "stock_end": s / (s + b), "put_in": put_in}


def row(name, r, base=None):
    e = r["end"]
    out = (f"{name:<22} typical {np.median(e):6.2f}x  bad 5% {np.percentile(e, 5):6.2f}x  "
           f"worst drop {np.min(r['worst']) * 100 if np.any(r['worst']) else 0:6.1f}%  "
           f"trades/yr {np.mean(r['trades']):4.2f}  tax {np.mean(r['tax']):.3f}  stocks at end {np.median(r['stock_end']) * 100:4.1f}%")
    if base is not None:
        out += f"  vs 10-pt: {np.median(e / base['end'] - 1) * 100:+5.2f}% typical"
    return out


if __name__ == "__main__":
    print(f"{len(starts)} thirty-year windows, {rows[0]['Date'][:4]}-{rows[-1]['Date'][:4]}, after inflation\n")
    for target in (0.9, 0.8, 0.6):
        for taxable in (True, False):
            for add in (0.0, 0.004):
                label = f"{int(target * 100)}/{int(round((1 - target) * 100))}, {'taxable' if taxable else 'IRA'}, {'monthly deposits' if add else 'lump sum'}"
                print("==", label)
                base = simulate(target, 10, taxable=taxable, add=add)
                for name, kw in [("never rebalance", {"never": True}), ("once a year", {"annual": True}),
                                 ("band 2.5 pts", {"band": 2.5}), ("band 5 pts", {"band": 5}), ("band 7.5 pts", {"band": 7.5}),
                                 ("band 10 pts (today)", {"band": 10}), ("band 15 pts", {"band": 15})]:
                    r = simulate(target, kw.pop("band", 10), taxable=taxable, add=add, **kw)
                    print("  " + row(name, r, base))
                print()
