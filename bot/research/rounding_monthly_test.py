"""Whole-percent vs 5-point stock targets, month by month (#371). Needs bot/logs/portfolio/long_history.csv
(python bot/research/build_long_history.py path/to/ie_data.xls). Run from the repo root.

Criteria, set before running: a rule is "better" only if, on paths it didn't choose from, it beats today's 5-point
steps on retirement failures (fixed real spending that runs out before 95) by more than its 95% paired margin, without
a worse 10th-percentile drop in the last 5 working years or more trading. Otherwise keep 5-point steps.

Model (US only: Shiller has no world stocks, so the app's 33% world share is treated as US stocks):
  * the app's glide path (index.html mixFor): 90% stocks until 20 years out, 60% at 65, then +2 points a year to 80%
  * how the target is stored: "5pt" (today: nearest 5), "1pt" (nearest whole %), "exact"; and how the app adopts a new
    target: ageCheck() switches only when it moved 5+ points ("adopt5", today), or every month ("adopt1")
  * monthly: returns, then a deposit (or a withdrawal) split toward the target, then a rebalance when stocks drift 5+
    points from target (the bot's band); 0.05% cost on each dollar traded; 0.25% a year fee
  * stationary bootstrap of whole months (random blocks, average 5 years), all rules on the same paths
"""
import os, sys, numpy as np, pandas as pd

L = pd.read_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "logs", "portfolio", "long_history.csv"), index_col=0, parse_dates=True)
REAL = ((1 + L[["Stocks", "Bonds"]]).div(1 + L["Inflation"], axis=0) - 1).values
FEE, COST, BAND = 0.0025 / 12, 0.0005, 0.05


def target(years_to_ret):
    return np.where(years_to_ret >= 20, 90.0, np.where(years_to_ret > 0, 60 + 1.5 * years_to_ret, np.minimum(80.0, 60 - 2 * years_to_ret)))


def path_weights(save_m, live_m, store, adopt):
    yrs = (save_m - np.arange(save_m + live_m)) / 12
    raw = target(yrs)
    stored = {"5pt": np.floor(raw / 5 + 0.5) * 5, "1pt": np.floor(raw + 0.5), "exact": raw}[store]
    if adopt == "adopt1":
        return stored / 100
    out, cur = np.empty_like(stored), stored[0]
    for t, x in enumerate(stored):
        if abs(x - cur) >= 5 - 1e-9:
            cur = x
        out[t] = cur
    return out / 100


def stationary(n, T, rng, pool, mean_block=60):
    idx = np.empty((n, T), int); idx[:, 0] = rng.choice(pool, n)
    for t in range(1, T):
        new = rng.random(n) < 1 / mean_block
        nxt = idx[:, t - 1] + 1
        nxt = np.where(np.isin(nxt, pool), nxt, rng.choice(pool, n))      # stay inside the chosen years
        idx[:, t] = np.where(new, rng.choice(pool, n), nxt)
    return idx


def run(idx, w, save_m, start, monthly, spend_m, shock=0.0, pause=None):
    n, T = idx.shape
    rs, rb = REAL[idx, 0] - shock / 12, REAL[idx, 1]
    S, B = np.full(n, start * w[0]), np.full(n, start * (1 - w[0]))
    nav, peak, dd = np.ones(n), np.ones(n), np.zeros(n)
    traded, alive = np.zeros(n), np.ones(n, bool)
    for t in range(T):
        before = S + B
        S, B = S * (1 + rs[:, t]) * (1 - FEE), B * (1 + rb[:, t]) * (1 - FEE)
        if t >= save_m - 60 and t < save_m:
            nav *= np.where(before > 0, (S + B) / np.maximum(before, 1e-9), 1); peak = np.maximum(peak, nav); dd = np.minimum(dd, nav / peak - 1)
        flow = (monthly if t < save_m else -spend_m)
        if t < save_m and pause is not None:
            flow = np.where(pause[:, t], 0.0, flow)
        flow = np.broadcast_to(flow, (n,)).astype(float)
        tot = S + B + flow
        want_s = tot * w[t]
        # deposits buy the underweight side first, withdrawals sell the overweight side first (no forced rebalance)
        ds = np.clip(want_s - S, np.minimum(flow, 0), np.maximum(flow, 0))
        S, B = S + ds, B + (flow - ds)
        S, B = np.where(B < 0, S + B, S), np.maximum(B, 0.0)      # a withdrawal bigger than one side takes the rest from the other
        B, S = np.where(S < 0, B + S, B), np.maximum(S, 0.0)
        ok = (S + B) > 0
        alive &= ok | (t < save_m)
        S, B = np.where(ok, S, 0.0), np.where(ok, B, 0.0)
        tot = S + B
        drift = np.abs(S / np.maximum(tot, 1e-9) - w[t])
        reb = (drift >= BAND) & ok
        move = np.where(reb, np.abs(tot * w[t] - S), 0.0)
        traded += move
        S = np.where(reb, tot * w[t], S); B = np.where(reb, tot - S, B)
        cost = move * COST; S -= cost * w[t]; B -= cost * (1 - w[t])
        if t == save_m - 1:
            at_ret = S + B
    return {"fail": ~alive, "at65": at_ret, "dd": dd, "traded": traded}


def table(name, idx, save_y, start, monthly_add, spend_y, rules, shock=0.0, pause=None):
    save_m = save_y * 12
    res = {r: run(idx, path_weights(save_m, 360, *r), save_m, start, monthly_add, spend_y / 12, shock, pause) for r in rules}
    base = res[rules[0]]["fail"].astype(float)
    print(f"\n{name}  ({len(idx):,} paths)")
    for r in rules:
        x = res[r]; d = x["fail"].astype(float) - base; m = 1.96 * d.std(ddof=1) / np.sqrt(len(d))
        moves = int(np.abs(np.diff(path_weights(save_m, 360, *r))).astype(bool).sum())
        print(f"  {r[0]:5} {r[1]:6}  retirement failures {100*x['fail'].mean():6.2f}%  (vs today {100*d.mean():+.3f} ± {100*m:.3f})"
              f"  p10 at 65 ${np.percentile(x['at65'],10):>9,.0f}  p10 drop {100*np.percentile(x['dd'],10):6.1f}%"
              f"  traded ${np.median(x['traded']):>9,.0f}  target changes {moves}")
    return res


if __name__ == "__main__":
    rng = np.random.default_rng(371)
    RULES = [("5pt", "adopt5"), ("1pt", "adopt5"), ("exact", "adopt5"), ("1pt", "adopt1"), ("exact", "adopt1")]
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 10000
    allm = np.arange(len(REAL))
    for save_y, start, add, spend in ((40, 0, 500, 30000), (20, 150000, 750, 24000), (10, 350000, 1000, 24000)):
        T = (save_y + 30) * 12
        idx = stationary(N, T, rng, allm)
        table(f"{save_y} years of saving, then 30 years of ${spend:,}/yr (1871-2026 resampled)", idx, save_y, start, add, spend, RULES)
        if save_y == 40:
            table("  same, stocks earn 1.5%/yr less", idx, save_y, start, add, spend, RULES, shock=0.015)
            down = np.zeros((N, T), bool)                       # 2 years without deposits, starting in a 20%+ drawdown (layoffs)
            for i in range(N):
                cum = np.cumprod(1 + REAL[idx[i, :save_y * 12 - 24], 0]); low = np.where(cum / np.maximum.accumulate(cum) < 0.8)[0]
                s = low[0] if len(low) else rng.integers(0, save_y * 12 - 24); down[i, s:s + 24] = True
            table("  same, deposits stop for 2 years when stocks are 20%+ down", idx, save_y, start, add, spend, RULES, pause=down)
    half = len(REAL) // 2
    for lo, hi, label in ((0, half, "1871-1948"), (half, len(REAL), "1949-2026")):
        idx = stationary(N, 840, rng, np.arange(lo, hi))
        table(f"40 years of saving, only {label} resampled (held out)", idx, 40, 0, 500, 30000, RULES)
