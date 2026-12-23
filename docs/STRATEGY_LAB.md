# Strategy Lab (admins only, practice money)

**What it is:** seven practice accounts with $100,000 each, run side by side on live prices. Four are 90% stocks run
different ways; three try a different mix (all-weather, a small bitcoin slice, and only an S&P 500 fund).
Admin → Bots → **Start the Strategy Lab**. Only staff can see them (they're `test_lab_*` accounts, like test
clients, and "Remove all test clients" removes them too). Nothing here is offered to clients, and no result here
is a promise or an advertisement.

| Account | What it does | Why test it |
|---|---|---|
| Lab: standard | The same plan clients get (60% US, 30% world, 10% bonds, 10-point band) | The yardstick |
| Lab: trend rule | Same mix, but a stock group waits in bonds while its main fund is below its 10-month average (`bot/portfolio_bot/lab.py`) | History says it cuts crashes a lot; the extra return is uncertain |
| Lab: small-value tilt | Part of each stock group in small, cheap companies (AVUV, AVDV) | Academic research finds small "value" companies have earned more over long periods, with long dry spells |
| Lab: dual momentum | Each month, all the stock money goes to US or world stocks, whichever gained more over the last 12 months, but only if that beat cash (BIL); otherwise it waits in bonds | Gary Antonacci's published rule; like the trend rule it aims to dodge long crashes, and it also leans into the stronger market |
| Lab: all-weather mix | 30% US stocks, 40% long Treasuries, 15% mid Treasuries, 7.5% gold, 7.5% commodities | Ray Dalio's idea of a mix that holds up in any economy. Expect smaller drops and a lower long-run return than 90% stocks |
| Lab: standard + 5% bitcoin | The standard plan with 5% in a spot bitcoin fund (IBIT) | Tests whether a small, very volatile slice helps or hurts. Bitcoin has fallen more than 70% several times |
| Lab: S&P 500 fund only | Everything in one S&P 500 fund (SPYM, 0.02% a year), the default in Trump Accounts, the government's investing accounts for kids | Shows what we'd gain or lose by skipping world stocks and bonds. All stocks means the biggest drops: a fund like this fell about 55% in 2007-09 |

The trend and momentum rules can move most of an account in one day, so lab accounts (only) have the daily sell
limit and per-order limit raised to 100%. Otherwise the normal safety limits (35% a day, 60% an order) would hold
those trades for a human look forever. Client accounts keep the normal limits.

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
toward clients after the owners decide, with a re-run of the backtest and a plain-words explanation (AGENTS.md:
plan-rule changes need a backtest).
