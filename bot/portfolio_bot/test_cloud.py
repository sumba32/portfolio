"""Tests for running in the cloud: the saved-files sync can't write outside the bot's own folders,
and app commands keep their limits."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from portfolio_bot import cloud_sync as CS  # noqa: E402
from portfolio_bot import cloud_run as CR  # noqa: E402


class HistoricalCashWarning(unittest.TestCase):
    def test_only_empty_practice_plans_from_before_the_fix(self):
        from portfolio_bot.portfolio_dashboard import display_plan
        warning = "Buys would need more cash than the account has (no borrowing allowed)."
        plan = dict(status="blocked", orders=[], mode="sim", cash=9.99, date="2026-12-18", blocked=[warning])
        view = display_plan(plan)
        self.assertEqual(view["status"], "nothing to do")
        self.assertEqual(view["blocked"], [])
        self.assertEqual(view["previous_check"]["blocked"], [warning])
        self.assertEqual(plan["status"], "blocked")
        self.assertEqual(plan["blocked"], [warning])
        for change in [dict(orders=[{"side":"buy"}]), dict(orders=None), dict(blocked=[warning, "other"]),
                       dict(cash=-0.01), dict(cash=None), dict(cash=float("nan")), dict(mode="live"),
                       dict(status="pending approval"), dict(date="2026-12-19"), dict(date="unknown")]:
            original = dict(plan, **change)
            self.assertIs(display_plan(original), original)


class SafePaths(unittest.TestCase):
    def test_only_bot_files(self):
        ok = ["logs/portfolio/dad_practice/state.json", "logs/portfolio/market_history.csv",
              "portfolio_bot/profiles/client_abc123.json"]
        bad = ["../x", "logs/portfolio/a/../../b", "portfolio_bot/engine.py", "portfolio_bot/profiles/x.py",
               ".github/workflows/bots.yml", "logs/portfolio/a/b/c.json", "/etc/passwd", "logs/portfolio/a/state.json.tmp",
               "portfolio_bot/STOP"]
        for p in ok:
            self.assertTrue(CS.safe_path(p), p)
        for p in bad:
            self.assertFalse(CS.safe_path(p), p)

    def test_write_ignores_unsafe(self):
        root = tempfile.mkdtemp()
        try:
            n = CS.write_files({"logs/portfolio/x/state.json": "{}", "../escape.txt": "no",
                                "portfolio_bot/run_portfolio.py": "no"}, root)
            self.assertEqual(n, 1)
            self.assertFalse(os.path.exists(os.path.join(os.path.dirname(root), "escape.txt")))
            self.assertFalse(os.path.exists(os.path.join(root, "portfolio_bot", "run_portfolio.py")))
        finally:
            shutil.rmtree(root)

    def test_local_files_skip_locks_and_trim_log(self):
        root = tempfile.mkdtemp()
        try:
            d = os.path.join(root, "logs", "portfolio", "p1")
            os.makedirs(d)
            os.makedirs(os.path.join(root, "portfolio_bot", "profiles"))
            open(os.path.join(root, "portfolio_bot", "profiles", "p1.json"), "w").write("{}")
            for f in ("bot.lock", "heartbeat.txt", "state.json"):
                open(os.path.join(d, f), "w").write("x")
            open(os.path.join(d, "bot.log"), "w").write("\n".join(str(i) for i in range(1000)))
            files = CS.local_files(["p1"], root)
            self.assertIn("logs/portfolio/p1/state.json", files)
            self.assertNotIn("logs/portfolio/p1/bot.lock", files)
            self.assertNotIn("logs/portfolio/p1/heartbeat.txt", files)
            self.assertEqual(len(files["logs/portfolio/p1/bot.log"].splitlines()), CS.LOG_KEEP)
            fp = CS.fingerprint(files)
            files["logs/portfolio/p1/state.json"] = "y"
            self.assertEqual(list(CS.changed(fp, files)), ["logs/portfolio/p1/state.json"])
        finally:
            shutil.rmtree(root)


class AlertLevels(unittest.TestCase):
    def test_levels(self):
        self.assertEqual(CR.level_of("Portfolio x: order failed"), "error")
        self.assertEqual(CR.level_of("Portfolio x: needs a look"), "warn")
        self.assertEqual(CR.level_of("Portfolio x: traded"), "good")
        self.assertEqual(CR.level_of("Portfolio x: plan ready"), "info")


class Commands(unittest.TestCase):
    def test_unknown_and_limits(self):
        self.assertEqual(CS.apply_command("x", "delete_everything")[0], False)
        self.assertEqual(CS.apply_command("nope", "add_cash", "100")[0], False)

    def test_stop_in_cloud_uses_switch(self):
        class C:
            v = None

            def set_setting(self, k, v):
                C.v = (k, v)
                return True
        ok, msg = CS.apply_command("", "stop", None, cloud=C())
        self.assertTrue(ok)
        self.assertEqual(C.v, ("trading_paused", True))
        self.assertFalse(os.path.exists(os.path.join(CS.PD.HERE, "STOP")))


if __name__ == "__main__":
    unittest.main()


class PretendClientsAnswer(unittest.TestCase):
    """Test clients approve or decline waiting trades by themselves, like people would."""
    def plan(self, made, orders=None, status="pending approval", day="2026-12-14"):
        return {"status": status, "date": day, "made": made, "orders": orders or [{"side": "buy", "symbol": "VTI"}]}

    def test_waits_before_answering(self):
        from datetime import datetime
        from portfolio_bot import cloud_sync as CS
        now = datetime(2026, 12, 14, 7, 30)
        self.assertIsNone(CS.test_client_answer("test_steady_midcareer", self.plan("2026-12-14T07:20:00"), now))

    def test_answers_and_stays_consistent(self):
        from datetime import datetime
        from portfolio_bot import cloud_sync as CS
        now = datetime(2026, 12, 14, 8, 0)
        a = CS.test_client_answer("test_steady_midcareer", self.plan("2026-12-14T07:20:00"), now)
        self.assertIn(a, ("approve", "reject", None))
        self.assertEqual(a, CS.test_client_answer("test_steady_midcareer", self.plan("2026-12-14T07:20:00"), now))

    def test_never_touches_real_clients_or_finished_plans(self):
        from datetime import datetime
        from portfolio_bot import cloud_sync as CS
        now = datetime(2026, 12, 14, 9, 0)
        self.assertIsNone(CS.test_client_answer("client_abcdef123456", self.plan("2026-12-14T07:20:00"), now))
        self.assertIsNone(CS.test_client_answer("test_steady_midcareer", self.plan("2026-12-14T07:20:00", status="approved"), now))

    def test_mix_of_answers_across_days(self):
        from datetime import datetime, timedelta
        from portfolio_bot import cloud_sync as CS
        got = []
        for i in range(60):
            d = (datetime(2027, 1, 1) + timedelta(days=i)).date().isoformat()
            got.append(CS.test_client_answer("test_nervous_beginner", self.plan(d + "T07:20:00", day=d), datetime.fromisoformat(d + "T09:00:00")))
        self.assertIn("approve", got)
        self.assertIn("reject", got)


class EmailRecord(unittest.TestCase):
    """Admin -> Emails: every client email the bot tries is recorded, with the error when it fails."""
    def test_sent_and_failed_emails_are_logged(self):
        from datetime import datetime
        from portfolio_bot import cloud_run as CR

        class Cloud:
            def __init__(self):
                self.logged = []
            def contacts(self):
                return {"u1": {"email": "a@x.com", "name": "Ann", "settings": {}}, "u2": {"email": "b@x.com", "name": "Bo", "settings": {}}}
            def log_email(self, *a):
                self.logged.append(a)

        class Mailer:
            last_error = ""
            def send(self, to, *a, **k):
                self.last_error = "" if to == "a@x.com" else "535 Username and Password not accepted"
                return to == "a@x.com"

        now = datetime(2026, 12, 14, 8, 0)
        last = "2026-11"
        meta = {"statements": {n: last for n in CR.names()}}       # statements already sent: only alerts this time
        cloud = Cloud()
        alerts = [("client_a", "info", "Traded", "Bought VTI", "u1"), ("client_b", "info", "Traded", "Bought VTI", "u2")]
        sent = CR.send_emails(cloud, Mailer(), alerts, meta, now)
        self.assertEqual(sent, 1)
        self.assertEqual([(l[0], l[1], l[4]) for l in cloud.logged], [("u1", "a@x.com", True), ("u2", "b@x.com", False)])
        self.assertIn("535", cloud.logged[1][5])


class DepositCheck(unittest.TestCase):
    """#281: one more look on weekdays after 11:45 for money that came in after the morning check."""
    def setUp(self):
        import json as J
        self.J = J
        self.d = tempfile.mkdtemp()
        self.state = {"last_run": "2026-12-16", "deposits": 10600.0, "deposits_at_check": 10000.0}
        test = self

        class Store:
            plan_path = os.path.join(test.d, "plan.json")
            def load_state(self_): return dict(test.state)
        self.store = Store()
        self.prof = {"rules": {"min_trade": 25}}

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def at(self, s):
        from datetime import datetime
        return datetime.fromisoformat(s)

    def test_timing(self):
        due = lambda t: CR.deposit_due(self.prof, self.store, self.at(t))
        self.assertEqual(due("2026-12-16T11:30"), 0)               # before 11:45
        self.assertEqual(due("2026-12-16T11:50"), 600)             # Wednesday after 11:45: $600 came in after the morning
        self.assertEqual(due("2026-12-19T12:00"), 0)               # Saturday
        self.state["deposit_check"] = "2026-12-16"
        self.assertEqual(due("2026-12-16T12:30"), 0)               # at most once a day (a repeated run does nothing)
        del self.state["deposit_check"]; self.state["last_run"] = "2026-12-15"
        self.assertEqual(due("2026-12-16T12:00"), 0)               # the morning check hasn't run yet: it will take the money
        self.state["last_run"] = "2026-12-16"; self.state["deposits"] = 10010.0
        self.assertEqual(due("2026-12-16T12:00"), 0)               # less than one minimum trade
        self.state = {"last_run": "2026-12-16", "deposits": 10600.0}
        self.assertEqual(due("2026-12-16T12:00"), 0)               # the first day after this went live: no baseline yet

    def test_never_replaces_a_plan_waiting_for_an_ok(self):
        self.J.dump({"status": "pending approval", "date": "2026-12-16"}, open(self.store.plan_path, "w"))
        self.assertTrue(CR.plan_waiting(self.store, "2026-12-16"))
        self.assertFalse(CR.plan_waiting(self.store, "2026-12-17"))
        self.J.dump({"status": "done", "date": "2026-12-16"}, open(self.store.plan_path, "w"))
        self.assertFalse(CR.plan_waiting(self.store, "2026-12-16"))

