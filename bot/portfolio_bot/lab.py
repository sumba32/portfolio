"""Strategy Lab (admins only, practice money): ideas that might earn more or lose less, tested side by side with
live prices before anything reaches a client. Nothing here is offered to clients.

The trend rule (research: bot/research/rebalance_test.py and the Dec 15 notes in docs/STRATEGY_LAB.md):
each stock group follows its main fund's month-end price. While that price is below its average of the last
`months` month-ends, the group's target moves into Bonds; when it's back above, the target comes back. Decided
on completed months only (never the month in progress), so it can't peek at the future.
"""
from datetime import date


def month_closes(symbol, today=None):
    """Completed month-end closes (dividends included), oldest first. [] if prices can't be fetched."""
    try:
        import yfinance as yf
        d = yf.download(symbol, period="3y", interval="1mo", auto_adjust=True, progress=False, threads=False)["Close"]
        col = (d[symbol] if hasattr(d, "columns") and symbol in d.columns else d).dropna()
    except Exception:
        return []
    this_month = (today or date.today()).replace(day=1)
    return [float(v) for ts, v in col.items() if ts.date() < this_month]      # drop the month still in progress


def trend_signal(closes, months=10, delay=1):
    """True = above its average (hold stocks), False = below (hold bonds), None = not enough history."""
    end = len(closes) - (delay - 1)
    if end < months:
        return None
    window = closes[end - months:end]
    return window[-1] >= sum(window) / months


def apply_trend(profile, closes_fn=month_closes, today=None):
    """-> (profile with adjusted targets, notes). Profiles without "trend" come back unchanged."""
    rule = profile.get("trend")
    if not rule:
        return profile, []
    months, delay = int(rule.get("months", 10)), int(rule.get("delay", 1))
    safe = rule.get("into", "Bonds")
    classes = {c: dict(spec) for c, spec in profile["classes"].items()}
    if safe not in classes:
        return profile, [f"Trend rule: no '{safe}' group to move into, so it's off."]
    notes, moved = [], 0.0
    for c, spec in classes.items():
        if c == safe or not spec.get("funds"):
            continue
        sig = trend_signal(closes_fn(spec["funds"][0], today), months, delay)
        if sig is None:
            notes.append(f"Trend rule: not enough price history for {spec['funds'][0]}, so {c} stays as planned.")
        elif not sig:
            moved += spec["target"]
            notes.append(f"Trend rule: {spec['funds'][0]} is below its {months}-month average, so {c} ({spec['target']:g}%) waits in {safe}.")
            spec["target"] = 0
    if moved:
        classes[safe]["target"] = classes[safe]["target"] + moved
    return dict(profile, classes=classes), notes
