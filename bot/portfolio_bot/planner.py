"""Planning math for the dashboard -- all from REAL monthly history (logs/portfolio/market_history.csv,
written by history_test.py: Vanguard total US / total international / total bond index funds, 2000->today).

  * will_it_last(): Monte Carlo. Re-plays random 12-month chunks of real history (keeps real crash
    patterns) thousands of times, with monthly spending that rises with inflation.
  * stress(): what each real crash did to each part of the mix, applied to today's dollars.
  * track_record(): every possible start month in history -- how often this mix made money.
"""
import os
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
HIST = os.path.join(os.path.dirname(HERE), "logs", "portfolio", "market_history.csv")
CRASHES = [("Dot-com crash", "2000-09", "2002-09"), ("2008 crisis", "2007-11", "2009-02"),
           ("COVID crash", "2020-01", "2020-03"), ("2022 stocks + bonds drop", "2022-01", "2022-09")]
_cache = {}


def history():
    if not os.path.exists(HIST):
        return None
    m = os.path.getmtime(HIST)
    if _cache.get("m") != m:
        _cache["r"] = pd.read_csv(HIST, index_col=0, parse_dates=True)
        _cache["m"] = m
    return _cache["r"]


HIST_LONG = os.path.join(os.path.dirname(HIST), "long_history.csv")   # Shiller US data 1871-2026 (stocks, 10y bonds, CPI)
_cache_long = {}


def long_history():
    if not os.path.exists(HIST_LONG):
        return None
    m = os.path.getmtime(HIST_LONG)
    if _cache_long.get("m") != m:
        _cache_long["r"] = pd.read_csv(HIST_LONG, index_col=0, parse_dates=True)
        _cache_long["m"] = m
    return _cache_long["r"]


def real_mix_returns_long(targets):
    """Monthly AFTER-INFLATION returns of the mix since 1871 (all stocks treated as US -- no older world data)."""
    L = long_history()
    if L is None:
        return None
    w = sum(t for c, t in targets.items() if column_for(c) != "Bonds") / 100
    mix = L["Stocks"] * w + L["Bonds"] * (1 - w)
    return (1 + mix) / (1 + L["Inflation"]) - 1


def column_for(cls):
    c = cls.lower()
    if "bond" in c:
        return "Bonds"
    if "world" in c or "intl" in c or "international" in c:
        return "World"
    return "US"


def mix_returns(targets):
    """Monthly returns of the target mix (rebalanced monthly -- close enough to the 5-pt band)."""
    r = history()
    if r is None:
        return None
    w = {}
    for cls, t in targets.items():
        col = column_for(cls)
        w[col] = w.get(col, 0) + t / 100
    return sum(r[c] * wt for c, wt in w.items())


def _paths(a, runs, months, seed):
    rng = np.random.default_rng(seed)
    starts = rng.integers(0, len(a) - 12, size=(runs, int(np.ceil(months / 12))))
    return np.stack([np.concatenate([a[s:s + 12] for s in row])[:months] for row in starts])


def _series(targets, data):
    """('long', real returns since 1871, inflation already removed) or ('recent', 2000-2026 nominal returns)."""
    if data == "long":
        r = real_mix_returns_long(targets)
        if r is not None:
            return "long", r.values, 0.0, str(r.index[0].year)
    mr = mix_returns(targets)
    if mr is None:
        return None, None, None, None
    return "recent", mr.values, 0.025, str(mr.index[0].year)


def will_it_last(targets, start_value, spend_month, years, add_month=0.0, inflation=None, runs=4000, seed=7,
                 guardrails=False, income=0.0, income_in=0.0, data="long"):
    """4,000 futures stitched from real 12-month stretches. data='long' = every year since 1871 with real inflation
    (spending stays in today's dollars); data='recent' = 2000-2026 with 2.5% inflation. `income` = Social Security /
    pension per month in today's dollars, starting `income_in` years from now; it covers spending first."""
    kind, a, infl_rate, since = _series(targets, data)
    if kind is None or start_value <= 0:
        return None
    if inflation is not None and kind == "recent":
        infl_rate = inflation
    months = int(years * 12)
    paths = _paths(a, runs, months, seed)
    infl = (1 + infl_rate) ** (np.arange(months) / 12)
    inc = np.where(np.arange(months) >= income_in * 12, income, 0.0)
    val = np.full(runs, float(start_value))
    alive = np.ones(runs, bool)
    yearly = [np.full(runs, float(start_value))]
    # Guardrails (Guyton-Klinger style "dynamic withdrawals", the top planning lever in Morningstar's research):
    # if the withdrawal rate climbs to 120% of the starting rate, cut spending 10%; at 80%, a 10% raise. Yearly.
    spend = np.full(runs, float(spend_month))
    first_net = max(spend_month - inc[0], 0) if months else 0
    start_rate = (first_net or max(spend_month - income, 0)) * 12 / start_value if start_value else 0
    cuts = np.zeros(runs)
    for m in range(months):
        net = np.maximum(spend - inc[m], 0.0)
        if guardrails and m and m % 12 == 0 and start_rate > 0:
            rate = np.where(val > 0, net * 12 * infl[m] / np.maximum(val, 1), 9)
            cut = alive & (rate > start_rate * 1.2)
            raise_ = alive & (rate < start_rate * 0.8) & (net > 0)
            spend = np.where(cut, spend * 0.9, np.where(raise_, spend * 1.1, spend))
            cuts += cut
            net = np.maximum(spend - inc[m], 0.0)
        val = np.where(alive, val * (1 + paths[:, m]) + add_month - net * infl[m], 0.0)
        alive &= val > 0
        val = np.maximum(val, 0)
        if (m + 1) % 12 == 0:
            yearly.append(val.copy())
    Y = np.stack(yearly)
    if kind == "recent":                           # show in today's dollars too, like the long view
        Y = Y / ((1 + infl_rate) ** np.arange(Y.shape[0]))[:, None]
    pct = lambda q: [round(float(x)) for x in np.percentile(Y, q, axis=1)]
    out = {"success": float(alive.mean()), "p10": pct(10), "p50": pct(50), "p90": pct(90),
           "years": int(years), "spend": spend_month, "runs": runs, "guardrails": guardrails,
           "income": income, "income_in": income_in, "data": kind, "since": since,
           "safe_spend": safe_spend(a, start_value, years, add_month, infl_rate, income=income, income_in=income_in)}
    if guardrails:
        out["avg_cuts"] = float(cuts.mean())
        out["typical_spend_end"] = float(np.median(spend))
    if kind == "long" and data == "long":          # second opinion: what if the future looks like 2000-2026?
        alt = will_it_last(targets, start_value, spend_month, years, add_month, None, 2000, seed, guardrails,
                           income, income_in, data="recent")
        if alt:
            out["recent_success"] = alt["success"]
            out["recent_safe_spend"] = alt["safe_spend"]
    return out


def panic(targets, value):
    """Behavioral coaching, Vanguard's biggest 'advisor alpha' item: what selling at the bottom of each
    real crash and waiting a year to get back in would have cost, versus riding it out."""
    r = history()
    if r is None:
        return None
    mr = mix_returns(targets)
    out = []
    for name, a, b in CRASHES:
        seg = mr.loc[a:b]
        if seg.empty:
            continue
        bottom = seg.index[-1]
        after = mr[mr.index > bottom]
        if len(after) < 24:
            continue
        stay = float(np.prod(1 + after.iloc[:36]))                 # 3 years after the bottom, stayed in
        panic_ = float(np.prod(1 + after.iloc[12:36]))             # sat in cash 12 months, then back in
        drop = float(np.prod(1 + seg) - 1)
        base = value * (1 + drop)
        out.append({"name": name, "bottom": str(bottom.date())[:7], "stayed": round(base * stay),
                    "panicked": round(base * panic_), "cost": round(base * (stay - panic_))})
    return out


def safe_spend(a, start_value, years, add_month, inflation, target=0.9, runs=1500, income=0.0, income_in=0.0):
    """Highest monthly spending (today's dollars) that lasted in ~90% of simulated futures (no guardrails)."""
    months = int(years * 12)
    paths = _paths(a, runs, months, 11)
    infl = (1 + inflation) ** (np.arange(months) / 12)
    inc = np.where(np.arange(months) >= income_in * 12, income, 0.0)
    lo, hi = 0.0, start_value / 60 + income
    for _ in range(18):
        mid = (lo + hi) / 2
        val = np.full(runs, float(start_value)); alive = np.ones(runs, bool)
        for m in range(months):
            val = np.where(alive, val * (1 + paths[:, m]) + add_month - max(mid - inc[m], 0.0) * infl[m], 0.0)
            alive &= val > 0
        if alive.mean() >= target:
            lo = mid
        else:
            hi = mid
    return round(lo, -1)


def stress(targets, value):
    r = history()
    if r is None:
        return None
    out = []
    for name, a, b in CRASHES:
        seg = r.loc[a:b]
        if seg.empty:
            continue
        hit = 0.0
        parts = []
        for cls, t in targets.items():
            g = float((1 + seg[column_for(cls)]).prod() - 1)
            hit += t / 100 * g
            parts.append({"class": cls, "change": round(g, 4)})
        sp = float((1 + seg["SP500"]).prod() - 1) if "SP500" in seg else None
        out.append({"name": name, "from": a, "to": b, "change": round(hit, 4), "dollars": round(value * hit),
                    "sp500": sp, "parts": parts})
    return out


def track_record(targets):
    mr = mix_returns(targets)
    if mr is None:
        return None
    a = mr.values
    out = []
    for yrs in (1, 5, 10, 15):
        m = yrs * 12
        if len(a) <= m:
            continue
        g = np.array([np.prod(1 + a[i:i + m]) - 1 for i in range(len(a) - m + 1)])
        out.append({"years": yrs, "up": float((g > 0).mean()), "worst": float(g.min()),
                    "median": float(np.median(g)), "best": float(g.max()), "periods": int(len(g))})
    first, last = mr.index[0], mr.index[-1]
    yrs = (last - first).days / 365.25
    cagr = float(np.prod(1 + a) ** (1 / yrs) - 1)
    return {"windows": out, "cagr": cagr, "since": str(first.date())[:7]}
