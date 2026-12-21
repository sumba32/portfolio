"""Read-only review of an existing portfolio (#370). Sam's case: $100k with $40k of protected stock and $60k managed
at 60/40 is 76% stocks all together. Plus mixed lots, missing basis, a protected plan fund, no price, and an IRA."""
import unittest
from datetime import date

from portfolio_bot import engine as E
from portfolio_bot.review import review_existing

TODAY = date(2026, 12, 20)
PROFILE = {"account_type": "taxable", "classes": {
    "US stocks": {"target": 40, "funds": ["VTI", "ITOT"]}, "World stocks": {"target": 20, "funds": ["VXUS", "IXUS"]},
    "Bonds": {"target": 40, "funds": ["BND", "AGG"]}}}
PRICES = {"VTI": 100.0, "VXUS": 50.0, "BND": 80.0, "AAPL": 200.0}
POS = {"VTI": 240, "VXUS": 240, "BND": 300, "AAPL": 200}          # $24k + $12k + $24k managed (60/40) + $40k AAPL
LOTS = [E.Lot("VTI", 240, 90.0, date(2024, 3, 1)), E.Lot("VXUS", 240, 55.0, date(2024, 3, 1)), E.Lot("BND", 300, 82.0, date(2024, 3, 1)),
        E.Lot("AAPL", 150, 120.0, date(2020, 5, 1)), E.Lot("AAPL", 50, 230.0, date(2026, 9, 1))]   # long- and short-term AAPL


class SamsCase(unittest.TestCase):
    def test_managed_60_40_is_76_percent_stock_all_together(self):
        r = review_existing(PROFILE, POS, PRICES, LOTS, TODAY, stock_cap=60, keep=["AAPL"])
        self.assertEqual((r["total"], r["managed"], r["outside"], r["protected"]), (100000, 60000, 40000, 40000))
        self.assertEqual((r["managed_stock_pct"], r["combined_stock_pct"]), (60.0, 76.0))
        self.assertTrue(r["over_cap"])
        self.assertIn("76.0% stocks, above the 60% the client's answers allow", r["flags"][0])

    def test_within_the_cap_is_not_flagged(self):
        r = review_existing(PROFILE, POS, PRICES, LOTS, TODAY, stock_cap=80, keep=["AAPL"])
        self.assertFalse(r["over_cap"])
        self.assertFalse(any("allow" in f for f in r["flags"]))

    def test_mixed_lots_and_gains_with_known_basis(self):
        r = review_existing(PROFILE, POS, PRICES, LOTS, TODAY, keep=["AAPL"])
        self.assertEqual(r["mixed_terms"], ["AAPL"])
        self.assertEqual(r["gains_if_sold"]["AAPL"], 150 * 80 + 50 * -30)        # $12,000 long-term gain, $1,500 short-term loss
        self.assertEqual(r["gains_if_sold"]["VXUS"], -1200.0)


class Unknowns(unittest.TestCase):
    def test_missing_basis_is_unknown_not_zero(self):
        lots = [l for l in LOTS if l.symbol != "AAPL"] + [E.Lot("AAPL", 120, 120.0, date(2020, 5, 1))]   # 80 of 200 shares unknown
        r = review_existing(PROFILE, POS, PRICES, lots, TODAY, keep=["AAPL"])
        self.assertEqual(r["missing_basis"], ["AAPL"])
        self.assertNotIn("AAPL", r["gains_if_sold"])
        self.assertIn("AAPL", r["unknown_gain"])

    def test_protected_fund_that_is_also_in_the_plan(self):
        r = review_existing(PROFILE, POS, PRICES, LOTS, TODAY, keep=["vti", "AAPL"])
        self.assertEqual(r["overlap"], ["VTI"])
        self.assertTrue(any("rebalancing could sell them): VTI" in f for f in r["flags"]))

    def test_no_price_is_left_out_and_said(self):
        r = review_existing(PROFILE, dict(POS, XYZ=10), PRICES, LOTS, TODAY)
        self.assertEqual(r["unpriced"], ["XYZ"])
        self.assertEqual(r["total"], 100000)

    def test_retirement_account_has_no_tax_estimates(self):
        r = review_existing(dict(PROFILE, account_type="roth"), POS, PRICES, LOTS, TODAY)
        self.assertFalse(r["taxable"])
        self.assertEqual((r["gains_if_sold"], r["unknown_gain"]), ({}, []))
        self.assertTrue(any("aren't taxed" in f for f in r["flags"]))

    def test_empty_account(self):
        r = review_existing(PROFILE, {}, PRICES, [], TODAY, stock_cap=60)
        self.assertEqual((r["total"], r["combined_stock_pct"], r["over_cap"]), (0, None, False))


class ReadOnly(unittest.TestCase):
    def test_it_changes_nothing_it_is_given(self):
        import copy
        args = (copy.deepcopy(PROFILE), dict(POS), dict(PRICES), list(LOTS))
        review_existing(*args, TODAY, stock_cap=60, keep=["AAPL"])
        self.assertEqual(args, (PROFILE, POS, PRICES, LOTS))


if __name__ == "__main__":
    unittest.main()
