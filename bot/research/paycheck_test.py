"""Retirement-phase test on US history 1871-2026 (after inflation), every 30-year start month.
Plan's retirement mix: 60% stocks at 65 rising to 80% by 75 (HOW_IT_WORKS.md plan rules). $1,000,000 at 65.
A) Spending rule: fixed 4% of the start, raised with inflation, vs Guyton-Klinger guardrails (start higher, cut 10%
   when the rate drifts 20% above start, raise 10% when 20% below; no raise after a losing year).
B) Where withdrawals come from: proportional + monthly rebalance (today) vs 'bonds first after a drop' (when stocks are
   >15% below their high, take spending from bonds and don't rebalance into stocks... then rebalance when recovered)."""
import numpy as np, pandas as pd
L = pd.read_csv("bot/logs/portfolio/long_history.csv", index_col=0, parse_dates=True)
S = ((1 + L["Stocks"]) / (1 + L["Inflation"]) - 1).values; B = ((1 + L["Bonds"]) / (1 + L["Inflation"]) - 1).values
N = 30 * 12; starts = range(0, len(S) - N + 1)
w = lambda m: (60 + 20 * min(1, m / 120)) / 100          # stocks share by month of retirement

def run(st, rate, guard=False, order="prop"):
    s_, b_ = 1e6 * w(0), 1e6 * (1 - w(0)); spend = 1e6 * rate; start_rate = rate; spent = []; peak_s = 1.0; idx = 1.0; ok = True; min_sp = spend; last_year_ret = 0; yr_start = 1e6
    for m in range(N):
        t = st + m
        if m % 12 == 0 and m:
            tot = s_ + b_; yret = tot / yr_start - 1; yr_start = tot
            if guard:
                cur = spend / max(tot, 1)
                if cur > start_rate * 1.2: spend *= 0.9
                elif cur < start_rate * 0.8 and yret >= 0: spend *= 1.1
            min_sp = min(min_sp, spend)
        need = spend / 12; tot = s_ + b_
        if tot <= need: ok = False; spent.append(tot * 12); s_ = b_ = 0; break
        down = idx < peak_s * 0.85
        if order == "bonds_first" and down and b_ >= need: b_ -= need
        else:
            s_ -= need * s_ / tot; b_ -= need * b_ / tot
        spent.append(spend)
        s_ *= 1 + S[t]; b_ *= 1 + B[t]; idx *= 1 + S[t]; peak_s = max(peak_s, idx)
        tot = s_ + b_
        if not (order == "bonds_first" and idx < peak_s * 0.85):      # rebalance unless waiting out a drop
            s_, b_ = tot * w(m), tot * (1 - w(m))
    return ok, np.mean(spent) if spent else 0, s_ + b_, min_sp

def summary(rate, guard, order):
    r = [run(st, rate, guard, order) for st in starts]
    ok = np.mean([x[0] for x in r]); avg = np.median([x[1] for x in r]); end = np.percentile([x[2] for x in r], 10); worst_cut = min(x[3] for x in r)
    return ok, avg, end, worst_cut
print(f"{len(list(starts))} historical 30-year retirements, $1M at 65, after inflation\n")
print("rule                                  | lasted 30y | typical yearly spending | 10th pct left at 95 | lowest yearly spending")
for name, rate, g, o in [("Fixed 4% (raised with inflation)", .04, False, "prop"), ("Fixed 4%, bonds first after a drop", .04, False, "bonds_first"),
                         ("Guardrails starting at 5%", .05, True, "prop"), ("Guardrails 5%, bonds first after a drop", .05, True, "bonds_first"),
                         ("Guardrails starting at 4.5%", .045, True, "prop")]:
    ok, avg, end, lo = summary(rate, g, o)
    print(f"{name:38s}| {ok:9.0%} | ${avg:>10,.0f} | ${end:>12,.0f} | ${lo:>10,.0f}")


def run_floor(st, rate, floor, order="bonds_first"):
    """Guardrails with a floor (what the app uses: start 4.5%, floor 80% of the start)."""
    s_, b_ = 1e6*w(0), 1e6*(1-w(0)); spend=1e6*rate; start_rate=rate; spent=[]; peak=idx=1.0; yr=1e6; lo=spend; ok=True
    for m in range(N):
        t=st+m
        if m%12==0 and m:
            tot=s_+b_; yret=tot/yr-1; yr=tot; cur=spend/max(tot,1)
            if cur>start_rate*1.2: spend=max(spend*0.9, floor)
            elif cur<start_rate*0.8 and yret>=0: spend*=1.1
            lo=min(lo,spend)
        need=spend/12; tot=s_+b_
        if tot<=need: ok=False; break
        if order=="bonds_first" and idx<peak*0.85 and b_>=need: b_-=need
        else: s_-=need*s_/tot; b_-=need*b_/tot
        spent.append(spend); s_*=1+S[t]; b_*=1+B[t]; idx*=1+S[t]; peak=max(peak,idx); tot=s_+b_
        if not (order=="bonds_first" and idx<peak*0.85): s_,b_=tot*w(m),tot*(1-w(m))
    return ok, np.median(spent), s_+b_, lo

for name, rate, floor in [("Guardrails 4.5%, floor $36k (the app)", .045, 36000), ("Guardrails 5%, floor $35k", .05, 35000)]:
    r = [run_floor(st, rate, floor) for st in starts]
    print(f"{name:38s}| {np.mean([x[0] for x in r]):9.0%} | ${np.median([x[1] for x in r]):>10,.0f} | ${np.percentile([x[2] for x in r],10):>12,.0f} | ${min(x[3] for x in r):>10,.0f}")

# ---- result that chose the app's flexible paycheck (Dec 15, 2026), $1M at 65, 1,512 historical 30-year retirements:
#  Fixed 4% (raised with inflation)                     lasted 98%   typical $40,000/yr   lowest year $40,000
#  Guardrails from 4.5%, floor 80%, bonds first in drops lasted 100%  typical $50,300/yr   lowest year $36,000
#  (guardrails with no floor raised spending too, but the worst stretch cut it to ~$15,700/yr, so the app keeps a floor)
