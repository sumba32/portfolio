"""Unit tests for the portfolio brain. Run:  py -m unittest portfolio_bot.test_engine  (or run_portfolio_tests.bat)"""
import copy
import unittest
from datetime import date, timedelta

from portfolio_bot import engine as E

TODAY = date(2026, 6, 1)
PROFILE = {
    "name": "test", "account_type": "taxable",
    "classes": {
        "US stocks": {"target": 60, "funds": ["VTI", "ITOT"]},
        "World stocks": {"target": 20, "funds": ["VXUS", "IXUS"]},
        "Bonds": {"target": 20, "funds": ["BND", "AGG"]},
    },
    "rules": {"band_pct": 5, "min_trade": 25, "cash_reserve": 0, "tax_loss_harvest": True,
              "tlh_min_loss": 100, "tlh_min_loss_pct": 5, "max_price_jump_pct": 25},
    "limits": {"max_sell_pct_per_day": 35, "max_order_pct": 60},
    "tax_rates": {"short_term": 24, "long_term": 15},
}
PRICES = {"VTI": 100.0, "ITOT": 50.0, "VXUS": 50.0, "IXUS": 25.0, "BND": 80.0, "AGG": 100.0}


def lots_for(pos, prices, bought=date(2024, 1, 2), cost_mult=1.0):
    return [E.Lot(s, q, prices[s] * cost_mult, bought) for s, q in pos.items()]


def run(pos, cash, prices=PRICES, lots=None, history=None, profile=PROFILE, prev=None):
    lots = lots if lots is not None else lots_for(pos, prices)
    return E.plan(profile, pos, cash, prices, lots, history or [], TODAY, prev)


def total_by_side(p, side):
    return sum(o.dollars for o in p.orders if o.side == side)


class FirstFunding(unittest.TestCase):
    def test_all_cash_buys_the_target_mix(self):
        p = run({}, 10_000)
        self.assertFalse(p.blocked)
        buys = {o.symbol: o.dollars for o in p.orders}
        self.assertAlmostEqual(buys["VTI"], 6000, delta=1)
        self.assertAlmostEqual(buys["VXUS"], 2000, delta=1)
        self.assertAlmostEqual(buys["BND"], 2000, delta=1)
        self.assertEqual(total_by_side(p, "sell"), 0)

    def test_cash_reserve_is_kept(self):
        prof = copy.deepcopy(PROFILE); prof["rules"]["cash_reserve"] = 500
        p = run({}, 10_000, profile=prof)
        self.assertAlmostEqual(total_by_side(p, "buy"), 9500, delta=1)


class Rebalancing(unittest.TestCase):
    def test_small_drift_does_nothing(self):
        pos = {"VTI": 62, "VXUS": 39, "BND": 24}      # 6200 / 1950 / 1920 -> drift < 5 pts
        p = run(pos, 0)
        self.assertEqual(p.orders, [])

    def test_crash_triggers_rebalance_back_to_target(self):
        prices = dict(PRICES, VTI=60.0)               # US stocks crash 40%
        pos = {"VTI": 60, "VXUS": 40, "BND": 25}       # 3600 / 2000 / 2000 = 7600
        lots = lots_for(pos, PRICES, bought=date(2024, 1, 2))
        p = run(pos, 0, prices=prices, lots=lots, profile=dict(PROFILE, account_type="ira"))
        self.assertFalse(p.blocked, p.blocked)
        after = {"US stocks": 3600, "World stocks": 2000, "Bonds": 2000}
        for o in p.orders:
            c = E.class_of(PROFILE, o.symbol)
            after[c] += o.dollars if o.side == "buy" else -o.dollars
        tot = sum(after.values())
        self.assertAlmostEqual(after["US stocks"] / tot, 0.60, delta=0.01)
        self.assertAlmostEqual(after["Bonds"] / tot, 0.20, delta=0.01)

    def test_new_cash_fixes_drift_without_selling(self):
        pos = {"VTI": 72, "VXUS": 20, "BND": 12.5}     # 7200/1000/1000 + $2000 cash: world & bonds 11 pts under
        p = run(pos, 2000)
        self.assertTrue(p.orders)
        self.assertEqual(total_by_side(p, "sell"), 0, "should use the new cash, not sell")
        self.assertTrue(all(E.class_of(PROFILE, o.symbol) != "US stocks" for o in p.orders))

    def test_no_borrowing(self):
        p = run({}, 10_000)
        self.assertLessEqual(total_by_side(p, "buy"), 10_000 + 0.01)


class Taxes(unittest.TestCase):
    def test_harvest_loss_and_swap_to_twin(self):
        pos = {"VTI": 60, "VXUS": 40, "BND": 25}
        lots = lots_for(pos, dict(PRICES, VXUS=60.0))  # bought VXUS at 60, now 50 -> $400 loss
        p = run(pos, 0, lots=lots)
        syms = {(o.symbol, o.side) for o in p.orders}
        self.assertIn(("VXUS", "sell"), syms)
        self.assertIn(("IXUS", "buy"), syms)
        self.assertAlmostEqual(p.harvested_loss, 400, delta=1)

    def test_ira_never_harvests(self):
        pos = {"VTI": 60, "VXUS": 40, "BND": 25}
        lots = lots_for(pos, dict(PRICES, VXUS=60.0))
        p = run(pos, 0, lots=lots, profile=dict(PROFILE, account_type="ira"))
        self.assertEqual(p.harvested_loss, 0)

    def test_wash_sale_blocks_rebuying_within_30_days(self):
        hist = [{"symbol": "VTI", "side": "sell", "date": TODAY - timedelta(days=10), "loss": 300}]
        p = run({}, 10_000, history=hist)
        self.assertNotIn("VTI", [o.symbol for o in p.orders])
        self.assertIn("ITOT", [o.symbol for o in p.orders])

    def test_wash_sale_clears_after_30_days(self):
        hist = [{"symbol": "VTI", "side": "sell", "date": TODAY - timedelta(days=31), "loss": 300}]
        p = run({}, 10_000, history=hist)
        self.assertIn("VTI", [o.symbol for o in p.orders])

    def test_no_harvest_if_bought_recently(self):
        pos = {"VTI": 60, "VXUS": 40, "BND": 25}
        lots = lots_for(pos, dict(PRICES, VXUS=60.0))
        hist = [{"symbol": "VXUS", "side": "buy", "date": TODAY - timedelta(days=5)}]
        p = run(pos, 0, lots=lots, history=hist)
        self.assertEqual(p.harvested_loss, 0)

    def test_tax_estimate_short_vs_long(self):
        lots = [E.Lot("VTI", 10, 50, TODAY - timedelta(days=100))]
        g, t = E.fifo_sell(lots, "VTI", 10, 100, TODAY, {"short_term": 24, "long_term": 15})
        self.assertAlmostEqual(g, 500); self.assertAlmostEqual(t, 120)
        lots = [E.Lot("VTI", 10, 50, TODAY - timedelta(days=400))]
        g, t = E.fifo_sell(lots, "VTI", 10, 100, TODAY, {"short_term": 24, "long_term": 15})
        self.assertAlmostEqual(t, 75)

    def test_lot_ledger_fifo(self):
        lots = [E.Lot("VTI", 5, 10, date(2020, 1, 1)), E.Lot("VTI", 5, 20, date(2021, 1, 1))]
        lots = E.apply_fill(lots, "VTI", "sell", 7, 30, TODAY)
        self.assertEqual(len(lots), 1); self.assertAlmostEqual(lots[0].qty, 3); self.assertEqual(lots[0].cost, 20)


class Safety(unittest.TestCase):
    def test_missing_price_stops_everything(self):
        prices = dict(PRICES); del prices["BND"]
        p = run({"VTI": 60, "BND": 25}, 1000, prices=prices, lots=[])
        self.assertTrue(p.blocked)
        self.assertEqual(p.orders, [])

    def test_crazy_price_jump_stops_everything(self):
        p = run({"VTI": 60}, 1000, prev=dict(PRICES, VTI=40.0))
        self.assertTrue(any("bad data" in b for b in p.blocked))

    def test_big_sell_day_needs_human(self):
        pos = {"VTI": 100}                               # 100% US, target 60 -> must sell 40%
        p = run(pos, 0, profile=dict(PROFILE, account_type="ira"))
        self.assertTrue(any("needs a human" in b for b in p.blocked))

    def test_funds_outside_the_plan_are_left_alone(self):
        p = run({"VTI": 60, "TSLA": 10}, 0, prices=dict(PRICES, TSLA=200.0))
        self.assertNotIn("TSLA", [o.symbol for o in p.orders])
        self.assertTrue(any("TSLA" in n for n in p.notes))

    def test_targets_must_add_to_100(self):
        prof = copy.deepcopy(PROFILE); prof["classes"]["Bonds"]["target"] = 30
        with self.assertRaises(ValueError):
            run({}, 1000, profile=prof)

    def test_tiny_orders_skipped(self):
        p = run({"VTI": 60, "VXUS": 40, "BND": 25}, 10)
        self.assertEqual(p.orders, [])


class MovingOutOfStocks(unittest.TestCase):
    """Dad mostly owns individual stocks: losers go now, winners over 3 tax years, smallest gain first."""
    def setUp(self):
        self.prof = copy.deepcopy(PROFILE)
        self.prof["transition"] = {"enabled": True, "years": 3, "start_year": 2026}
        self.prof["limits"]["max_sell_pct_per_day"] = 100
        self.prices = dict(PRICES, AAPL=200.0, XOM=100.0, INTC=20.0)
        self.pos = {"AAPL": 100, "XOM": 100, "INTC": 500}          # $20k, $10k, $10k
        self.lots = [E.Lot("AAPL", 100, 50.0, date(2015, 1, 2)),     # big winner (75% gain)
                     E.Lot("XOM", 100, 80.0, date(2018, 1, 2)),      # small winner (20% gain)
                     E.Lot("INTC", 500, 40.0, date(2020, 1, 2))]     # loser (-50%)

    def plan(self, tstate=None, today=TODAY, prof=None):
        return E.plan(prof or self.prof, self.pos, 0, self.prices, self.lots, [], today, None, tstate)

    def test_off_by_default_leaves_stocks_alone(self):
        p = E.plan(PROFILE, self.pos, 0, self.prices, self.lots, [], TODAY)
        self.assertEqual(p.orders, [])
        self.assertTrue(any("left alone" in n for n in p.notes))

    def test_loser_sold_now_winners_one_third_smallest_gain_first(self):
        p = self.plan()
        self.assertFalse(p.blocked, p.blocked)
        sells = {o.symbol: o.dollars for o in p.orders if o.side == "sell"}
        self.assertAlmostEqual(sells["INTC"], 10_000, delta=1)                 # loser, all of it
        self.assertAlmostEqual(sells.get("XOM", 0) + sells.get("AAPL", 0), 10_000, delta=1)   # 1/3 of $30k winners
        self.assertAlmostEqual(sells["XOM"], 10_000, delta=1)                  # smallest gain per $ first
        self.assertNotIn("AAPL", sells)
        self.assertAlmostEqual(total_by_side(p, "buy"), 20_000, delta=1)       # proceeds invested in the plan
        self.assertGreater(p.harvested_loss, 9_000)
        self.assertEqual(p.transition_state["year"], 2026)

    def test_same_year_does_not_sell_more_winners(self):
        p1 = self.plan()
        self.pos = {"AAPL": 100}
        self.pos = {"AAPL": 100, "XOM": 0}                          # the sales went through (by bot or by hand)
        p2 = self.plan(tstate=p1.transition_state, today=TODAY + timedelta(days=30))
        self.assertEqual([o for o in p2.orders if o.side == "sell"], [])
        self.assertTrue(any("on track" in n for n in p2.notes))

    def test_next_year_and_last_year(self):
        self.pos = {"AAPL": 100}
        st = {"year": 2026, "budget": 10_000, "start_shares": {"AAPL": 100}, "cost_ps": {"AAPL": 50.0}, "gain_cap": 0}
        p = self.plan(tstate=st, today=date(2027, 1, 5))                       # 2 years left -> half
        self.assertAlmostEqual(sum(o.dollars for o in p.orders if o.symbol == "AAPL"), 10_000, delta=1)
        p = self.plan(tstate=p.transition_state, today=date(2028, 1, 5))       # final year -> all
        self.assertAlmostEqual(sum(o.dollars for o in p.orders if o.symbol == "AAPL"), 20_000, delta=1)

    def test_ira_sells_everything_at_once_no_tax(self):
        prof = copy.deepcopy(self.prof); prof["account_type"] = "traditional"
        p = self.plan(prof=prof)
        self.assertAlmostEqual(total_by_side(p, "sell"), 40_000, delta=1)
        self.assertEqual(p.est_tax, 0)

    def test_daily_limit_spreads_sales_and_keep_list(self):
        prof = copy.deepcopy(self.prof); prof["limits"]["max_sell_pct_per_day"] = 20
        prof["transition"]["keep"] = ["AAPL"]
        p = self.plan(prof=prof)
        self.assertFalse(p.blocked, p.blocked)
        self.assertNotIn("AAPL", [o.symbol for o in p.orders])
        self.assertLessEqual(total_by_side(p, "sell"), 0.2 * 40_000)

    def test_manual_sales_count_as_progress(self):
        p1 = self.plan()
        self.pos = {"AAPL": 100, "XOM": 50, "INTC": 0}                 # person sold only half of XOM's share by hand
        p2 = self.plan(tstate=p1.transition_state, today=TODAY + timedelta(days=7))
        self.assertAlmostEqual(sum(o.dollars for o in p2.orders if o.side == "sell"), 5_000, delta=1)

    def test_remembers_its_start_year(self):
        prof = copy.deepcopy(self.prof); prof["transition"].pop("start_year")
        self.pos = {"AAPL": 100}
        p = self.plan(prof=prof)                                           # 2026: 1/3
        self.assertEqual(p.transition_state["start_year"], 2026)
        p = self.plan(prof=prof, tstate=p.transition_state, today=date(2028, 1, 5))   # 2028 is the last year: all
        self.assertAlmostEqual(sum(o.dollars for o in p.orders if o.symbol == "AAPL"), 20_000, delta=1)

    def test_never_buys_the_old_stocks(self):
        p = self.plan()
        self.assertFalse(any(o.side == "buy" and o.symbol in self.pos for o in p.orders))


if __name__ == "__main__":
    unittest.main()


class TakingMoneyOut(unittest.TestCase):
    def test_raise_cash_sells_overweight_first_and_keeps_mix(self):
        pos = {"VTI": 70, "VXUS": 40, "BND": 25}          # 7000 / 2000 / 2000 -> US overweight
        p = E.raise_cash(PROFILE, pos, 0, PRICES, lots_for(pos, PRICES), 1500, TODAY)
        self.assertAlmostEqual(sum(o.dollars for o in p.orders), 1500, delta=1)
        by = {o.symbol: o.dollars for o in p.orders}
        self.assertGreaterEqual(by["VTI"], 1299)            # most from the overweight group
        after = {"US": 7000 - by.get("VTI", 0), "W": 2000 - by.get("VXUS", 0), "B": 2000 - by.get("BND", 0)}
        self.assertAlmostEqual(after["US"] / sum(after.values()), 0.60, delta=0.005)

    def test_raise_cash_uses_spare_cash_first(self):
        p = E.raise_cash(PROFILE, {"VTI": 60}, 2000, PRICES, [], 1500, TODAY)
        self.assertEqual(p.orders, [])

    def test_raise_cash_too_much(self):
        p = E.raise_cash(PROFILE, {"VTI": 10}, 0, PRICES, [], 50_000, TODAY)
        self.assertTrue(p.blocked)

    def test_raise_cash_prefers_loss_lot(self):
        pos = {"VTI": 30, "ITOT": 60, "VXUS": 40, "BND": 25}
        lots = [E.Lot("VTI", 30, 50, date(2020, 1, 1)), E.Lot("ITOT", 60, 60, date(2020, 1, 1))]  # VTI big gain, ITOT loss
        lots += lots_for({"VXUS": 40, "BND": 25}, PRICES)
        p = E.raise_cash(PROFILE, pos, 0, PRICES, lots, 1000, TODAY)
        self.assertEqual(p.orders[0].symbol, "ITOT")
        self.assertEqual(p.est_tax, 0)


class YearlyGainLimit(unittest.TestCase):
    """Settings -> Taxes -> "most taxable gain per year": sales past the limit wait; losses and IRAs are never limited."""
    # stocks have doubled since bought, so selling them is a taxable gain; bonds are way underweight
    POS = {"VTI": 90, "VXUS": 20, "BND": 5}                  # 9000 / 1000 / 400 -> US stocks far over target
    LOTS = [E.Lot("VTI", 90, 50.0, date(2024, 1, 2)), E.Lot("VXUS", 20, 25.0, date(2024, 1, 2)), E.Lot("BND", 5, 80.0, date(2024, 1, 2))]

    def plan_with(self, cap, so_far=0.0, account="taxable"):
        prof = copy.deepcopy(PROFILE)
        prof["account_type"] = account
        prof["rules"].update(max_gain_per_year=cap, gain_so_far=so_far)
        return run(self.POS, 0, lots=[E.Lot(l.symbol, l.qty, l.cost, l.bought) for l in self.LOTS], profile=prof)

    def gain_sold(self, p):
        return sum(o.dollars * 0.5 for o in p.orders if o.side == "sell" and o.symbol == "VTI")   # half of each VTI sale is gain

    def test_no_limit_rebalances_fully(self):
        p = self.plan_with(0)
        self.assertGreater(total_by_side(p, "sell"), 2500)

    def test_limit_caps_the_gain_taken(self):
        p = self.plan_with(500)
        self.assertLessEqual(self.gain_sold(p), 500 + 1)
        self.assertGreater(self.gain_sold(p), 400)
        self.assertTrue(any("yearly limit" in n for n in p.notes))

    def test_limit_already_used_this_year_sells_nothing_at_a_gain(self):
        p = self.plan_with(500, so_far=500)
        self.assertEqual(self.gain_sold(p), 0)

    def test_ira_ignores_the_limit(self):
        p = self.plan_with(500, account="roth")
        self.assertGreater(total_by_side(p, "sell"), 2500)


class CashCushion(unittest.TestCase):
    """The cash kept aside follows what the account is worth now, capped at the fixed amount."""
    def test_fixed_amount_without_percent(self):
        self.assertEqual(E.cash_reserve({"cash_reserve": 1000}, 50_000), 1000)

    def test_percent_of_current_value_with_cap(self):
        r = {"cash_reserve": 1000, "cash_reserve_pct": 1}
        self.assertEqual(E.cash_reserve(r, 1_000), 10)        # a $1,000 account keeps $10
        self.assertEqual(E.cash_reserve(r, 40_000), 400)
        self.assertEqual(E.cash_reserve(r, 900_000), 1000)    # never more than the cap

    def test_small_account_gets_invested(self):
        prof = copy.deepcopy(PROFILE)
        prof["rules"].update(cash_reserve=1000, cash_reserve_pct=1, min_trade=5)
        p = run({}, 1000, profile=prof)
        self.assertGreater(total_by_side(p, "buy"), 980)

    def test_a_few_cents_under_the_cushion_is_not_an_alarm(self):
        # Dec 17, 2026: a $1,000 account had been invested down to its 1% cushion ($10). It then grew, so 1% became a
        # few cents more than the $10 left, and a plan with no trades at all was stopped with "Buys would need more
        # cash than the account has" -- a "needs a look" alert to the owners and to the client, every day.
        prof = copy.deepcopy(PROFILE)
        prof["rules"].update(cash_reserve=1000, cash_reserve_pct=1, min_trade=5)
        p = run({"VTI": 6, "VXUS": 4, "BND": 2.5}, 10, profile=prof)   # 600/200/200 on target; cushion now $10.10
        self.assertEqual(p.blocked, [])
        self.assertEqual(p.orders, [])

    def test_fixed_cushion_a_dollar_short_is_not_an_alarm(self):
        prof = copy.deepcopy(PROFILE); prof["rules"]["cash_reserve"] = 1000
        p = run({"VTI": 60, "VXUS": 40, "BND": 25}, 999, profile=prof)
        self.assertEqual(p.blocked, [])
        self.assertEqual(p.orders, [])

    def test_under_the_cushion_a_swap_pays_for_itself(self):
        prof = copy.deepcopy(PROFILE); prof["rules"]["cash_reserve"] = 1000
        pos = {"VTI": 60, "VXUS": 40, "BND": 25}
        p = run(pos, 999, lots=lots_for(pos, dict(PRICES, VXUS=60.0)), profile=prof)   # VXUS is down $400
        self.assertEqual(p.blocked, [])
        self.assertIn(("IXUS", "buy"), {(o.symbol, o.side) for o in p.orders})
        self.assertLessEqual(total_by_side(p, "buy"), total_by_side(p, "sell") + 0.01)   # its own sale pays for it

    def test_still_stops_buys_with_money_that_isnt_there(self):
        for spare in (-0.10, 400.0):                       # under the cushion, and $400 spare
            p = E.Plan(orders=[E.Order("VTI", "buy", 500.0, "test")])
            E.safety(PROFILE, p, 10_000, spare, {}, PRICES)
            self.assertTrue(any("no borrowing" in b for b in p.blocked), spare)

    def test_cash_below_zero_still_needs_a_look(self):
        p = run({"VTI": 60, "VXUS": 40, "BND": 25}, -50)
        self.assertTrue(any("below zero" in b for b in p.blocked), p.blocked)


class EaseIn(unittest.TestCase):
    """"Ease in over 6 months" (#490)."""
    def prof(self, start, amount=12000):
        p = copy.deepcopy(PROFILE); p["rules"].update(cash_reserve=1000, cash_reserve_pct=1, min_trade=25)
        p["ease"] = {"amount": amount, "months": 6, "start": start}
        return p

    def test_schedule(self):
        w = lambda y, m, d, start="2027-01-31": E.ease_waiting(self.prof(start), date(y, m, d))
        self.assertEqual([w(2027, 1, 30), w(2027, 1, 31), w(2027, 2, 27), w(2027, 2, 28), w(2027, 3, 30), w(2027, 3, 31)],
                         [10000, 10000, 10000, 8000, 8000, 6000])          # the 31st: short months use their last day
        self.assertEqual([w(2027, 6, 29), w(2027, 6, 30), w(2030, 1, 1)], [2000, 0, 0])
        self.assertEqual(w(2027, 1, 15, "2026-11-15"), 6000)               # over New Year
        for bad in ({}, None, {"amount": "x"}, {"amount": 5, "months": 6, "start": "soon"}):
            self.assertEqual(E.ease_waiting({"ease": bad}, date(2027, 1, 1)), 0)

    def test_buys_a_sixth_then_waits(self):
        p = run({}, 12000, profile=self.prof(TODAY.isoformat()))
        self.assertEqual(p.blocked, [])
        self.assertAlmostEqual(total_by_side(p, "buy"), 12000 / 6 - 120, delta=1)   # less the 1% cushion
        self.assertTrue(any("Easing in: $10,000" in n for n in p.notes), p.notes)
        spent = {"VTI": 12, "VXUS": 8, "BND": 5}                          # that part invested, on target
        p = run(spent, 10120, profile=self.prof(TODAY.isoformat()))
        self.assertEqual((p.orders, p.blocked), ([], []))

    def test_new_money_is_invested_right_away(self):
        p = run({"VTI": 12, "VXUS": 8, "BND": 5}, 11120, profile=self.prof(TODAY.isoformat()))
        self.assertAlmostEqual(total_by_side(p, "buy"), 1000, delta=15)
        self.assertEqual(total_by_side(p, "sell"), 0)

    def test_taking_cash_out_never_sells_funds_to_refill_it(self):
        for cash in (0, 60, 900):
            p = run({"VTI": 12, "VXUS": 8, "BND": 5}, cash, profile=self.prof(TODAY.isoformat()))
            self.assertEqual((p.orders, p.blocked), ([], []), cash)

    def test_done_or_off_is_the_same_as_never_on(self):
        off = self.prof("2020-01-01"); plain = copy.deepcopy(off); plain.pop("ease")
        self.assertEqual(run({}, 12000, profile=off).orders, run({}, 12000, profile=plain).orders)


class AfternoonDeposits(unittest.TestCase):
    """#281: the afternoon check invests only the new money: no selling, no tax-loss swaps, other cash left alone."""
    def drifted(self):
        return {"VTI": 90, "VXUS": 20, "BND": 10}               # 9000 / 1000 / 800: US stocks far over its 60%

    def test_full_check_sells_to_rebalance(self):
        p = run(self.drifted(), 500)
        self.assertGreater(total_by_side(p, "sell"), 0)

    def test_afternoon_check_only_buys_and_only_the_new_money(self):
        prof = copy.deepcopy(PROFILE); prof["rules"]["invest_only"] = 300
        p = run(self.drifted(), 500, profile=prof)               # $500 cash, of which $300 came in since the morning
        self.assertFalse(p.blocked)
        self.assertEqual(total_by_side(p, "sell"), 0)
        self.assertLessEqual(total_by_side(p, "buy"), 300 + 0.01)
        self.assertGreater(total_by_side(p, "buy"), 0)
        self.assertTrue(all("Invest cash" in o.reason for o in p.orders))
        self.assertTrue(any("Afternoon check" in n for n in p.notes))

    def test_afternoon_check_never_harvests_losses(self):
        prof = copy.deepcopy(PROFILE); prof["rules"]["invest_only"] = 300
        pos = {"VTI": 60, "VXUS": 40, "BND": 25}
        p = run(pos, 300, lots=lots_for(pos, PRICES, cost_mult=1.5), profile=prof)   # VTI etc. down a third: a full check would swap
        self.assertEqual(total_by_side(p, "sell"), 0)
        self.assertFalse(any("harvest" in o.reason.lower() for o in p.orders))

