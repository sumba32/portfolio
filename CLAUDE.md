# Ballastline: guide for anyone working on this repo (people, Claude, ChatGPT/Codex)

Ballastline is a long-term investing app: clients answer risk questions, get a stock/bond mix, and a bot keeps their
account on that mix (rebalancing, tax-aware, approve-every-trade option). **Practice money only right now.** No real
money moves until the company is a registered investment adviser.

## How it fits together
- `index.html`: the whole client + admin app (one file, no build step). Hosted on GitHub Pages: https://sumba32.github.io/portfolio/
- `sw.js`: offline cache. **Bump the `pf-vN` version** whenever you change the app, or phones keep the old one.
- `bot/portfolio_bot/`: the Python bot. `cloud_run.py` is one run; `engine.py` decides trades; `cloud_sync.py` talks to the database.
- `.github/workflows/bots.yml`: runs the bot on GitHub every 15 min on weekdays (every ~3 h otherwise) and deploys the site.
- Database: Supabase (accounts, client answers, portfolios, commands, alerts). SQL files are in `bot/*.sql`.
- Clients only ever see their own data (row-level security). Admin powers need a two-step code.

## Rules
1. **Never put keys, passwords or tokens in the repo.** They live in GitHub → Settings → Secrets, and in Supabase.
2. **Practice money only.** Don't add real-money trading, and don't publish performance claims or "beats the market" copy.
3. **Run the tests before pushing:** `cd bot && python -m pytest -q portfolio_bot` (should all pass).
4. Pushing to `main` changes the live app and the live bot. For anything big, use a branch + pull request so the other person reviews it.
5. Plan rules (the stock/bond mix) were chosen by backtest (`bot/research/plan_rules_test.py`). Re-run it before changing them.
6. Keep wording plain: clients aren't finance people.

## Owners
Sam (owner) and partner. Ask in the group chat before changing billing, plan rules, security or email settings.
