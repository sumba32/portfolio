"""Price accuracy: fresh prices, a second opinion from the exchange feed, and values kept current between checks."""
import json
import os
import sys
import tempfile
import types
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from portfolio_bot import brokers as B
from portfolio_bot import cloud_run as CR

NY = ZoneInfo("America/New_York")


def fake_yf(daily, minute):
    """A stand-in for yfinance: daily = {sym: [(date, close)]}, minute = {sym: [(utc datetime, price)]}."""
    def download(syms, period=None, interval=None, **k):
        src = minute if interval == "1m" else daily
        cols = {}
        for s in (syms if isinstance(syms, list) else [syms]):
            rows = src.get(s, [])
            cols[s] = pd.Series([v for _, v in rows], index=pd.DatetimeIndex([t for t, _ in rows]), dtype=float)
        df = pd.DataFrame(cols)
        frame = pd.concat({"Close": df}, axis=1)
        return frame if len(syms) > 1 else frame["Close"][syms[0]].to_frame("Close").pipe(lambda f: {"Close": f["Close"]})
    return types.SimpleNamespace(download=download)


def run_live(monkeypatch, minute_age, iex=None):
    now = datetime.now(timezone.utc)
    today = now.astimezone(NY).date()
    daily = {"VTI": [(pd.Timestamp(today - timedelta(days=1)), 340.0)], "BND": [(pd.Timestamp(today - timedelta(days=1)), 72.0)]}
    minute = {"VTI": [(now - timedelta(minutes=minute_age + 1), 341.0)], "BND": [(now - timedelta(minutes=minute_age + 1), 72.1)]}
    minute = {k: [(pd.Timestamp(t), v) for t, v in rows] for k, rows in minute.items()}
    monkeypatch.setitem(sys.modules, "yfinance", fake_yf(daily, minute))
    monkeypatch.setattr(B, "nyse_open", lambda now=None: True)
    monkeypatch.setattr(B, "_iex_snapshots", lambda syms: iex or {})
    return B.live_prices(["VTI", "BND"])


def iex_quote(bid, ask):
    return {"latestQuote": {"bp": bid, "ap": ask, "t": datetime.now(timezone.utc).isoformat()}}


def test_fresh_prices_that_agree_are_fine(monkeypatch):
    out, prev = run_live(monkeypatch, 2, {"VTI": iex_quote(340.95, 341.05)})
    assert out["VTI"] == 341.0 and prev["VTI"] == 340.0
    assert B.QUOTE_INFO["VTI"]["src"] == "yahoo 1-min" and B.QUOTE_INFO["VTI"]["check"] < 0.05
    assert B.price_problems(["VTI", "BND"]) == []


def test_sources_that_disagree_stop_trading(monkeypatch):
    run_live(monkeypatch, 2, {"VTI": iex_quote(330.0, 330.2)})
    probs = B.price_problems(["VTI"])
    assert probs and "apart" in probs[0]


def test_an_old_price_is_replaced_by_the_exchange_or_flagged(monkeypatch):
    out, _ = run_live(monkeypatch, 45, {"VTI": iex_quote(342.0, 342.1)})
    assert round(out["VTI"], 2) == 342.05 and B.QUOTE_INFO["VTI"]["src"] == "IEX"
    assert any("BND" in p and "minutes old" in p for p in B.price_problems(["VTI", "BND"]))


def test_last_session_and_mutual_fund_timing():
    assert B.last_session(datetime(2026, 12, 14, 9, 0, tzinfo=NY)).isoformat() == "2026-12-11"     # Monday morning -> Friday
    assert B.last_session(datetime(2026, 12, 15, 16, 30, tzinfo=NY)).isoformat() == "2026-12-15"
    assert B.prior_session(datetime(2026, 12, 28).date()).isoformat() == "2026-12-24"               # skips the holiday and weekend
    assert B.is_mutual_fund("FXAIX") and not B.is_mutual_fund("VTI")


def test_values_stay_current_between_checks(monkeypatch):
    d = tempfile.mkdtemp()
    os.makedirs(os.path.join(d, "logs", "portfolio", "client_a"))
    plan = {"made": "2026-12-15T07:20:00", "cash": 100.0, "equity": 1100.0, "orders": [{"symbol": "VTI"}], "status": "done",
            "holdings": [{"symbol": "VTI", "shares": 2, "price": 300.0, "value": 600.0}, {"symbol": "BND", "shares": 5, "price": 80.0, "value": 400.0}]}
    path = os.path.join(d, "logs", "portfolio", "client_a", "plan.json")
    json.dump(plan, open(path, "w"))
    monkeypatch.setattr(CR, "ROOT", d)
    monkeypatch.setattr(CR, "names", lambda: ["client_a"])

    def prices(syms):
        B.QUOTE_INFO.clear()
        B.QUOTE_INFO.update({"VTI": {"src": "yahoo 1-min", "problem": None}, "BND": {"src": "yahoo 1-min", "problem": "stale"}})
        return {"VTI": 310.0, "BND": 70.0}, {}
    noon = datetime(2026, 12, 15, 12, 0, tzinfo=NY)
    assert CR.reprice_plans(noon, prices) == 1
    p = json.load(open(path))
    assert p["holdings"][0]["value"] == 620.0 and p["holdings"][1]["value"] == 400.0      # a flagged price isn't used
    assert p["equity"] == 1120.0 and p["orders"] == [{"symbol": "VTI"}] and p["priced_at"].startswith("2026-12-15T12:00")
    assert CR.reprice_plans(noon + timedelta(minutes=5), prices) == 0                      # not again within 10 minutes
    night = datetime(2026, 12, 15, 17, 0, tzinfo=NY)
    assert CR.reprice_plans(night, prices) == 1                                            # once after the close
    assert CR.reprice_plans(night + timedelta(hours=1), prices) == 0                       # then done for the day
