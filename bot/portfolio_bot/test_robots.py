"""Robot testers and the monthly report card (#232)."""
import csv
import json
import os
import tempfile
from datetime import date, datetime

from portfolio_bot import robots as RB, report_card as RC


def test_every_robot_has_a_valid_mix_and_life():
    assert len(RB.ROBOTS) == 20 and len({r[0] for r in RB.ROBOTS}) == 20
    for key, label, cash, us, world, bonds, ctl, life, pay, share in RB.ROBOTS:
        assert us + world + bonds == 100, key
        assert ctl in ("auto", "approve", "suggest") and life in ("gig", "tips", "salary", "seasonal", "invoices", "retiree", "none")
        assert cash >= 0 and 0 <= share <= 1


def test_same_day_same_choices_and_paydays_match_the_job():
    d = date(2026, 12, 14)                                    # a Monday
    assert RB.plan_today("test_robot_rideshare_driver", d) == RB.plan_today("test_robot_rideshare_driver", d)
    assert RB.pay_today("test_robot_rideshare_driver", d) > 0
    assert RB.pay_today("test_robot_rideshare_driver", date(2026, 12, 15)) == 0       # gig pays Mondays only
    assert RB.pay_today("test_robot_nurse_shifts", date(2026, 12, 15)) == 2600
    assert RB.pay_today("test_robot_teacher_summer", date(2026, 7, 15)) == 0
    assert RB.pay_today("test_robot_windfall", d) == 0
    assert ("add_cash", -2000.0, "monthly retirement paycheck") in RB.plan_today("test_robot_retiree_paycheck", date(2027, 1, 1))
    assert RB.plan_today("client_abc", d) == [] and RB.plan_today("test_young_saver", d) == []


def test_nervous_robot_pauses_after_a_drop_then_resumes():
    days = [date(2026, 12, n) for n in range(1, 31)]
    assert any(a[0] == "pause" for x in days for a in RB.plan_today("test_robot_panic_seller", x, drop=0.10))
    assert not any(a[0] == "pause" for x in days for a in RB.plan_today("test_robot_panic_seller", x, drop=0.02))
    with tempfile.TemporaryDirectory() as d:
        calls = []
        apply = lambda n, a, v: (calls.append(a) or True, "ok")
        os.makedirs(d, exist_ok=True)
        json.dump({"day": "2026-12-01", "resume_on": "2026-12-03"}, open(os.path.join(d, "robot.json"), "w"))
        RB.live("test_robot_panic_seller", d, date(2026, 12, 3), apply)
        assert calls and calls[0] == "resume"


def test_live_runs_once_a_day_and_logs_everything():
    with tempfile.TemporaryDirectory() as d:
        calls = []
        apply = lambda n, a, v: (calls.append((a, v)) or True, "done")
        day = date(2026, 12, 15)                              # nurse payday
        assert RB.live("test_robot_nurse_shifts", d, day, apply) >= 1
        n = len(calls)
        assert RB.live("test_robot_nurse_shifts", d, day, apply) == 0 and len(calls) == n, "a rerun the same day does nothing"
        rows = list(csv.DictReader(open(os.path.join(d, "robot.csv"))))
        assert rows[0]["action"] == "add_cash" and float(rows[0]["amount"]) == round(2600 * 0.12, 2)
        assert RB.live("client_x", d, day, apply) == 0


def _write(path, header, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)


def test_report_card_catches_a_trade_without_an_ok():
    with tempfile.TemporaryDirectory() as root:
        prof_dir, logs = os.path.join(root, "profiles"), os.path.join(root, "logs")
        os.makedirs(prof_dir)
        prof = {"client_label": "Robot: Nurse", "control": "approve", "rules": {"band_pct": 5},
                "classes": {"US stocks": {"target": 50}, "World stocks": {"target": 25}, "Bonds": {"target": 25}}}
        json.dump(prof, open(os.path.join(prof_dir, "test_robot_nurse_shifts.json"), "w"))
        d = os.path.join(logs, "test_robot_nurse_shifts"); os.makedirs(d)
        snaps = [[f"2026-12-{n:02d}", 10000, 0, 5000, 2500, 2500] for n in range(1, 11)]
        _write(os.path.join(d, "snapshots.csv"), ["date", "equity", "cash", "US stocks", "World stocks", "Bonds"], snaps)
        _write(os.path.join(d, "trades.csv"), ["time", "side", "symbol", "shares", "price", "dollars", "est_tax", "reason"],
               [["2026-12-03T07:30:00", "buy", "VTI", 1, 300, 300, 0, "x"], ["2026-12-04T07:30:00", "buy", "BND", 1, 70, 70, 0, "x"]])
        _write(os.path.join(d, "decisions.csv"), ["date", "choice", "trades", "dollars"], [["2026-12-03", "approved", 1, 300]])
        _write(os.path.join(d, "twin.csv"), ["date", "twin"], [["2026-12-10", 10100]])
        card = RC.build(now=datetime(2026, 12, 15, 10), month="2026-12", profiles_dir=prof_dir, logs_dir=logs)
        a = card["accounts"][0]
        assert a["on_plan"] == 1.0 and a["trades"] == 2 and a["unapproved_trade_days"] == ["2026-12-04"]
        assert "traded without an OK on 2026-12-04" in card["text"] and "1 of 1 account(s) to look at" in card["title"]
        assert abs(a["twin_gap"] - (10000 / 10100 - 1)) < 1e-9


def test_monthly_card_once_per_month():
    class Cloud:
        alerts = []
        def add_alert(self, *a): self.alerts.append(a)
    meta, pings = {"report_month": "2026-11"}, []
    assert RC.monthly(Cloud(), meta, datetime(2026, 12, 2, 10), lambda t, b: pings.append(t)) is None    # November already done
    assert RC.monthly(Cloud(), {}, datetime(2026, 12, 2, 8), lambda t, b: pings.append(t)) is None       # before 9 AM
