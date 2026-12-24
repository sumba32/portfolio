import csv
import json
import os
import shutil
import sys
import tempfile
import unittest
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from portfolio_bot import engine as E
from portfolio_bot import extras as X


def write_csv(path, header, rows):
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)


class Extras(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)

    def test_missed_market_days_skip_weekends_and_holidays(self):
        # Wed Dec 23 2026 -> Tue Dec 29: Thu 24, (Fri 25 holiday), Mon 28 missed
        self.assertEqual(X.missed_market_days("2026-12-23", date(2026, 12, 29)), [date(2026, 12, 24), date(2026, 12, 28)])
        self.assertEqual(X.missed_market_days("2026-12-11", date(2026, 12, 14)), [])     # weekend only
        self.assertEqual(X.missed_market_days(None, date(2026, 12, 14)), [])

    def test_realized_rows_split_by_lot_and_term(self):
        lots = [E.Lot("VTI", 10, 100.0, date(2024, 1, 2)), E.Lot("VTI", 10, 150.0, date(2026, 6, 1))]
        rows = X.realized_rows(lots, "VTI", 15, 120.0, date(2026, 12, 10))
        self.assertEqual([(r["shares"], r["term"], r["gain"]) for r in rows], [(10, "long", 200.0), (5, "short", -150.0)])

    def test_tax_report_totals_and_wash_sale_flag(self):
        write_csv(os.path.join(self.d, "realized.csv"), X.REALIZED_COLS, [
            ["2026-03-01", "VTI", 10, "2024-01-02", 1200, 1000, 200, "long"],
            ["2026-04-01", "VXUS", 10, "2026-02-01", 500, 600, -100, "short"],
            ["2025-04-01", "VXUS", 1, "2025-02-01", 50, 60, -10, "short"]])
        write_csv(os.path.join(self.d, "trades.csv"), ["time", "side", "symbol", "shares", "price", "dollars", "est_tax", "reason"], [
            ["2026-04-15T07:20:00", "buy", "VXUS", 10, 50, 500, 0, "x"]])
        write_csv(os.path.join(self.d, "dividends.csv"), ["date", "symbol", "amount"], [["2026-06-20", "VTI", 42.5]])
        r = X.tax_report(self.d, 2026)
        self.assertEqual((r["sales"], r["net_long"], r["net_short"], r["net"], r["dividends"]), (2, 200, -100, 100, 42.5))
        self.assertEqual(len(r["possible_wash_sales"]), 1)
        self.assertIn("Long-term net,200", X.tax_report_csv(r))

    def test_weekly_summary(self):
        write_csv(os.path.join(self.d, "snapshots.csv"), ["date", "equity", "cash", "deposits", "spy"], [
            ["2026-12-04", 50000, 0, 50000, 700], ["2026-12-11", 51000, 0, 50000, 707]])
        write_csv(os.path.join(self.d, "trades.csv"), ["time", "side", "symbol", "shares", "price", "dollars", "est_tax", "reason"], [
            ["2026-12-10T07:20:00", "sell", "BND", 1, 70, 7600, 8, "x"]])
        title, msg = X.weekly_summary(self.d, {"name": "t"}, {"deposits": 50000})
        self.assertIn("+$1,000", msg); self.assertIn("+2.0% this week", msg); self.assertIn("S&P 500 +1.0%", msg)
        self.assertIn("sell BND $7,600", msg)

    def test_weekly_summary_says_when_trades_wait(self):
        # The plan's real status words are "pending approval" and "suggestion (you make the trades)". The summary looked for
        # "waiting for approval" and "suggested", so it said "Nothing needs you this week" while trades waited for an OK.
        write_csv(os.path.join(self.d, "snapshots.csv"), ["date", "equity", "cash", "deposits", "spy"], [
            ["2026-12-04", 50000, 0, 50000, 700], ["2026-12-11", 51000, 0, 50000, 707]])
        for status, want in (("pending approval", "Trades are waiting for your OK"), ("blocked", "held off on trades for safety"),
                             ("suggestion (you make the trades)", "Suggested trades are ready for you to place"),
                             ("done", "Nothing needs you this week."), ("nothing to do", "Nothing needs you this week.")):
            json.dump({"status": status}, open(os.path.join(self.d, "plan.json"), "w"))
            title, msg = X.weekly_summary(self.d, {"name": "t"}, {"deposits": 50000})
            self.assertIn(want, msg, status)
            self.assertEqual("Nothing needs you" in msg, want.startswith("Nothing"), status)

    def test_benchmark_follows_deposits(self):
        st = {}
        prof = {"benchmark": {"symbol": "VFORX"}}
        self.assertAlmostEqual(X.update_benchmark(st, prof, {"VFORX": 50.0}, 10_000, 10_000), 10_000)
        self.assertAlmostEqual(X.update_benchmark(st, prof, {"VFORX": 55.0}, 0, 10_000), 11_000)
        self.assertAlmostEqual(X.update_benchmark(st, prof, {"VFORX": 55.0}, 0, 9_000), 10_000)    # $1k withdrawn
        self.assertIsNone(X.update_benchmark({}, {}, {"VFORX": 55.0}, 0, 0))

    def test_paycheck_due_once_a_month(self):
        prof = {"paycheck": {"enabled": True, "amount": 2000, "start": "2040-07-01", "day": 5}}
        self.assertEqual(X.paycheck_due(prof, {}, date(2040, 6, 10)), 0)
        self.assertEqual(X.paycheck_due(prof, {}, date(2040, 7, 3)), 0)
        self.assertEqual(X.paycheck_due(prof, {}, date(2040, 7, 6)), 2000)
        self.assertEqual(X.paycheck_due(prof, {"paycheck_month": "2040-07"}, date(2040, 7, 9)), 0)
        self.assertEqual(X.paycheck_due({"paycheck": {"enabled": False, "amount": 9}}, {}, date(2040, 7, 9)), 0)

    def test_rmd(self):
        self.assertEqual(X.rmd_age(1965), 75); self.assertEqual(X.rmd_age(1955), 73)
        amt, age = X.rmd_estimate(1965, 246_000, 2040)
        self.assertEqual((amt, age), (10_000.0, 75))
        self.assertEqual(X.rmd_estimate(1965, 246_000, 2039)[0], 0.0)

    def test_fee_finder(self):
        out = X.fee_findings([{"symbol": "PRICEY", "value": 100_000}, {"symbol": "VTI", "value": 50_000}],
                             {"PRICEY": 0.85, "VTI": 0.03}, {"PRICEY": 60_000}, taxable=True)
        self.assertEqual([o["symbol"] for o in out], ["PRICEY"])
        self.assertEqual(out[0]["yearly_cost"], 850.0); self.assertEqual(out[0]["tax_to_switch"], 6000)
        self.assertGreater(out[0]["cost_20y"], 25_000)

    def test_instance_lock(self):
        p = os.path.join(self.d, "bot.lock")
        self.assertTrue(X.instance_lock(p))
        import subprocess
        code = ("import sys; sys.path.insert(0, %r); from portfolio_bot import extras as X; "
                "print(X.instance_lock(%r))" % (os.path.dirname(os.path.dirname(os.path.abspath(__file__))), p))
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True).stdout.strip()
        self.assertEqual(out, "False")


class StatusAndStatement(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
    def tearDown(self):
        shutil.rmtree(self.d, ignore_errors=True)
    def w(self, name, rows):
        with open(os.path.join(self.d, name), "w", newline="") as f:
            csv.writer(f).writerows(rows)

    def test_next_check(self):
        from datetime import datetime
        fri_morning = datetime(2026, 12, 11, 6, 0)
        self.assertEqual(X.next_check("07:15", "2026-12-10", fri_morning), datetime(2026, 12, 11, 7, 15))
        fri_after = datetime(2026, 12, 11, 9, 0)            # already checked today -> Monday
        self.assertEqual(X.next_check("07:15", "2026-12-11", fri_after), datetime(2026, 12, 14, 7, 15))
        self.assertEqual(X.next_check("07:15", "2026-12-10", fri_after), fri_after)   # overdue -> now
        xmas_eve = datetime(2026, 12, 24, 9, 0)              # Dec 25 is a holiday -> Dec 28 (Mon)
        self.assertEqual(X.next_check("07:15", "2026-12-24", xmas_eve), datetime(2026, 12, 28, 7, 15))

    def test_status_alive_and_dead(self):
        from datetime import datetime, timedelta
        now = datetime(2026, 12, 14, 10, 0)
        X.write_heartbeat(os.path.join(self.d, "heartbeat.txt"), now - timedelta(minutes=4))
        s = X.system_status(self.d, self.d, "07:15", "2026-12-14", now)
        self.assertTrue(s["alive"]); self.assertEqual(s["missed"], [])
        X.write_heartbeat(os.path.join(self.d, "heartbeat.txt"), now - timedelta(hours=2))
        s = X.system_status(self.d, self.d, "07:15", "2026-12-10", now)
        self.assertFalse(s["alive"]); self.assertEqual(s["missed"], ["2026-12-11"])

    def test_monthly_statement(self):
        self.w("snapshots.csv", [["date", "equity", "cash", "deposits", "spy", "US stocks", "Bonds"],
                                 ["2026-11-30", "1000", "0", "1000", "1", "600", "400"],
                                 ["2026-12-31", "1600", "10", "1500", "1", "950", "640"]])
        self.w("trades.csv", [["time", "side", "symbol", "shares", "price", "dollars", "est_tax", "reason"],
                              ["2026-12-02T07:16:00", "buy", "VTI", "1", "350", "350", "0", "Invest cash"]])
        h = X.monthly_statement(self.d, "2026-12", "Test")
        self.assertIn("$1,000.00", h); self.assertIn("$1,600.00", h)
        self.assertIn("$500.00", h)      # added
        self.assertIn("$100.00", h)      # market gain = 1600 - 1000 - 500
        self.assertIn("VTI", h)
        self.assertIsNone(X.monthly_statement(self.d, "2025-01", "Test"))
        self.assertEqual(X.statement_months(self.d), ["2026-12", "2026-11"])

    def test_first_month_statement_counts_later_deposits(self):
        # #306: an account's first month has no check before it, so money added after its first day used to count as
        # market gain: "added $0, gain $5,100" instead of "added $5,000, gain $100" (email numbers and statement alike)
        from portfolio_bot import cloud_run as CR
        self.w("snapshots.csv", [["date", "equity", "cash", "deposits", "spy"],
                                 ["2026-12-10", "10000", "100", "10000", "700"],
                                 ["2026-12-21", "15050", "100", "15000", "701"],
                                 ["2026-12-31", "15100", "100", "15000", "702"]])
        h = X.monthly_statement(self.d, "2026-12", "Test")
        self.assertIn("<b>$10,000.00</b><span>starting value</span>", h)
        self.assertIn("<b>$5,000.00</b><span>added (or taken out)</span>", h)
        self.assertIn("<b>$100.00</b><span>market gain or loss</span>", h)
        s = CR.month_summary(self.d, "2026-12")
        self.assertEqual((s["start"], s["added"], s["change"], s["end"]), (10000.0, 5000.0, 100.0, 15100.0))
        self.w("snapshots.csv", [["date", "equity", "cash", "deposits", "spy"],      # nothing added after day one: $0, as before
                                 ["2026-12-10", "10000", "100", "10000", "700"], ["2026-12-31", "10100", "100", "10000", "702"]])
        self.assertEqual((CR.month_summary(self.d, "2026-12")["added"], CR.month_summary(self.d, "2026-12")["change"]), (0.0, 100.0))
        self.assertIn("<b>$0.00</b><span>added (or taken out)</span>", X.monthly_statement(self.d, "2026-12", "Test"))


class ClientAppPublish(unittest.TestCase):
    def test_blob_sha_matches_git(self):
        from portfolio_bot import build_site as BS
        self.assertEqual(BS.git_blob_sha(b"hello\n"), "ce013625030ba8dba906f756967f9e9ca394464a")

    def test_safety_check_blocks_private_things(self):
        from portfolio_bot import build_site as BS
        d = tempfile.mkdtemp()
        try:
            open(os.path.join(d, "index.html"), "w").write("<p>fine</p>")
            self.assertIsNone(BS.safe_to_publish(d))
            open(os.path.join(d, "index.html"), "w").write('<a href="/admin">ops</a>')
            self.assertIn("admin", BS.safe_to_publish(d))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_site_leaves_out_notes_and_passes_safety_check(self):
        from portfolio_bot import cloud_run as CR, build_site as BS
        d = tempfile.mkdtemp()
        try:
            out = CR.build_site(os.path.join(d, "_site"))
            names = os.listdir(out)
            self.assertIn("index.html", names)
            self.assertFalse([n for n in names if n.lower().endswith(".md")])
            self.assertIsNone(BS.safe_to_publish(out))
        finally:
            shutil.rmtree(d, ignore_errors=True)

    def test_publish_without_token_does_nothing(self):
        from portfolio_bot import build_site as BS
        old = os.environ.pop(BS.TOKEN_VAR, None)
        try:
            self.assertIn("no GitHub token", BS.publish(cfg={"repo": "x/y"}))
        finally:
            if old:
                os.environ[BS.TOKEN_VAR] = old


class Billing(unittest.TestCase):
    def test_aum_fee_and_cap(self):
        from datetime import date as D
        inv = X.fee_for_period(100000, D(2026, 1, 1), D(2026, 3, 31), {"model": "aum", "annual_pct": 0.25, "cap_annual": 1400})
        self.assertAlmostEqual(inv["fee"], 100000 * 0.0025 * 90 / 365, places=2)
        big = X.fee_for_period(2_000_000, D(2026, 1, 1), D(2026, 3, 31), {"model": "aum", "annual_pct": 0.25, "cap_annual": 1400})
        self.assertAlmostEqual(big["fee"], 1400 * 90 / 365, places=2)
        self.assertIn("capped", big["formula"])

    def test_flat_fee(self):
        from datetime import date as D
        inv = X.fee_for_period(5000, D(2026, 1, 1), D(2026, 3, 31), {"model": "flat", "flat_monthly": 10})
        self.assertEqual(inv["fee"], 30.0)

    def test_quarterly_invoices_from_snapshots(self):
        from datetime import date as D
        d = tempfile.mkdtemp()
        try:
            with open(os.path.join(d, "snapshots.csv"), "w", newline="") as f:
                w = csv.writer(f); w.writerow(["date", "equity", "cash", "deposits", "spy"])
                for day in ("2026-02-01", "2026-03-15", "2026-04-02", "2026-05-01"):
                    w.writerow([day, 100000, 0, 100000, 1])
            b = X.billing(d, {"annual_pct": 0.25}, today=D(2026, 5, 10))
            self.assertEqual([i["number"] for i in b["invoices"]], ["2026-Q1"])
            self.assertEqual(b["invoices"][0]["start"], "2026-02-01")          # pro-rated from the first day
            self.assertEqual(b["estimate"]["number"], "2026-Q2")
            self.assertGreater(b["estimate"]["full_quarter_estimate"], b["estimate"]["fee"])
        finally:
            shutil.rmtree(d, ignore_errors=True)


class CloudLink(unittest.TestCase):
    def setUp(self):
        from portfolio_bot import portfolio_dashboard as PD
        self.PD = PD
        self.old = (PD.HERE, PD.ROOT)
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, "profiles"))
        json.dump({"name": "p1", "mode": "sim", "control": "approve", "classes": {}}, open(os.path.join(self.d, "profiles", "p1.json"), "w"))
        PD.HERE, PD.ROOT = self.d, self.d

    def tearDown(self):
        self.PD.HERE, self.PD.ROOT = self.old
        shutil.rmtree(self.d, ignore_errors=True)

    def test_commands_follow_dashboard_rules(self):
        from portfolio_bot import cloud_sync as CS
        self.assertEqual(CS.apply_command("p1", "pause"), (True, "paused"))
        self.assertTrue(json.load(open(os.path.join(self.d, "profiles", "p1.json")))["paused"])
        self.assertEqual(CS.apply_command("p1", "mode", "auto")[0], True)
        self.assertFalse(CS.apply_command("p1", "mode", "yolo")[0])
        self.assertFalse(CS.apply_command("nope", "pause")[0])
        self.assertFalse(CS.apply_command("p1", "approve")[0])           # no plan waiting
        self.assertEqual(CS.apply_command("", "stop"), (True, "emergency stop ON"))
        self.assertTrue(os.path.exists(os.path.join(self.d, "STOP")))
        CS.apply_command("", "unstop")
        self.assertFalse(os.path.exists(os.path.join(self.d, "STOP")))
        self.assertFalse(CS.apply_command("p1", "delete_everything")[0])

    def test_poll_marks_commands_done(self):
        from portfolio_bot import cloud_sync as CS
        sent = []

        class R:
            def __init__(self, status, body): self.status, self.body = status, body
            def read(self): return self.body
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def opener(req, timeout=30):
            sent.append((req.get_method(), req.full_url, req.data, dict(req.header_items())))
            if req.get_method() == "GET":
                return R(200, json.dumps([{"id": 7, "portfolio_id": "p1", "action": "pause", "requested_email": "me@x.com"}]).encode())
            return R(204, b"")

        c = CS.Cloud(url="https://x.supabase.co", key="sb_secret_test", opener=opener)
        c.profiles = ["p1"]
        self.assertEqual(c.poll(log=lambda m: None), 1)
        patch = [s for s in sent if s[0] == "PATCH"][0]
        self.assertIn("commands?id=eq.7", patch[1])
        self.assertEqual(json.loads(patch[2])["status"], "done")
        self.assertEqual(sent[0][3].get("Apikey"), "sb_secret_test")
        self.assertNotIn("Authorization", sent[0][3])                   # new-style keys go only in apikey
        c.heartbeat()
        self.assertTrue(any(s[0] == "POST" and "portfolios" in s[1] for s in sent))


class ClientPracticeAccounts(unittest.TestCase):
    def setUp(self):
        from portfolio_bot import portfolio_dashboard as PD
        self.PD = PD
        self.old = (PD.HERE, PD.ROOT)
        self.d = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.d, "profiles"))
        tpl = {"name": "dad_practice", "mode": "sim", "glide": {"born": 1965}, "accounts": [{"name": "x"}], "rules": {},
               "classes": {"US stocks": {"target": 54, "funds": ["VTI"]}, "World stocks": {"target": 26, "funds": ["VXUS"]},
                           "Bonds": {"target": 20, "funds": ["BND"]}}, "transition": {"enabled": True}, "paycheck": {}}
        json.dump(tpl, open(os.path.join(self.d, "profiles", "dad_practice.json"), "w"))
        PD.HERE, PD.ROOT = self.d, self.d

    def tearDown(self):
        self.PD.HERE, self.PD.ROOT = self.old
        shutil.rmtree(self.d, ignore_errors=True)

    def data(self, **kw):
        d = {"plan": {"mix": {"US stocks": 44, "World stocks": 21, "Bonds": 35}}, "funded": {"amount": 20000},
             "quiz": {"account": "roth"}, "settings": {"control": "approve", "paused": False}}
        d.update(kw)
        return d

    def test_profile_from_app_data(self):
        from portfolio_bot import cloud_sync as CS
        p = CS.client_profile_from("abcdef12-3456-7890-abcd-ef1234567890", self.data())
        self.assertEqual(p["name"], "client_abcdef123456")
        self.assertEqual(p["classes"]["Bonds"]["target"], 35)
        self.assertEqual(p["sim_start_cash"], 20000)
        self.assertEqual(p["account_type"], "roth")
        self.assertTrue(p["approval"])
        self.assertNotIn("glide", p)                                    # their own plan, not the template's age path
        self.assertNotIn("accounts", p)

    def test_ease_in_is_passed_on_and_can_be_switched_off(self):
        from portfolio_bot import cloud_sync as CS
        uid = "abcdef12-3456-7890-abcd-ef1234567890"
        on = {"amount": 6000, "date": "2026-12-24", "ease": True}
        p = CS.client_profile_from(uid, self.data(funded=on))
        self.assertEqual(p["ease"], {"amount": 6000.0, "months": 6, "start": "2026-12-24"})
        self.assertNotIn("ease", CS.client_profile_from(uid, self.data(funded=dict(on, ease=False)), p))
        for bad in (dict(on, ease="yes"), dict(on, date="soon"), {"amount": 6000, "ease": True}):
            self.assertNotIn("ease", CS.client_profile_from(uid, self.data(funded=bad)))

    def test_bad_app_data_is_refused(self):
        from portfolio_bot import cloud_sync as CS
        uid = "abcdef12-3456-7890-abcd-ef1234567890"
        self.assertIsNone(CS.client_profile_from(uid, self.data(plan={"mix": {"US stocks": 90, "World stocks": 90, "Bonds": -80}})))
        self.assertIsNone(CS.client_profile_from(uid, self.data(funded=None)))
        self.assertIsNone(CS.client_profile_from(uid, "not a dict"))
        p = CS.client_profile_from(uid, self.data(funded={"amount": 1e12}, quiz={"account": "../../evil"}, settings={"control": "yolo"}))
        self.assertEqual(p["sim_start_cash"], 10_000_000)
        self.assertEqual(p["account_type"], "taxable")
        self.assertEqual(p["control"], "approve")

    def test_practice_amount_comes_from_their_answers(self):
        """Picking the demo (no amount typed) must start with the amount they gave in the questions, not $10,000."""
        from portfolio_bot import cloud_sync as CS
        uid = "abcdef12-3456-7890-abcd-ef1234567890"
        p = CS.client_profile_from(uid, self.data(funded={"method": "demo", "amount": 0}, quiz={"amount": 1000}))
        self.assertEqual(p["sim_start_cash"], 1000)
        p = CS.client_profile_from(uid, self.data(funded={"method": "bank", "amount": 2500}, quiz={"amount": 1000}))
        self.assertEqual(p["sim_start_cash"], 2500)                     # what they typed when funding wins
        p = CS.client_profile_from(uid, self.data(funded={"method": "demo", "amount": 0}, quiz={}))
        self.assertEqual(p["sim_start_cash"], 10_000)                   # no amount anywhere: the stated default

    def test_tax_settings_and_cash_cushion_reach_the_bot(self):
        from portfolio_bot import cloud_sync as CS
        uid = "abcdef12-3456-7890-abcd-ef1234567890"
        p = CS.client_profile_from(uid, self.data(funded={"amount": 1000}, settings={"control": "approve", "taxCap": 3000,
                                                                                  "keep": ["aapl", "BRK.B", "../x", 5]}))
        self.assertEqual(p["rules"]["max_gain_per_year"], 3000)
        self.assertEqual(p["transition"]["keep"], ["AAPL", "BRK.B"])
        self.assertEqual((p["rules"]["cash_reserve"], p["rules"]["cash_reserve_pct"]), (1000.0, 1))   # 1% of value, max $1,000
        p = CS.client_profile_from(uid, self.data(settings={"taxCap": -5}))
        self.assertEqual(p["rules"]["max_gain_per_year"], 0)

    def test_sync_creates_and_updates(self):
        from portfolio_bot import cloud_sync as CS
        rows = [{"user_id": "abcdef12-3456-7890-abcd-ef1234567890", "data": self.data()},
                {"user_id": "11111111-2222-3333-4444-555555555555", "data": {"quiz": {}}}]   # not funded yet

        class C:
            def _req(self, m, path, body=None, prefer=None):
                return 200, rows
        started = []
        self.assertEqual(CS.sync_clients(C(), started.append, log=lambda m: None), 1)
        self.assertEqual(started, ["client_abcdef123456"])
        rows[0]["data"]["settings"]["paused"] = True
        self.assertEqual(CS.sync_clients(C(), started.append, log=lambda m: None), 0)
        p = json.load(open(os.path.join(self.d, "profiles", "client_abcdef123456.json")))
        self.assertTrue(p["paused"])
        self.assertEqual(started, ["client_abcdef123456"])              # not started twice


if __name__ == "__main__":
    unittest.main()
