"""Strategy Lab: the trend rule moves a stock group into bonds only on completed months, and the lab accounts are made once."""
import json
import os
from datetime import date

from portfolio_bot import lab as L


def test_signal_uses_completed_months_and_delay():
    up = [float(i) for i in range(1, 13)]                  # rising: above its average
    down = list(reversed(up))
    assert L.trend_signal(up) is True and L.trend_signal(down) is False
    assert L.trend_signal(up[:5]) is None                  # not enough history
    assert L.trend_signal(up[:-1] + [1.0], delay=2) is True   # delay 2 ignores the latest month


def test_apply_trend_moves_only_the_falling_group():
    prof = {"trend": {"months": 10, "delay": 1}, "classes": {
        "US stocks": {"target": 60, "funds": ["VTI"]}, "World stocks": {"target": 30, "funds": ["VXUS"]}, "Bonds": {"target": 10, "funds": ["BND"]}}}
    closes = {"VTI": [float(i) for i in range(1, 13)], "VXUS": [float(i) for i in range(12, 0, -1)]}
    out, notes = L.apply_trend(prof, closes_fn=lambda s, t: closes[s])
    assert {c: v["target"] for c, v in out["classes"].items()} == {"US stocks": 60, "World stocks": 0, "Bonds": 40}
    assert prof["classes"]["World stocks"]["target"] == 30            # the saved profile isn't changed
    assert any("VXUS is below its 10-month average" in n for n in notes)
    same, none = L.apply_trend(dict(prof, trend=None), closes_fn=lambda s, t: [])
    assert none == [] and same["classes"]["World stocks"]["target"] == 30


def test_lab_accounts_are_made_once(tmp_path, monkeypatch):
    from portfolio_bot import cloud_sync as CS, portfolio_dashboard as PD
    os.makedirs(tmp_path / "profiles")
    tpl = {"name": "dad_practice", "mode": "sim", "rules": {}, "classes": {}, "transition": {"enabled": True}, "paycheck": {}}
    (tmp_path / "profiles" / "dad_practice.json").write_text(json.dumps(tpl))
    monkeypatch.setattr(PD, "HERE", str(tmp_path)); monkeypatch.setattr(PD, "ROOT", str(tmp_path))
    monkeypatch.setattr(PD, "save_profile", lambda n, p: (tmp_path / "profiles" / (n + ".json")).write_text(json.dumps(p)))
    assert CS.make_lab() == len(CS.LAB) == 7 and CS.make_lab() == 0
    t = json.loads((tmp_path / "profiles" / "test_lab_trend.json").read_text())
    v = json.loads((tmp_path / "profiles" / "test_lab_value.json").read_text())
    sp = json.loads((tmp_path / "profiles" / "test_lab_sp500.json").read_text())
    assert sp["classes"] == {"US stocks": {"target": 100, "funds": ["SPYM", "IVV"]}} and "trend" not in sp
    assert t["trend"]["months"] == 10 and t["sim_start_cash"] == 100000 and t["test"] and t["account_type"] == "ira"
    assert sum(c["target"] for c in v["classes"].values()) == 100 and v["classes"]["US small value"]["funds"][0] == "AVUV"
    for key, *_ in CS.LAB:
        q = json.loads((tmp_path / "profiles" / ("test_lab_" + key + ".json")).read_text())
        assert sum(c["target"] for c in q["classes"].values()) == 100, key
        assert q["limits"]["max_sell_pct_per_day"] == 100
    old = json.loads((tmp_path / "profiles" / "test_lab_control.json").read_text())      # a lab account from before
    old["limits"] = {"max_sell_pct_per_day": 35, "max_order_pct": 60}
    (tmp_path / "profiles" / "test_lab_control.json").write_text(json.dumps(old))
    assert CS.make_lab() == 0
    assert json.loads((tmp_path / "profiles" / "test_lab_control.json").read_text())["limits"]["max_order_pct"] == 100


def test_dual_momentum_picks_the_leader_or_waits_in_bonds():
    prof = {"trend": {"kind": "dual_momentum", "months": 12}, "classes": {
        "US stocks": {"target": 60, "funds": ["VTI"]}, "World stocks": {"target": 30, "funds": ["VXUS"]}, "Bonds": {"target": 10, "funds": ["BND"]}}}
    line = lambda a, b: [a + (b - a) * i / 12 for i in range(13)]
    tg = lambda out: {c: v["target"] for c, v in out["classes"].items()}
    up = {"VTI": line(100, 110), "VXUS": line(100, 125), "BIL": line(100, 104)}
    out, notes = L.apply_trend(prof, closes_fn=lambda s, t: up[s])
    assert tg(out) == {"US stocks": 0, "World stocks": 90, "Bonds": 10} and "World stocks gained most" in notes[0]
    down = {"VTI": line(100, 102), "VXUS": line(100, 95), "BIL": line(100, 104)}
    out, notes = L.apply_trend(prof, closes_fn=lambda s, t: down[s])
    assert tg(out) == {"US stocks": 0, "World stocks": 0, "Bonds": 100} and "beat cash" in notes[0]
    out, notes = L.apply_trend(prof, closes_fn=lambda s, t: [1.0, 2.0])
    assert tg(out) == {"US stocks": 60, "World stocks": 30, "Bonds": 10} and "not enough" in notes[0]
    assert prof["classes"]["World stocks"]["target"] == 30
