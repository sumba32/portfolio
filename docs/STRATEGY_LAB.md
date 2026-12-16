# Strategy Lab (admins only, practice money)

**What it is:** three practice accounts with $100,000 each, all 90% stocks, run three ways on live prices.
Admin → Bots → **Start the Strategy Lab**. Only staff can see them (they're `test_lab_*` accounts, like test
clients, and "Remove all test clients" removes them too). Nothing here is offered to clients, and no result here
is a promise or an advertisement.

| Account | What it does | Why test it |
|---|---|---|
| Lab: standard | The same plan clients get (60% US, 30% world, 10% bonds, 10-point band) | The yardstick |
| Lab: trend rule | Same mix, but a stock group waits in bonds while its main fund is below its 10-month average (`bot/portfolio_bot/lab.py`) | History says it cuts crashes a lot; the extra return is uncertain |
| Lab: small-value tilt | Part of each stock group in small, cheap companies (AVUV, AVDV) | Academic research finds small "value" companies have earned more over long periods, with long dry spells |

## What the history test found (Dec 15, 2026)
`bot/research/rebalance_test.py` and `bot/research/trend_test.py`, US stocks and bonds 1871–2026, every 30-year
window (1,511 of them), after inflation:

- **Rebalancing band:** keep 10 points. Tighter bands didn't earn more at the same risk; they traded more and paid more tax.
  Monthly deposits do most of the rebalancing for free.
- **Trend rule:** the worst drop fell from about −75% to about −45%. The extra return looked huge (12.2x vs 6.8x) when
  acting the month after the signal, but almost vanished (6.7x vs 6.8x) when acting two months after. The old data
  uses monthly *average* prices, which flatters trend rules. So: real crash protection, unproven extra return, and
  more tax in a taxable account. That's why it's in the Lab and not in client plans.

## How to judge the Lab
Give it years, not weeks. Look at how far each one falls in a bad stretch, not only the total. A strategy only moves
toward clients after the owners decide, with a re-run of the backtest and a plain-words explanation (CLAUDE.md:
plan-rule changes need a backtest).
