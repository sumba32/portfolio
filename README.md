# Portfolio Command

The client app for an automated long-term investing service. **Demo mode:** practice money only; nothing here opens an account or moves money.

- `index.html` is the client app: sign-up, risk questions, personal plan, agreements, funding, home, plan, activity, documents, billing, settings, help. Install it from the browser with "Add to Home Screen".
- `view/` holds the live practice portfolio, republished by the bot after every weekday check: the read-only dashboard, `data.json` (read by the app), monthly statements and tax reports.

## Running the bots (no PC needed)

- `bot/portfolio_bot/` is the bot. `.github/workflows/bots.yml` runs it on GitHub's servers: every 15 minutes on weekdays from about 5 AM to 3 PM Pacific, and every few hours otherwise. Each run loads the bots' saved files from the database, makes practice accounts for new clients, carries out commands sent from the app, runs the morning check when it's due, trades approved plans, then saves everything back.
- Runs never overlap. If GitHub starts a run late or skips one, the next run catches up, because a check stays due until it has happened that day.
- Secrets live in GitHub (Settings → Secrets and variables → Actions), never in this repo: `PORTFOLIO_SUPABASE_SECRET` (required), `PORTFOLIO_NTFY_TOPIC`, `PORTFOLIO_ALPACA_KEY_ID` / `PORTFOLIO_ALPACA_SECRET_KEY` (optional backup prices).
- The site is deployed by the same workflow, so Settings → Pages → Source must be **GitHub Actions**.
- Admin → System in the app shows the last run, failures, and a switch to pause all trading.
