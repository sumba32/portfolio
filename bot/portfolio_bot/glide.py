"""Age-based mix ("bond tent"), so nobody has to remember to change it.

Research basis (Kitces & Pfau, "Reducing Retirement Risk with a Rising Equity Glide Path", JFP 2014; Kitces
"bond tent"): hold the MOST bonds right around retirement, when a crash hurts most, then let stocks climb back up
over the first ~10 years of retirement so the money keeps growing. Dad's setting (61, retiring at 75, must last to 95):
80% stocks now -> 60% at 75 -> back to 80% by 85 -- the most robust of 165 mixes tested on every real 34-year window
since 1871, 6,000 bootstrap futures, and 2000-2026 data (see logs/portfolio/glide_tournament.txt).

Profile:  "glide": {"born": 1965, "retire_age": 75, "stocks_now": 80, "stocks_at_retire": 60,
                    "stocks_after": 80, "years_after": 10, "start": "2026-12-10", "world_share": 0.33}
General schedule for any age: {"stocks_now": 90, "stocks_at_retire": 60, "stocks_after": 80, "ramp_years": 20}
= 90% stocks until 20 years before retiring, down to 60% at retirement, back to 80% over the next 10 years.
(At 14 years out that gives ~81% stocks -- matching the 80% the tournament picked for Dad.)
Groups: the class with "bond" in its name gets the bond part; "world"/"intl" gets world_share of stocks; the rest US.
"""
import copy
from datetime import date


def stocks_pct(g, today):
    start = date.fromisoformat(g.get("start", f"{g.get('start_year', today.year)}-12-10"))
    retire = date(g["born"] + g["retire_age"], 7, 1)          # birthday unknown: mid-year
    now, at_r = g["stocks_now"], g["stocks_at_retire"]
    ramp = g.get("ramp_years")                                  # optional: hold stocks_now until N years before retiring
    if ramp:
        rs = date(retire.year - int(ramp), retire.month, retire.day)
        if today < retire:
            if today <= rs:
                return float(now)
            return now + (at_r - now) * (today - rs).days / max((retire - rs).days, 1)
    elif today <= start:
        return float(now)
    elif today < retire:
        return now + (at_r - now) * (today - start).days / max((retire - start).days, 1)
    yrs = (today - retire).days / 365.25
    return at_r + (g.get("stocks_after", at_r) - at_r) * min(1.0, yrs / max(g.get("years_after", 10), 1e-9))


def targets(prof, today=None):
    g = prof.get("glide")
    if not g:
        return None
    s = stocks_pct(g, today or date.today())
    world = g.get("world_share", 0.33)
    out = {}
    for c in prof["classes"]:
        lc = c.lower()
        if "bond" in lc:
            out[c] = 100 - s
        elif "world" in lc or "intl" in lc or "international" in lc:
            out[c] = s * world
        else:
            out[c] = s * (1 - world)
    out = {c: round(v, 1) for c, v in out.items()}
    fix = round(100 - sum(out.values()), 1)          # rounding remainder goes to the biggest group
    big = max(out, key=out.get)
    out[big] = round(out[big] + fix, 1)
    return out


def apply(prof, today=None):
    """Copy of the profile with this year's glide targets filled in (no-op without "glide")."""
    t = targets(prof, today)
    if not t:
        return prof
    p = copy.deepcopy(prof)
    for c, v in t.items():
        p["classes"][c]["target"] = v
    g = prof["glide"]
    s = stocks_pct(g, today or date.today())
    p["_glide_note"] = (f"Age-based mix (bond tent): {g['stocks_now']}% stocks now -> {g['stocks_at_retire']}% at "
                        f"{g['retire_age']} -> back up to {g.get('stocks_after', g['stocks_at_retire'])}% over the next "
                        f"{g.get('years_after', 10)} years. Today: {s:.0f}% stocks. Changes a little each day; "
                        f"the 10-point band means it mostly happens through new cash and dividends, not extra selling.")
    return p
