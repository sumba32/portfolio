"""Trend-following check for the Strategy Lab (Dec 15, 2026). Uses rebalance_test.py's data and helpers.
Hold the mix while US stocks are above their 10-month average, bonds while below; compared with buy-and-hold.

What it found (90% stocks, every 30-year window 1871-2026, after inflation, no taxes):
  acting the month after the signal: typical 12.17x vs 6.83x, worst drop -43% vs -75%
  acting two months after (removes the boost from this data's monthly *average* prices): typical 6.68x vs 6.83x,
  worst drop -46% vs -75%.
So the reliable part is smaller crashes; the extra return mostly comes from how the old data was recorded, and taxes
eat into it in a taxable account. That's why it runs only in the admins' Strategy Lab, on live prices, not for clients.
Run:  python bot/research/trend_test.py
"""
import os
_HERE = os.path.dirname(os.path.abspath(__file__))
__file__ = os.path.join(_HERE, "rebalance_test.py")
exec(open(__file__).read().split("if __name__")[0])
# trend-following (Faber 2007 style): hold stocks only while the stock index is above its 10-month average, else bonds
idx = np.cumprod(1 + S)
sma = np.array([idx[max(0, i - 9):i + 1].mean() for i in range(len(idx))])
signal = idx >= sma            # decided at month end, applied next month
def trend(target, taxable=True, lag=1):
    n=len(starts); v=np.ones(n); price=np.ones(n); peak=np.ones(n); worst=np.zeros(n); tax=np.zeros(n); sw=np.zeros(n)
    basis=np.ones(n); prev=None
    for m in range(M):
        i = starts + m
        on = signal[i - lag]
        r = np.where(on, target * S[i] + (1 - target) * Bd[i], Bd[i])
        if prev is not None:
            switched = on != prev
            sw += switched
            if taxable:   # selling stocks to bonds realizes gains on the stock part
                gain = np.clip(v - basis, 0, None) * target
                t = np.where(switched & ~on, gain * TAX, 0); v -= t; tax += t / price
                basis = np.where(switched, v, basis)
            v -= np.where(switched, v * target * COST, 0)
        prev = on
        v *= 1 + r; price *= 1 + INF[i]
        real = v / price; peak = np.maximum(peak, real); worst = np.minimum(worst, real / peak - 1)
    return {"end": v / price, "worst": worst, "trades": sw / YEARS, "tax": tax, "stock_end": np.full(n, target), "put_in": np.ones(n)}
for target in (0.9, 0.6):
    for taxable in (True, False):
        base = simulate(target, 10, taxable=taxable)
        print(f"== {int(target*100)}% stocks, {'taxable' if taxable else 'IRA'}")
        print("  " + row("buy & hold (band 10)", base))
        print("  " + row("trend-following", trend(target, taxable), base))
print("\n--- robustness: act one month later (removes the monthly-average smoothing), and recent decades only")
import numpy as _np
dates = [r["Date"][:4] for r in rows]
for label, first in [("all 1871-1996 starts", 0), ("starts 1950+", dates.index("1950")), ("starts 1980+", dates.index("1980"))]:
    globals()["starts"] = _np.arange(first, len(S) - M)
    for lag in (1, 2):
        base = simulate(0.9, 10, taxable=False)
        t = trend(0.9, False, lag)
        print(f"  90% stocks IRA, {label}, delay {lag} mo: buy&hold {_np.median(base['end']):.2f}x (worst {base['worst'].min()*100:.0f}%), "
              f"trend {_np.median(t['end']):.2f}x (worst {t['worst'].min()*100:.0f}%), bad-5% {_np.percentile(base['end'],5):.2f}x vs {_np.percentile(t['end'],5):.2f}x, windows {len(starts)}")
