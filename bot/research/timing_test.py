"""Should the bot wait for a good time to buy? And how careful should uneven pay, no cushion and a big purchase be? (Dec 24, 2026)

Replays US stocks and 10-year Treasuries month by month from 1871, after inflation, from every start month.
Run:  python bot/research/timing_test.py [long_history.csv]     (columns Stocks, Bonds, Inflation: see build_long_history.py)
First run on the public Shiller copy in github.com/datasets/s-and-p-500 (bonds worked out from its 10-year yield).
Past results don't say what comes next. The windows overlap a lot, so "% of start months" isn't a chance of winning.

What it found (after inflation, today's dollars):
  1. Waiting for a dip earned LESS. $10,000 for 20 years at 85% stocks: buy now typically $33,898; wait for a 10% drop
     $29,283; wait for a 20% drop $23,470. $300 a month for 37 years: $516,073 invested every month, $467,182 when
     waiting for 10% below the high (ahead in 8% of start months). The bad-luck results were lower too.
     Decision: the bot never holds money back to guess a better day.
  2. Spreading a big first deposit over 6 months typically cost under 1%. Fine as a choice for nervous people, not a default.
  3. Uneven pay with a cushion: 60% cost growth for nothing at 15+ years (no limit ended ahead in 89-100% of start months).
     At 10 years no limit did a little better typically ($135,845 vs $132,683), a little worse with bad luck ($85,298 vs $86,574).
     No cushion, with $9,000 forced out in every crash: 75% beat 60% in 84-100% of start months at 15+ years; at 10 years
     bad luck was worse with 75%. Decision: uneven pay sets no limit by itself; no cushion is 75% at 15+ years out, else 60%.
  4. Big purchase: lowering stocks a little every year ("countdown") was tried and DROPPED. For money needed in 10 years it
     typically ended with $15,977, against $18,409 for today's range, and bad luck wasn't better. The question stays as it is.
"""
import csv
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "logs", "portfolio", "long_history.csv")
rows = list(csv.DictReader(open(PATH)))
NS, NB, INF = (np.array([float(r[k]) for r in rows]) for k in ("Stocks", "Bonds", "Inflation"))
ST, BD = (1 + NS) / (1 + INF) - 1, (1 + NB) / (1 + INF) - 1
# waiting cash: a smooth 0.2% a month before inflation (about 2.4% a year), roughly a savings account over the whole period
CASH = 1.002 / (1 + INF) - 1
LEVEL = np.r_[1, np.cumprod(1 + NS)]                              # what people see: dividends in, before inflation
DOWN = LEVEL / np.maximum.accumulate(LEVEL) - 1
REAL = np.cumprod(1 + ST)
BEAR = REAL / np.maximum.accumulate(REAL) - 1 <= -.2
N = len(ST)


def lump(years, rule, arg=None, w=.85):
    """$10,000 on day one: buy now, wait for a drop from the high seen since day one, or spread it out."""
    s0 = np.arange(N - years * 12 + 1)
    v, c = np.zeros(len(s0)), np.full(len(s0), 10000.)
    top = LEVEL[s0].copy()
    for m in range(years * 12):
        t = s0 + m
        top = np.maximum(top, LEVEL[t])
        if rule == "now":
            x = c
        elif rule == "dip":
            x = np.where(LEVEL[t] / top - 1 <= -arg, c, 0)
        else:
            x = c / (arg - m) if m < arg else c * 0
        v, c = v + x, c - x
        v = v * (1 + w * ST[t] + (1 - w) * BD[t])
        c = c * (1 + CASH[t])
    return v + c


def monthly(years, dip=0, w=.85):
    """$300 a month: invested right away, or saved up until stocks are `dip` below their high."""
    s0 = np.arange(N - years * 12 + 1)
    v, c = np.zeros(len(s0)), np.zeros(len(s0))
    for m in range(years * 12):
        t = s0 + m
        c = c + 300
        x = np.where(DOWN[t] <= -dip, c, 0)
        v, c = (v + x) * (1 + w * ST[t] + (1 - w) * BD[t]), (c - x) * (1 + CASH[t])
    return v + c


def limit(years, cap, start, no_cushion):
    """$300 a month on the timeline path under a stock limit. no_cushion: $9,000 comes out in every crash (at most every 2 years)."""
    s0 = np.arange(N - years * 12 + 1)
    v, last = np.full(len(s0), float(start)), np.full(len(s0), -999)
    for m in range(years * 12):
        t, to = s0 + m, years - m / 12
        p = min(90 if to >= 20 else 60 + 1.5 * to, cap, 85) / 100
        v = v * (1 + p * ST[t] + (1 - p) * BD[t]) + 300
        if no_cushion:
            hit = BEAR[t] & (m - last >= 24)
            last = np.where(hit, m, last)
            v = v - np.where(hit, np.minimum(v, 9000), 0)
    return v


def purchase(years, rule):
    """$10,000 needed in `years`. "stuck": the old range picked once and never updated (what the app did). "steps": the old
    ranges if people came back to update them (75%, 50% from 7 years, 30% from 3). "countdown": 5 points less a year."""
    s0 = np.arange(N - years * 12 + 1)
    v = np.full(len(s0), 10000.)
    steps = lambda n: 75 if n >= 7 else 50 if n >= 3 else 30
    for m in range(years * 12):
        left = years - m // 12
        p = {"stuck": steps(years), "steps": steps(left), "countdown": 30 if left < 3 else min(85, 25 + 5 * left)}[rule] / 100
        v = v * (1 + p * ST[s0 + m] + (1 - p) * BD[s0 + m])
    return v


def show(name, v, base=None):
    print(f"  {name:28s} typical ${np.median(v):>9,.0f}   bad luck (1 in 10) ${np.percentile(v, 10):>9,.0f}"
          + ("" if base is None else f"   ahead in {np.mean(v > base):.0%} of start months"))


if __name__ == "__main__":
    print(f"{N} months")
    for y in (10, 20, 30):
        now = lump(y, "now")
        print(f"$10,000 at once, 85% stocks, {y} years")
        show("buy now", now)
        for d in (.1, .2):
            show(f"wait for a {d:.0%} drop", lump(y, "dip", d), now)
        for k in (6, 12):
            show(f"spread over {k} months", lump(y, "spread", k), now)
    for y in (20, 37):
        now = monthly(y)
        print(f"$300 a month, 85% stocks, {y} years")
        show("invest every month", now)
        for d in (.05, .1, .2):
            show(f"wait for {d:.0%} below the high", monthly(y, d), now)
    for y, s in ((37, 2000), (20, 20000), (15, 30000), (10, 50000)):
        for nc in (False, True):
            base = limit(y, 60, s, nc)
            print(f"{y} years to retirement, ${s:,} + $300 a month, " + ("NO cushion, $9,000 out in every crash" if nc else "with a cushion"))
            show("60% limit", base)
            show("75% limit", limit(y, 75, s, nc), base)
            show("no extra limit (85%)", limit(y, 100, s, nc), base)
    for y in (14, 10, 8, 5):
        print(f"$10,000 needed in {y} years")
        for k in ("stuck", "steps", "countdown"):
            v = purchase(y, k)
            show(k, v)
            print(f"{'':31s}really bad luck (1 in 100) ${np.percentile(v, 1):,.0f}")
