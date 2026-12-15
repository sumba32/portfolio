"""Retirement paycheck: the client's setting reaches their bot, and the flexible (guardrails) paycheck behaves."""
import json
import os
from datetime import date

import pytest

from portfolio_bot import cloud_sync as CS
from portfolio_bot import portfolio_dashboard as PD
from portfolio_bot import extras as X

UID = "11111111-2222-3333-4444-555555555555"


def data(pc):
    return {"funded": {"amount": 500000}, "quiz": {"amount": 500000}, "plan": {"mix": {"stocks": 60, "US stocks": 40, "World stocks": 20, "Bonds": 40}},
            "settings": {"control": "auto", "paycheck": pc}}


@pytest.fixture
def template(tmp_path, monkeypatch):            # the real template lives in the database, not the repo
    os.makedirs(tmp_path / "profiles")
    tpl = {"name": "dad_practice", "mode": "sim", "glide": {"born": 1965}, "accounts": [{"name": "x"}], "rules": {},
           "classes": {"US stocks": {"target": 54, "funds": ["VTI"]}, "World stocks": {"target": 26, "funds": ["VXUS"]},
                       "Bonds": {"target": 20, "funds": ["BND"]}}, "transition": {"enabled": True}, "paycheck": {}}
    (tmp_path / "profiles" / "dad_practice.json").write_text(json.dumps(tpl))
    monkeypatch.setattr(PD, "HERE", str(tmp_path))
    monkeypatch.setattr(PD, "ROOT", str(tmp_path))


def test_the_app_setting_reaches_the_bot(template):          # it used to be switched off for every client
    p = CS.client_profile_from(UID, data({"on": True, "amount": 1800, "start": "2027-01", "flex": True}), None)
    assert p["paycheck"]["enabled"] is True and p["paycheck"]["amount"] == 1800 and p["paycheck"]["start"] == "2027-01-01" and p["paycheck"]["flexible"] is True
    off = CS.client_profile_from(UID, data({"on": False, "amount": 1800, "start": "2027-01"}), p)
    assert off["paycheck"]["enabled"] is False and off["paycheck"]["amount"] == 0
    bad = CS.client_profile_from(UID, data({"on": True, "amount": "lots", "start": "soon"}), None)
    assert bad["paycheck"]["enabled"] is False


def prof(amount=2000, flex=True):
    return {"paycheck": {"enabled": True, "amount": amount, "start": "2026-01-01", "flexible": flex}}


def test_fixed_paycheck_never_changes():
    st = {}
    assert X.paycheck_review(prof(flex=False), st, 500000, date(2027, 1, 5)) == (2000, None) and "flex" not in st


def test_flexible_cuts_after_a_fall_but_never_below_the_floor():
    st = {}
    X.paycheck_review(prof(), st, 600000, date(2026, 1, 5))                  # starts: 4% a year
    amt, note = X.paycheck_review(prof(), st, 400000, date(2027, 1, 5))      # fell a third: rate 6% > 4.8%
    assert amt == 1800 and "smaller" in note
    for y in range(2028, 2035):                                              # keeps falling
        amt, _ = X.paycheck_review(prof(), st, 200000, date(y, 1, 5))
    assert amt == 1600                                                       # 80% of $2,000, never lower


def test_flexible_raises_after_growth_only_if_the_year_was_good():
    st = {}
    X.paycheck_review(prof(), st, 600000, date(2026, 1, 5))
    amt, note = X.paycheck_review(prof(), st, 900000, date(2027, 1, 5))      # grew: rate 2.7% < 3.2%
    assert amt == 2200 and "bigger" in note
    same, _ = X.paycheck_review(prof(), st, 900000, date(2027, 6, 5))       # only once a year
    assert same == 2200


def test_changing_the_amount_starts_over():
    st = {}
    X.paycheck_review(prof(2000), st, 600000, date(2026, 1, 5))
    amt, note = X.paycheck_review(prof(2500), st, 300000, date(2027, 1, 5))
    assert amt == 2500 and note is None and st["flex"]["base"] == 2500
