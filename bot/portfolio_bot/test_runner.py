"""End-to-end tests with fake prices: sim trading, approval, emergency stop, shadow never trades,
broken order handling. Uses a throwaway profile 'zz_test' that is deleted afterwards."""
import json
import os
import shutil
import unittest

from portfolio_bot import brokers as B
from portfolio_bot import run_portfolio as R

P = {"VTI": 300.0, "ITOT": 130.0, "SCHB": 25.0, "VXUS": 70.0, "IXUS": 75.0, "BND": 73.0, "AGG": 99.0, "SPY": 600.0}
PROFILE = {
    "name": "zz_test", "enabled": True, "mode": "sim", "approval": False, "account_type": "taxable",
    "sim_start_cash": 10000, "classes": {
        "US stocks": {"target": 60, "funds": ["VTI", "ITOT"]},
        "World stocks": {"target": 30, "funds": ["VXUS", "IXUS"]},
        "Bonds": {"target": 10, "funds": ["BND", "AGG"]}},
    "rules": {"band_pct": 5, "min_trade": 25, "cash_reserve": 0, "tax_loss_harvest": True,
              "tlh_min_loss": 100, "tlh_min_loss_pct": 5, "max_price_jump_pct": 25},
    "limits": {"max_sell_pct_per_day": 35, "max_order_pct": 60},
    "tax_rates": {"short_term": 24, "long_term": 15}}
PPATH = os.path.join(R.HERE, "profiles", "zz_test.json")
CSV = os.path.join(R.HERE, "profiles", "zz_test_holdings.csv")
STOP = os.path.join(R.HERE, "STOP")


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.prices = dict(P)
        B.closing_prices = lambda syms: ({s: self.prices[s] for s in syms if s in self.prices},
                                         {s: self.prices[s] for s in syms if s in self.prices})
        B.live_prices = B.closing_prices
        self.market = True
        B.nyse_open = lambda now=None: self.market
        B.SimBroker.credit_dividends = lambda self_, today: []
        self.store = R.Store("zz_test")
        shutil.rmtree(self.store.dir, ignore_errors=True)
        os.makedirs(self.store.dir, exist_ok=True)
        self.had_stop = os.path.exists(STOP)

    def tearDown(self):
        shutil.rmtree(self.store.dir, ignore_errors=True)
        for f in (PPATH, CSV):
            if os.path.exists(f):
                os.remove(f)
        if os.path.exists(STOP) and not self.had_stop:
            os.remove(STOP)

    def write(self, **kw):
        prof = dict(PROFILE, **kw)
        json.dump(prof, open(PPATH, "w"))
        return R.load_profile("zz_test")

    def test_easing_in_buys_a_sixth_and_the_next_check_waits(self):
        from datetime import date
        prof = self.write(sim_start_cash=12000, ease={"amount": 12000, "months": 6, "start": date.today().isoformat()})
        self.assertEqual(R.check(prof, self.store)["status"], "done")
        cash, pos = B.SimBroker(self.store.p("sim_account.json")).account()
        self.assertAlmostEqual(cash, 10000, delta=30)
        d = R.check(prof, self.store, force=True) if "force" in R.check.__code__.co_varnames else R.check(prof, self.store)
        self.assertEqual(d["orders"], [])
        self.assertLess(max(abs(v) for v in d["drift"].values()), 1)       # the waiting cash doesn't count as off plan
        prof.pop("ease")                                                  # "Invest the rest now"
        R.check(prof, self.store)
        self.assertLess(B.SimBroker(self.store.p("sim_account.json")).account()[0], 60)

    def test_market_closed_waits(self):
        self.market = False
        prof = self.write()
        d = R.check(prof, self.store)
        self.assertEqual(d["status"], "waiting for market open")
        cash, pos = B.SimBroker(self.store.p("sim_account.json")).account()
        self.assertEqual(pos, {}, "practice must not trade while the real market is closed")

    def test_copy_from_real_portfolio(self):
        self.prices["AAPL"] = 200.0
        real = os.path.join(R.HERE, "profiles", "zz_real.json")
        csvp = os.path.join(R.HERE, "profiles", "zz_real_holdings.csv")
        try:
            open(csvp, "w").write("symbol,shares,cost_per_share,bought\nVTI,10,200,2020-01-02\nAAPL,5,100,\nCASH,4000\n")
            json.dump(dict(PROFILE, name="zz_real", mode="shadow", holdings_csv="zz_real_holdings.csv"), open(real, "w"))
            prof = self.write()
            R.copy_from(prof, self.store, "zz_real")
            cash, pos = B.SimBroker(self.store.p("sim_account.json")).account()
            self.assertEqual((cash, pos), (4000.0, {"VTI": 10.0, "AAPL": 5.0}))
            st = self.store.load_state()
            self.assertEqual({l["symbol"]: l["cost"] for l in st["lots"]}, {"VTI": 200.0, "AAPL": 100.0})
            self.assertAlmostEqual(st["deposits"], 4000 + 3000 + 1000)
            d = R.check(prof, self.store)
            self.assertNotIn("AAPL", [o["symbol"] for o in d["orders"]], "his own stocks are left alone, like live")
            cash2, pos2 = B.SimBroker(self.store.p("sim_account.json")).account()
            self.assertEqual(pos2["AAPL"], 5.0)
            tw = open(self.store.p("twin.csv")).read().splitlines()[-1].split(",")
            self.assertAlmostEqual(float(tw[1]), 8000.0, "twin = keep exactly what he had")
        finally:
            for f in (real, csvp):
                if os.path.exists(f):
                    os.remove(f)

    def test_twin_follows_a_deliberate_target_change(self):
        prof = self.write()
        R.check(prof, self.store)
        st = self.store.load_state(); self.assertIn("mix", st["twin"])
        before = sum(q * self.prices[f] for f, q in st["twin"]["units"].items())
        prof2 = json.loads(json.dumps(prof))
        cls = list(prof2["classes"])
        prof2["classes"][cls[0]]["target"] += 20; prof2["classes"][cls[1]]["target"] -= 20
        R.check(prof2, self.store)
        st = self.store.load_state()
        after = sum(q * self.prices[f] for f, q in st["twin"]["units"].items())
        self.assertAlmostEqual(before, after, delta=1)
        self.assertEqual(st["twin"]["mix"][cls[0]], prof2["classes"][cls[0]]["target"])

    def test_twin_gives_up_money_taken_out(self):
        # Money taken out (here a $1,000 paycheck) leaves the "doing nothing" twin too. It used to stay in the twin,
        # so any account that took money out looked like it trailed doing nothing: a robot that takes $500 back
        # from $2,500 failed the report card by about 20%.
        prof = self.write()
        prof["paycheck"] = {"enabled": True, "amount": 1000, "start": "2000-01-01", "day": 1}
        R.check(prof, self.store)                                  # day 1: invest; the twin buys the same mix
        R.check(prof, self.store)                                  # paycheck: $1,000 goes to checking
        st = self.store.load_state()
        self.assertAlmostEqual(st["twin"]["deposits"], st["deposits"], delta=0.01)
        twin = st["twin"].get("cash", 0) + sum(q * self.prices[f] for f, q in st["twin"]["units"].items())
        cash, pos = B.SimBroker(self.store.p("sim_account.json")).account()
        bot = cash + sum(q * self.prices[s] for s, q in pos.items())
        self.assertLess(bot, 9100, "the paycheck should have left the account")
        self.assertAlmostEqual(twin, bot, delta=40, msg="same prices, so only the bid/ask spread apart")
        deps = st["deposits"]
        st["deposits"] = deps + 500; self.store.save_state(st)     # money put back in later is the twin's again too
        R.check(prof, self.store)
        st = self.store.load_state()
        self.assertAlmostEqual(st["twin"]["deposits"], deps + 500, delta=0.01)
        self.assertAlmostEqual(st["twin"].get("cash", 0) + sum(q * self.prices[f] for f, q in st["twin"]["units"].items()),
                               twin + 500, delta=1)

    def test_twin_withdrawal_bigger_than_the_twin(self):
        prof = self.write()
        R.check(prof, self.store)
        st = self.store.load_state(); st["deposits"] = -50.0; self.store.save_state(st)
        R.check(prof, self.store)                                  # must not crash or go below zero
        st = self.store.load_state()
        self.assertTrue(all(q >= 0 for q in st["twin"]["units"].values()))
        self.assertAlmostEqual(st["twin"]["deposits"], -50.0, delta=0.01)

    def test_paycheck_sells_least_tax_and_withdraws(self):
        prof = self.write()
        prof["paycheck"] = {"enabled": True, "amount": 1000, "start": "2000-01-01", "day": 1}
        prof["benchmark"] = {"symbol": "VTI"}
        R.check(prof, self.store)                                  # day 1: invest (paycheck waits until started)
        st0 = self.store.load_state()
        R.check(prof, self.store)
        st = self.store.load_state()
        self.assertAlmostEqual(st["deposits"], st0["deposits"] - 1000, delta=5)
        self.assertTrue(os.path.exists(self.store.p("paychecks.csv")))
        self.assertTrue(os.path.exists(self.store.p("realized.csv")))
        self.assertEqual(st["paycheck_month"], R.date.today().strftime("%Y-%m"))
        R.check(prof, self.store)                                  # same month: no second paycheck
        self.assertAlmostEqual(self.store.load_state()["deposits"], st["deposits"], delta=0.01)
        self.assertTrue(os.path.exists(self.store.p("bench.csv")))

    def test_missed_checks_are_noticed(self):
        prof = self.write()
        R.check(prof, self.store)
        st = self.store.load_state(); st["last_run"] = "2026-12-01"; self.store.save_state(st)
        R.check(prof, self.store)
        self.assertIn("missed", open(self.store.p("bot.log")).read())

    def test_sim_buys_target_then_holds(self):
        prof = self.write()
        d = R.check(prof, self.store)
        self.assertEqual(d["status"], "done")
        got = sum(h["value"] for h in d["holdings"])
        self.assertLess(got, 10000, "the sim must charge the bid/ask spread")
        self.assertAlmostEqual(got, 10000, delta=10)
        d2 = R.check(prof, self.store)
        self.assertEqual(d2["orders"], [])

    def test_approval_waits_then_trades(self):
        prof = self.write(approval=True)
        d = R.check(prof, self.store)
        self.assertEqual(d["status"], "pending approval")
        cash, pos = B.SimBroker(self.store.p("sim_account.json")).account()
        self.assertEqual(pos, {}, "nothing may trade before approval")
        R.approve(prof, self.store)
        self.assertTrue(R.run_approved(prof, self.store))
        cash, pos = B.SimBroker(self.store.p("sim_account.json")).account()
        self.assertGreater(len(pos), 0)

    def test_approved_plan_redone_if_prices_move(self):
        prof = self.write(approval=True)
        R.check(prof, self.store)
        R.approve(prof, self.store)
        self.prices["VTI"] = 200.0      # big move (still under the bad-data limit vs prev close)
        self.prices["VXUS"] = 90.0
        R.run_approved(prof, self.store)
        doc = json.load(open(self.store.plan_path))
        self.assertIn(doc["status"], ("pending approval", "done"))

    def test_afternoon_check_invests_new_money_only(self):
        # #281: money added after the morning check is invested by an afternoon check that never sells
        prof = self.write()
        R.check(prof, self.store)                                  # morning: invests the $10,000
        st = self.store.load_state(); self.assertAlmostEqual(st["deposits_at_check"], st["deposits"], delta=0.01)
        broker = B.SimBroker(self.store.p("sim_account.json")); broker.add_cash(600)
        st["deposits"] += 600; self.store.save_state(st)
        self.prices["VTI"] = 330.0                                 # US stocks drift up; a full check might sell
        d = R.check(prof, self.store, invest_only=600)
        self.assertEqual(d["status"], "done")
        self.assertTrue(d["orders"] and all(o["side"] == "buy" for o in d["orders"]), d["orders"])
        self.assertLessEqual(sum(o["dollars"] for o in d["orders"]), 600 + 0.01)
        st = self.store.load_state()
        self.assertEqual(st["deposit_check"], R.date.today().isoformat())
        self.assertAlmostEqual(st["deposits_at_check"], st["deposits"], delta=0.01)
        ids = list(json.load(open(self.store.p("sim_account.json"))).get("orders", {}))
        self.assertTrue(any("-dep" in k for k in ids) and len(ids) == len(set(ids)), f"afternoon orders get their own IDs: {ids}")

    def test_approved_afternoon_plan_trades_instead_of_becoming_a_full_plan(self):
        prof = self.write(approval=True)
        R.check(prof, self.store); R.approve(prof, self.store); R.run_approved(prof, self.store)   # morning, approved and done
        st = self.store.load_state(); broker = B.SimBroker(self.store.p("sim_account.json")); broker.add_cash(600)
        st["deposits"] += 600; self.store.save_state(st)
        self.prices["VTI"] = 330.0
        d = R.check(prof, self.store, invest_only=600)
        self.assertEqual(d["status"], "pending approval")
        self.assertEqual(d["invest_only"], 600)
        R.approve(prof, self.store)
        self.assertTrue(R.run_approved(prof, self.store))
        doc = json.load(open(self.store.plan_path))
        self.assertEqual(doc["status"], "done", "the approved afternoon plan should trade, not turn into a new full plan")
        self.assertTrue(all(o["side"] == "buy" for o in doc["orders"]))

    def test_dry_run_changes_nothing(self):
        prof = self.write(approval=True)
        R.check(prof, self.store)
        R.approve(prof, self.store)
        sent = []
        real_alert, R.alert = R.alert, lambda t, m: sent.append(t)
        try:
            del self.prices["VTI"]      # no price: the plan is blocked
            d = R.check(prof, self.store, dry_run=True)
        finally:
            R.alert = real_alert
        self.assertEqual(d["status"], "blocked")
        self.assertEqual(sent, [], "a dry run must not alert anyone (the real check right after it does)")
        self.assertEqual(json.load(open(self.store.plan_path))["status"], "approved",
                         "a dry run must not overwrite the approved plan")

    def test_emergency_stop(self):
        prof = self.write()
        open(STOP, "w").write("x")
        R.check(prof, self.store)
        cash, pos = B.SimBroker(self.store.p("sim_account.json")).account() if os.path.exists(self.store.p("sim_account.json")) else (10000, {})
        self.assertEqual(pos, {})

    def test_shadow_never_trades(self):
        open(CSV, "w").write("symbol,shares,cost_per_share,bought\nVTI,10,250,2023-01-01\nCASH,5000\n")
        prof = self.write(mode="shadow", holdings_csv="zz_test_holdings.csv")
        d = R.check(prof, self.store)
        self.assertTrue(d["orders"])
        self.assertTrue(d["status"].startswith("suggestion"))

    def test_failed_order_stops_the_rest(self):
        prof = self.write()
        orig = B.SimBroker.place_order
        calls = []

        def boom(self_, symbol, side, dollars, qty, price, order_id=None):
            calls.append(symbol)
            raise RuntimeError("broker down")
        B.SimBroker.place_order = boom
        try:
            R.check(prof, self.store)
        finally:
            B.SimBroker.place_order = orig
        self.assertEqual(len(calls), 1, "after one failure it must not keep firing orders")

    def test_whole_shares_only(self):
        prof = self.write(whole_shares=True)
        R.check(prof, self.store)
        cash, pos = B.SimBroker(self.store.p("sim_account.json")).account()
        for s, q in pos.items():
            self.assertAlmostEqual(q, round(q), places=6, msg=f"{s} bought a fraction of a share")
        self.assertGreater(cash, 0)

    def test_deposit_gets_invested(self):
        prof = self.write()
        R.check(prof, self.store)
        B.SimBroker(self.store.p("sim_account.json")).add_cash(2000)
        st = self.store.load_state(); st["last_run"] = None; self.store.save_state(st)
        d = R.check(prof, self.store)
        self.assertAlmostEqual(sum(o["dollars"] for o in d["orders"] if o["side"] == "buy"), 2000, delta=15)


class GlideTest(unittest.TestCase):
    def test_bond_tent_path(self):
        from portfolio_bot import glide
        from datetime import date as D
        prof = {"classes": {"US stocks": {}, "World stocks": {}, "Bonds": {}},
                "glide": {"born": 1965, "retire_age": 75, "stocks_now": 80, "stocks_at_retire": 60,
                          "stocks_after": 80, "years_after": 10, "start": "2026-12-10", "world_share": 0.33}}
        t = glide.targets(prof, D(2026, 12, 10)); self.assertAlmostEqual(sum(t.values()), 100, places=1)
        self.assertAlmostEqual(t["Bonds"], 20, delta=0.6)
        self.assertAlmostEqual(glide.targets(prof, D(2040, 12, 31))["Bonds"], 40, delta=1.5)   # most bonds at 75
        self.assertAlmostEqual(glide.targets(prof, D(2052, 1, 1))["Bonds"], 20, delta=0.6)    # back up to 80% stocks
        self.assertEqual(glide.apply({"classes": {"A": {"target": 100}}}), {"classes": {"A": {"target": 100}}})

    def test_general_schedule_25_to_80(self):
        from portfolio_bot import glide
        from datetime import date as D
        g = {"born": 2000, "retire_age": 65, "stocks_now": 90, "stocks_at_retire": 60, "stocks_after": 80,
             "years_after": 10, "ramp_years": 20}
        want = {25: 90, 35: 90, 45: 90, 50: 82.5, 55: 75, 60: 67.5, 65: 60, 70: 70, 75: 80, 80: 80}
        for age, pct in want.items():
            self.assertAlmostEqual(glide.stocks_pct(g, D(2000 + age, 7, 1)), pct, delta=0.6, msg=f"age {age}")


if __name__ == "__main__":
    unittest.main()


def _first_check_records_the_start(self):
        """Owners can see what an account held on its first day (Admin -> a client -> Every move)."""
        prof = self.write()
        R.check(prof, self.store)
        start = self.store.load_state().get("start")
        self.assertIsNotNone(start)
        self.assertEqual(start["equity"], 10000)
        self.assertEqual(start["cash"], 10000)
        self.assertEqual(start["positions"], {})
        R.check(prof, self.store)        # a later check never overwrites the starting record
        self.assertEqual(self.store.load_state()["start"]["date"], start["date"])


EndToEnd.test_first_check_records_the_start = _first_check_records_the_start
