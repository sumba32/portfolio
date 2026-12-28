"""Four quiet failures that could cost a client (#496)."""
import json
import os
import sys
import types
from datetime import date, datetime, timedelta

import pandas as pd
import pytest

from portfolio_bot import brokers as B
from portfolio_bot import cloud_run as CR
from portfolio_bot import cloud_sync as CS
from portfolio_bot import portfolio_dashboard as PD
from portfolio_bot import run_portfolio as R
from portfolio_bot.test_no_doubles import acct  # noqa: F401  (the throwaway account)

TEMPLATE = {"classes": {"US stocks": {"funds": ["VTI"]}, "World stocks": {"funds": ["VXUS"]}, "Bonds": {"funds": ["BND"]}}, "rules": {}}
GOOD = {"plan": {"mix": {"US stocks": 60, "World stocks": 30, "Bonds": 10}}, "funded": {"amount": 5000}, "settings": {"paused": True}, "quiz": {}}


@pytest.mark.parametrize("bad", [dict(GOOD, quiz={"drop": []}), dict(GOOD, settings="x"),
                                 dict(GOOD, plan={"mix": {"US stocks": "inf", "World stocks": 0, "Bonds": 0}})])
def test_one_clients_broken_data_does_not_stop_the_rest(bad, monkeypatch, tmp_path):
    os.makedirs(tmp_path / "profiles")
    json.dump(TEMPLATE, open(tmp_path / "profiles" / (CS.TEMPLATE + ".json"), "w"))
    monkeypatch.setattr(PD, "HERE", str(tmp_path))
    monkeypatch.setattr(CS, "client_profiles", lambda: [])
    saved = {}
    monkeypatch.setattr(PD, "save_profile", lambda n, p: saved.update({n: p}))

    class Cloud:
        def _req(self, *a, **k):
            return 200, [{"user_id": "aaaaaaaaaaaa0001", "data": bad}, {"user_id": "bbbbbbbbbbbb0002", "data": GOOD}]
    said = []
    assert CS.sync_clients(Cloud(), log=said.append) == 1
    assert list(saved) == ["client_bbbbbbbbbbbb"] and saved["client_bbbbbbbbbbbb"]["paused"] is True
    assert CS.SKIPPED == ["client_aaaaaaaaaaaa"] and "couldn't read" in said[0]
    monkeypatch.setattr(CS, "SKIPPED", [])


def test_owners_hear_about_broken_data_once_a_day(monkeypatch):
    said, meta, ping = [], {}, lambda t, b: said.append(t)
    mon, tue = datetime(2027, 1, 4, 9), datetime(2027, 1, 5, 9)
    monkeypatch.setattr(CS, "SKIPPED", [])
    assert CR.data_problems(meta, mon, ping) is None and said == []
    monkeypatch.setattr(CS, "SKIPPED", ["client_x"])
    for day in (mon, mon, tue):
        assert "can't read" in CR.data_problems(meta, day, ping)
    assert len(said) == 2


@pytest.mark.parametrize("raises", [True, False])     # Yahoo's library usually hides the error and gives back an empty list
def test_a_dividend_is_still_paid_after_yahoo_was_down(raises, monkeypatch, tmp_path):
    day, down = date(2027, 3, 2), [True]

    class Ticker:
        def __init__(self, s):
            self.s = s

        @property
        def dividends(self):
            if down[0] and raises:
                raise RuntimeError("Too Many Requests")
            return pd.Series([], dtype=float) if down[0] or self.s == "BRK-B" else pd.Series([1.0], index=pd.to_datetime([day.isoformat()]))
    monkeypatch.setitem(sys.modules, "yfinance", types.SimpleNamespace(Ticker=Ticker))
    path = tmp_path / "a.json"
    json.dump({"cash": 0, "positions": {"BND": 100, "BRK-B": 3}, "div_checked": "2027-03-01"}, open(path, "w"))
    pay = lambda d: B.SimBroker(str(path)).credit_dividends(d)   # noqa: E731
    assert pay(day) == [] and pay(day + timedelta(days=1)) == []            # down for two days
    down[0] = False
    assert pay(day + timedelta(days=2)) == [("BND", "2027-03-02", 100.0)]
    assert pay(day + timedelta(days=3)) == []                               # and only once
    assert B.SimBroker(str(path)).account()[0] == 100


def test_days_on_pause_are_not_missed_checks(acct, monkeypatch):  # noqa: F811
    prof = R.load_profile("zz_test")
    R.check(prof, acct)
    st = acct.load_state()
    st["last_run"] = (date.today() - timedelta(days=10)).isoformat()
    acct.save_state(st)
    said = []
    monkeypatch.setattr(R, "alert", lambda t, m="": said.append(t))
    R.check(dict(prof, paused=True), acct)
    R.check(prof, acct)
    assert not [t for t in said if "missed" in t]
    st = acct.load_state()
    st["last_run"] = (date.today() - timedelta(days=10)).isoformat()
    st.pop("paused_on")
    acct.save_state(st)
    R.check(prof, acct)
    assert [t for t in said if "missed" in t]                               # a real gap still says so


def test_one_accounts_files_are_saved_together():
    files = {f"logs/portfolio/client_{i:02d}/{f}": "x" for i in range(9) for f in ("bot.log", "sim_account.json", "state.json", "trades.csv", "nav.csv")}
    files.update({f"portfolio_bot/profiles/client_{i:02d}.json": "{}" for i in range(9)})
    sent = []

    class Cloud(CS.Cloud):
        def __init__(self):
            pass

        def _req(self, method, path, body=None, prefer=None):
            sent.append([r["path"] for r in body])
            return 201, None
    assert Cloud().put_files(files) == len(files) and sorted(sum(sent, [])) == sorted(files)
    assert len(sent) == 2 and all(len(b) <= 40 for b in sent)
    for i in range(9):
        assert sum(any(f"client_{i:02d}" in p for p in b) for b in sent) == 1
