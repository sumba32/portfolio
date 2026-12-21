"""Does rounding the stock target to whole percents beat the app's 5-point steps? (#371) Written from scratch to check
the Dec 20 strategy tests independently.
Data: data/us_annual_1928_2025.csv, annual S&P 500 total return (with dividends), 10-year Treasury total return and CPI
change, 1928-2025, from NYU Stern (Aswath Damodaran, "Historical Returns", January 2026) and the Minneapolis Fed CPI
table. Spot-checked Dec 20, 2026 against published figures (2008: -36.55% / +20.10%; 2022: -18.04% / -17.83%; 1931:
-43.84%). Everything after inflation. Run from the repo root: python bot/research/rounding_test.py
Glide path = index.html mixFor(): 90% stocks until 20 years out, 60 + 1.5/yr to 60% at retirement, then +2/yr to 80%.
Resampling here is a STATIONARY bootstrap (random block lengths, mean 5 years; Politis & Romano) instead of the zip's
fixed 5-year blocks, and every policy is scored on the same paths with a paired standard error."""
import os, numpy as np
d = np.loadtxt(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "us_annual_1928_2025.csv"), delimiter=",", skiprows=1)
assert d.shape == (98, 4) and d[0, 0] == 1928 and d[-1, 0] == 2025
real = (1 + d[:, 1:3] / 100) / (1 + d[:, 3:4] / 100) - 1          # [stocks, bonds] after inflation
FEE = 0.0025

def target(y_to_ret):                                                 # app's timeline need
    return 90.0 if y_to_ret >= 20 else 60 + 30 * y_to_ret / 20 if y_to_ret > 0 else min(80.0, 60 - 2 * y_to_ret)

def weights(save, live, rule, cap=95.0):
    out = []
    for t in range(save + live):
        x = min(target(save - t), cap)
        x = {"5pt": np.floor(x / 5 + 0.5) * 5, "1pt": np.floor(x + 0.5), "exact": x}[rule]
        out.append(min(x, cap) / 100)
    return np.array(out)

def stationary(n, T, rng, mean_block=5):
    idx = np.empty((n, T), int); idx[:, 0] = rng.integers(0, len(real), n)
    for t in range(1, T):
        new = rng.random(n) < 1 / mean_block
        idx[:, t] = np.where(new, rng.integers(0, len(real), n), (idx[:, t - 1] + 1) % len(real))
    return idx

def run(idx, w, save, start, add, spend, stock_shock=0.0):
    S, B = real[idx, 0] - stock_shock, real[idx, 1]
    g = (1 + B + (S - B) * w[None, :]) * (1 - FEE)
    v = np.full(len(idx), float(start)); nav = np.ones(len(idx)); peak = nav.copy(); dd = np.zeros(len(idx))
    for t in range(save):
        v = v * g[:, t] + add
        if t >= save - 5: nav *= g[:, t]; peak = np.maximum(peak, nav); dd = np.minimum(dd, nav / peak - 1)
    at65 = v.copy(); ok = np.ones(len(v), bool)
    for t in range(save, idx.shape[1]):
        v = v * g[:, t] - spend; ok &= v >= 0; v = np.maximum(v, 0)
    return at65, dd, ok

def compare(name, idx, save, start, add, spend, cap=95.0, shock=0.0):
    res = {r: run(idx, weights(save, 30, r, cap), save, start, add, spend, shock) for r in ("5pt", "1pt", "exact")}
    base = res["5pt"][2].astype(float)
    line = [name, f"cap {cap:.0f}", f"n={len(idx)}"]
    for r in ("5pt", "1pt", "exact"):
        diff = res[r][2].astype(float) - base
        se = diff.std(ddof=1) / np.sqrt(len(diff)) if len(diff) > 1 else 0
        line.append(f"{r}: success {100*res[r][2].mean():6.2f}% (vs 5pt {100*diff.mean():+.3f} ± {196*se:.3f}) p10@65 {np.percentile(res[r][0],10):>9,.0f} dd_p10 {100*np.percentile(res[r][1],10):6.1f}%")
    print(" | ".join(line))

rng = np.random.default_rng(20261220)
for save, start, add, spend in [(40, 0, 6000, 30000), (20, 150000, 9000, 24000), (10, 350000, 12000, 24000)]:
    T = save + 30
    hist = np.arange(len(real) - T + 1)[:, None] + np.arange(T)[None, :]
    compare(f"{save}y hist", hist, save, start, add, spend)
    boot = stationary(40000, T, rng)
    for cap in (95, 85, 75, 60):
        compare(f"{save}y boot", boot, save, start, add, spend, cap)
    compare(f"{save}y boot weak", boot, save, start, add, spend, 95, 0.015)
# out of sample: resample only 1928-1976, then only 1977-2025 (two halves the rule never "saw" together)
for lo, hi in ((0, 49), (49, 98)):
    sub = np.arange(lo, hi); rng2 = np.random.default_rng(7 + lo)
    idx = sub[stationary(40000, 70, rng2) % len(sub)]
    compare(f"40y boot {1928+lo}-{1928+hi-1} only", idx, 40, 0, 6000, 30000)
