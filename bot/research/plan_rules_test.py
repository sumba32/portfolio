"""Do the app's new plan rules actually hold up? Lifecycle test on real US markets 1871-2026 (Shiller data:
S&P stocks, 10-year Treasuries, inflation; everything after inflation).
A saver starts at 25, adds $500/month (today's $) until retiring at 65, then spends for 30 years (to 95).
Test A: every historical start month (overlapping 70-year windows).  Test B: 5,000 block-bootstrap futures.
Measures: money at 65 (typical and bad-luck 10th percentile), the worst drop in the 5 years before retiring,
and the most a year the person can spend in retirement that lasts to 95 in 90% of cases (Kitces/Pfau measure)."""
import numpy as np, pandas as pd, itertools
L = pd.read_csv("bot/logs/portfolio/long_history.csv", index_col=0, parse_dates=True)
real = ((1 + L[["Stocks", "Bonds"]]).div(1 + L["Inflation"], axis=0) - 1).values
SAVE, LIVE = 40 * 12, 30 * 12; T = SAVE + LIVE; MONTHLY = 500
age = 25 + np.arange(T) / 12

def glide(pre_hold_yrs, at_ret, post_top, post_yrs, start=90):
    """stocks % by age: `start` until pre_hold_yrs before 65, straight line to at_ret at 65, then line to post_top over post_yrs."""
    to = 65 - age
    pre = np.where(to >= pre_hold_yrs, start, at_ret + (start - at_ret) * to / pre_hold_yrs)
    post = at_ret + (post_top - at_ret) * np.minimum(1, (age - 65) / post_yrs) if post_yrs else np.full(T, at_ret)
    return np.where(age < 65, pre, post)

def vanguard():   # 90% to age 40, 50% at 65, 30% at 72 and after
    to = 65 - age
    pre = np.where(to >= 25, 90, 50 + 40 * to / 25)
    post = 50 - 20 * np.minimum(1, (age - 65) / 7)
    return np.where(age < 65, pre, post)

# The app's path today is index.html mixFor(): 90% until 20 years out, 60% at 65, rising to 80% by 75. These labels
# were swapped before (#371): "NEW" named the 90 -> 50 -> 60 alternative, so the summary below ranked a plan the app
# doesn't use.
C = {"CURRENT app plan (90 -> 60 at 65 -> 80 by 75)": glide(20, 60, 80, 10),
     "Alternative (90 -> 50 at 65 -> 60 by 75)": glide(25, 50, 60, 10),
     "Vanguard target-date (90 -> 50 -> 30 at 72)": vanguard(),
     "Always 60/40": np.full(T, 60.0), "Always 80/20": np.full(T, 80.0), "Always 90/10": np.full(T, 90.0)}
for hold, atr, top, yrs in itertools.product([20, 25, 30], [40, 50, 60, 70], [50, 60, 70, 80], [10, 15]):
    if top >= atr:
        C.setdefault(f"grid {hold}y out, {atr}% at 65, {top}% by {65 + yrs}", glide(hold, atr, top, yrs))

H = np.stack([real[s:s + T] for s in range(0, len(real) - T + 1)])
rng = np.random.default_rng(7); nb = T // 12 + 1
st = rng.integers(0, len(real) - 12, size=(5000, nb))
B = np.stack([np.concatenate([real[s:s + 12] for s in row])[:T] for row in st])

def evaluate(S, pct):
    w = pct / 100
    r = S[:, :, 0] * w + S[:, :, 1] * (1 - w)
    v = np.zeros(len(S)); peak = np.zeros(len(S)); dd = np.zeros(len(S))
    for m in range(SAVE):
        v = v * (1 + r[:, m]) + MONTHLY
        if m >= SAVE - 60:
            peak = np.maximum(peak, v); dd = np.minimum(dd, v / peak - 1)
    at65 = v.copy()
    def lasts(spend):
        x = at65.copy(); ok = np.ones(len(x), bool)
        for m in range(SAVE, T):
            x = x * (1 + r[:, m]) - spend / 12; ok &= x > 0; x = np.maximum(x, 0)
        return ok.mean()
    lo, hi = 0.0, 300000.0
    for _ in range(24):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if lasts(mid) >= 0.9 else (lo, mid)
    return np.median(at65), np.percentile(at65, 10), np.median(dd), lo

rows = []
for name, p in C.items():
    a = evaluate(H, p); b = evaluate(B, p)
    rows.append((name, a[0], a[1], a[2] * 100, a[3], b[3], b[1]))
df = pd.DataFrame(rows, columns=["plan", "typical_at65", "bad10_at65", "worst_drop_5y_before", "safe_spend_hist", "safe_spend_boot", "bad10_at65_boot"])
df["safe_spend_avg"] = (df.safe_spend_hist + df.safe_spend_boot) / 2
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 48)
f = lambda x: f"{x:,.0f}"
print(f"historical windows: {len(H)} (starts {L.index[0]:%Y}-{L.index[len(H) - 1]:%Y}), bootstrap futures: {len(B)}; all in today's dollars")
named = df[~df.plan.str.startswith("grid")].sort_values("safe_spend_avg", ascending=False)
print(named.to_string(index=False, float_format=f))
g = df.sort_values("safe_spend_avg", ascending=False)
print("\nTop 12 of all", len(df), "paths tested (by safe spending):")
print(g.head(12).to_string(index=False, float_format=f))
new = df[df.plan.str.startswith("CURRENT")].iloc[0]
rank = (df.safe_spend_avg > new.safe_spend_avg).sum() + 1
best = g.iloc[0]
print(f"\nCURRENT app plan ranks {rank} of {len(df)}; it gets {new.safe_spend_avg / best.safe_spend_avg:.1%} of the best path's safe spending,"
      f" with a typical worst pre-retirement drop of {new.worst_drop_5y_before:.0f}% vs {best.worst_drop_5y_before:.0f}% for the best.")
df.to_csv("plan_rules_results.csv", index=False)
