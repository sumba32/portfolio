# Ballastline: project guide (for people, Claude, and ChatGPT/Codex)

Read this first. It's the shared memory of the project.

## What it is
Ballastline is a long-term investing app for everyday people. A client answers 17 questions, gets a stock/bond mix,
and a bot keeps their account on that mix: rebalancing, tax-aware selling, a mix that changes with age, and an
"ask me first" option where nothing trades without their OK.

**Status: test version, practice money only.** Every account is pretend money with real prices. Nothing real is
bought or sold. Real money needs (1) the company registered as an investment adviser (California: Form ADV via IARD,
Series 65 for the owner) and (2) a brokerage API. **Don't build real-money trading** until the owners say both are done.

- Live app: https://sumba32.github.io/portfolio/ (installable on phones: Share → Add to Home Screen)
- Owners: Sam (the owner account in the app is set by email in the database, `owner_email()`) and his partner Ethan.
- Company: the owners' LLC, doing business as Ballastline (planned).
- The people running this don't code. Explain things in plain words, give exact clicks, and do the work yourself where you can.

## How it fits together
```
phone/browser ──> index.html (GitHub Pages) ──> Supabase (accounts, answers, portfolios, commands, alerts)
                                                    ^            |
GitHub Actions (every 15 min weekdays) ─> bot ──────┘            └─ instant wake-up: a new command or a newly funded
  loads its files from Supabase, runs checks/trades,                client makes Supabase start a GitHub run right away
  saves files back, emails clients, deploys the site
```
| Path | What it is |
|---|---|
| `index.html` | The whole client + admin app. One file, no build step. Uses `vendor/supabase-*.js`. |
| `sw.js` | Offline cache. **Bump `pf-vN` every time you change the app** (`python bot/bump_sw.py` does it safely: main's number + 1, only on the version line), or phones keep the old version. |
| `app.webmanifest`, `view/icon*.png` | App name and icon for "Add to Home Screen". |
| `view/` | Read-only public dashboard of the example practice portfolio. Rebuilt by the bot. |
| `bot/portfolio_bot/cloud_run.py` | One bot run (the entry point GitHub calls). |
| `bot/portfolio_bot/engine.py` | Decides trades (bands, taxes, wash sales, safety limits). |
| `bot/portfolio_bot/run_portfolio.py` | The daily check and placing approved trades. |
| `bot/portfolio_bot/cloud_sync.py` | Talks to Supabase: commands, snapshots, clients, test clients, saved files. |
| `bot/portfolio_bot/mailer.py` | Client emails (trade alerts, opt-in weekly summary, monthly statements) via Gmail. |
| `bot/portfolio_bot/brokers.py` | Practice broker + prices. Yahoo (real-time for US-listed funds) first, Alpaca's free exchange feed (IEX) as backup and second opinion. Every price carries its time and source (`QUOTE_INFO`); a stale price, or Yahoo and the exchange more than 1% apart (`AGREE_PCT`), blocks that day's trades (`price_problems`). `cloud_run.reprice_plans` re-values every account about every 15 min while the market is open, once after the close, and once in the evening for mutual funds. |
| `bot/*.sql` | Database setup. `supabase_cloud_upgrade.sql`, then `supabase_instant.sql`, then `supabase_schedule.sql` (the database's alarm clock for the bots), then `supabase_oversight.sql` (Admin → More → Oversight: trade reviews, complaints, email log, access review), then `supabase_waitlist.sql` (the `#waitlist` page and Admin → Waitlist), then `supabase_records.sql` (records we must keep: private staff notes, the signature log, legal holds), then `supabase_monthly_check.sql` (the monthly security self-check the bot runs and pings the owners about; also stops signed-out visitors reading the owner's email). Then `supabase_rewards.sql` (invite links and fee-free-month rewards, #145), then `supabase_push_test.sql` (clients can ask the bot for a real test notification, rate-limited), then `supabase_payday.sql` (Payday Split: clients add practice money to their own account, 10 a day max), then `supabase_crews.sql` (crew-plan interest list columns on the waitlist, #191), then `supabase_request_ids.sql` (an ID number on every command and request, each kept only once, #245). Safe to run again after it changes. |
| `bot/research/plan_rules_test.py` | The backtest that chose the plan rules. |
| `bot/tests_app/app_test.py` | Browser test of the whole app against a fake database. |
| `.github/workflows/bots.yml` | Schedule, secrets, and site deploy. |
| `.github/workflows/checks.yml` | Runs both tests on every pull request and after every merge. |
| `.github/workflows/auto-merge.yml` | Turns on auto-merge for every ready (non-draft) pull request, and turns it back on after each new push (#115). To hold one back, mark it as a draft. |
| `.github/workflows/claude.yml`, `claude-review.yml` | `@claude` in issues/pull requests, and Claude reviewing Codex's pull requests (secret `CLAUDE_CODE_OAUTH_TOKEN`, Ethan's plan). |
| `.github/workflows/idea-alerts.yml` | Phone ping for every new `idea` issue. |
| `.github/workflows/owner-alerts.yml` | Labels pull requests that need an owner (`owner-action`) and pings their phones. |
| `.github/ISSUE_TEMPLATE/` | Bug, feature, quick-idea and incident-report forms for new issues. |
| `.github/release.yml`, `.github/dependabot.yml` | How weekly release notes are grouped; weekly updates of building blocks. |
| `legal/*.html`, `legal/changes.json` | The agreements and disclosures clients sign. **Any edit to a signed document's page changes its fingerprint, so every client who signed it is asked to sign again** (Home card + `#resign`, #114). Bump its `doc-version`, add a plain "what changed" entry to `legal/changes.json` (the client agreement needs an `effective` date at least 30 days out, and an email notice: owners), and ask the owners first. |
| `vendor/fonts/` | Self-hosted fonts (the content security policy blocks font sites): Figtree for text, Bricolage Grotesque for headlines and big numbers (SIL Open Font License files next to them). The "type and motion layer" at the end of the `<style>` block and the motion code near the end of the script add scroll reveals, the counting portfolio value, tap ripples and pop-ins. Page changes go through `fxGo()` (the hashchange handler): the new page washes in behind a wave edge (view transitions; `route()` returns a promise for it), and the tab highlight slides (`fxTabInk`). Pop-ups rise like a sheet on phones; drop-downs slide open. Shapes (same layer): the portfolio card ends in a wave, client cards have one tight corner, stat boxes inside cards are open numbers, Learn is a dashed route, and three cards carry a light drawing (`.nextAction`, `.crash`, `.milestone`). All motion switches off with "reduce motion". |
| `docs/PATH_A.md` | Path A (Ballastline for advisers, #78) Gate 0 kit: the lawyer question, the adviser-call script and notes template, and a price menu with published competitor prices. No Path A code until Gate 0 is done. |
| `docs/SIGN_IN_OPTIONS.md` | Sign in with Google (Apple/Microsoft later): owner setup clicks. Buttons (`OAUTH` in `index.html`) show only for providers switched on in Supabase (read from its public `/auth/v1/settings`); Google sign-ups are asked their state first (`about`); invite-only mode refuses new Google sign-ups with a plain message (`oauthError`). |
| `docs/STRATEGY_LAB.md`, `bot/portfolio_bot/lab.py`, `bot/research/rebalance_test.py`, `trend_test.py` | Strategy Lab (admins only, practice money): Admin → Bots → Start the Strategy Lab makes 6 `test_lab_*` accounts ($100k each: standard, trend rule, small-value tilt, dual momentum, all-weather, 5% bitcoin) scored side by side; pressing it again adds only missing ones. A profile with `"trend"` has its stock groups moved to Bonds while below their 10-month average (completed months only); `"trend": {"kind": "dual_momentum"}` puts all stock money in the 12-month leader if it beat cash (BIL), else Bonds. Lab accounts only have the sell limits at 100% (`LAB_LIMITS`), since those rules move most of the account at once. Research behind it and the 10-point band. Never offered to clients without an owner decision and a backtest. |
| `payday()` in `index.html`, `push.tax_due`, `bot/supabase_payday.sql` | Payday Split (#187), for uneven pay: a client splits each payment into taxes (30% default when nothing was withheld, or the share `taxShare()` estimates from filing status, state, yearly profit and any W-2 pay: federal and California tables in `TAX_YEARS` / `CA_TAX`, update them each fall; the app test checks every bracket against the printed IRS/FTB amounts), a cushion for slow months (until their goal), investing (one tap adds it as practice money) and spending. Saved in `settings.payday` (`log`, `paid`, `cushGoal`, `est`). Shows the tax set aside for the next IRS estimated tax date (weekends, King Day and DC Emancipation Day move it; same rules in `taxDue()` and `push.tax_due`) and the bot sends a `pushTax` reminder a week before. Rules of thumb, labeled on screen; not tax advice. Sign-up's monthly question can also be answered as **a share of each payment** (#262): `quiz.pay` = `{kind: "share", low, high, share}` (a slow and a good month's pay, % invested), and `quiz.monthly` is then the slow month's share, so every estimate counts the slow month (`payRange()`, `setMonthly()`). After 3 full months with payments, the Plan tab offers the real numbers (`payReal()`). The income answer "It goes up and down" (`uneven`) gets the same 60% cap as "Uncertain or none" until the owners pick a rule with a backtest. |
| `crews()` in `index.html`, `bot/supabase_crews.sql` | "A retirement plan for your crew" (#191), public page `#crews`: explains California's rule (every employer with 1+ employee offers a plan or uses CalSavers) and collects interested shop owners on the waitlist (`kind` = `crew`, business, crew size, what they do now). Nothing is offered: no plan exists yet. Building one needs SEP/SIMPLE IRA support from the broker (Alpaca's docs confirm only Traditional and Roth), payroll links and a lawyer's OK. No "free" wording (#193). |
| `IDEAS.md` | The shared ideas list (owners + all AIs). Ideas aren't decisions: build one only when an owner says so, make it an issue first, and **delete its line in the same pull request that finishes it** (or when an owner drops it). Not published on the site. |
| `docs/BRAND.md` | Brand and launch kit (#49): bios, colors, social account setup, what we post and never post, the waitlist. |
| `REWARDS` in `index.html`, `bot/supabase_rewards.sql`, `legal/rewards.html` | Rewards (#145): 1 fee-free month each when an invited friend finishes setting up (max 6 a year from invites; at launch only once the friend funds a real account), 1 for finishing every Learn lesson with its quick check right. Smaller from 2027-01-15; anything finished earlier keeps the old 6/12/3 (`REWARDS.before`). Kept for when real accounts open. The database works out what's earned (`my_rewards`, `rewards_for`); invites are recorded only by `claim_referral`. Keep the three in step; changing the amounts is an owner decision. |
| `learn.json` | The Learn tab's lessons (#48), in plain words: Ethan picks topics and tone. Education only, no promises about returns. Each lesson: `id`, `title`, `minutes`, `summary`, `parts` (heading + paragraphs; `**bold**`, lines starting `- ` become a list) and an optional one-question `check`. |
| `beta.json`, `docs/TESTERS.md` | Tester program (#51): the welcome card, feedback questions and monthly "what we changed because of you" note (words only, Ethan owns them), and how to run the test group. |
| `docs/NOTIFICATIONS.md` | Phone notifications (web push): what gets one, the wording, where devices are saved, what the bot sends. |
| `docs/PLAYBOOK.md`, `docs/ETHAN_SETUP.md` | The owners' plain-words team playbook and Ethan's setup guide. Keep them true when the process changes. |
| `DECISIONS.md`, `SECURITY.md` | Owners' decisions (don't undo without asking); how to report a security problem. |
| `.github/workflows/token-check.yml` | Daily: warns the owners (phone ping + one `owner-action` issue) 14 and 3 days before a token expires, then daily (#62). `PORTFOLIO_GH_TOKEN`'s date comes from GitHub; for the wake token and the Claude key, set repository variables `WAKE_TOKEN_EXPIRES` / `CLAUDE_TOKEN_EXPIRES` (YYYY-MM-DD). Also tries `PORTFOLIO_DB_URL` with `select 1` (#259): if it fails, one ping and one `owner-action` issue (closes itself once it works); `owner-check.yml` mentions it on database pull requests. |
| `.github/workflows/codeql.yml`, `bot/security_check.sql`, `docs/SECURITY_CHECKLIST.md` | Security: GitHub code scanning on every pull request and weekly; a read-only database self-check the bot runs on the first morning of each month (`cloud_run.monthly_security`, needs `supabase_monthly_check.sql`) and pings the owners about; the settings only owners can turn on. The site build (`build_site.harden`) swaps `'unsafe-inline'` in the app's script rule for fingerprints of its own inline scripts and adds a policy to `view/`, and the app test runs again on that built site. **Never add inline `onclick=` handlers or `eval`: they're blocked on the live site.** |
| `.github/workflows/owner-check.yml` | Holds risky pull requests until an owner adds `owner-approved` (#4). When it holds one, its `tell-owners` job pings both owners once (loud ntfy "Approve PR #N?" + a comment mentioning @sumba32 and @ethangbell1). |
| `.github/workflows/keep-current.yml` | Brings waiting pull requests up to date with `main` so they're retested. |
| `bot/portfolio_bot/team_board.py`, Admin → More → Team | The team board: right before each site upload, `bots.yml` writes `team.json` (open pull requests and where each stands, what's waiting on the owners (including a finished draft that says "Needs owner-approved: yes", passes its tests and is only held by the owner check), this week, queue by worker, ideas, milestones with progress, recently shipped, releases, and "worth a look": two workers' open pull requests changing the same function in `index.html` or nearby lines elsewhere, plus claimed issues with no pull request and nothing new for 2 days) with GitHub's read-only token; `renderTeam()` shows it in Admin → More → Team. Milestones: 1 · Testing phase (to Mar 31, 2027), 2 · Ready to launch, 3 · Real money. Put each new issue in a milestone when it clearly belongs to one. |
| `bot/portfolio_bot/robots.py`, `report_card.py` | Robot testers (#232): Admin → Bots → Robot testers adds 20 `test_robot_*` practice clients with everyday money lives (paid weekly, tips, salary, seasonal, invoices, a retiree's monthly paycheck; some get nervous and pause in drops). Each lives one day per day (`robot.json`, logged in `robot.csv`), seeded so reruns don't double a payday. `apply_command` now records approve/reject in `decisions.csv`. On the 1st after 9 AM, `report_card.monthly` grades every `test_*` account on behavior (on plan, no errors, "Ask me first" respected, kept up with the never-traded twin) → Admin alert + owners' ping + `logs/portfolio/report_cards.md`. "Report card now" makes one for the month so far. Admin → Bots → **Test results** (#287, `renderTests()`) lists every `test_*` account best to worst: put in, worth now, profit (`profitOf`) and "against doing nothing" (the never-traded twin, shown after 60 market days), with All / Test clients / Robots / Strategy Lab buttons; tap one for its chart, last trades and what it's doing now. Today shows a one-line summary (`testSummary()`). |
| `.github/workflows/apply-sql.yml` | After a merge that adds or changes `bot/supabase_*.sql`, runs those files on the live database, only if the pull request had `owner-approved`, and pings the owners with the result. |

## Key facts
- **Schedule:** every 15 min, weekdays ~5 AM–3 PM Pacific; every ~3 h otherwise. Supabase's pg_cron starts these runs
  (`supabase_schedule.sql` → `wake_bots()`), because GitHub's own timer never fired on this repo; the bots.yml schedule stays as a backup.
  If the `github_wake_token` in the Supabase Vault expires, scheduled runs AND instant wake-ups stop: renew it before it expires. `token-check.yml` warns ahead of time once `WAKE_TOKEN_EXPIRES` is set. The bot's clock is `America/Los_Angeles`.
  Daily check after 7:15 AM. A check stays "due" until it happens that day, so late or skipped GitHub runs catch up.
- **Where the bots' memory lives:** Supabase table `bot_files` (profiles, state, trades, logs). Runners are stateless.
  `app_settings.runner` = `cloud` (normal) or `pc` (Sam's old PC setup; `move_to_cloud.bat` / `move_to_pc.bat` switch).
- **Database tables:** `profiles` (role: client/admin/owner), `client_data` (answers, plan, settings), `portfolios`
  (snapshot per bot), `commands` (app → bot), `alerts`, `requests`, `bot_runs`, `app_settings`, `invites`, `audit`; records that can't be edited: `client_notes`,
  `signatures` (what each client signed: version + SHA-256 of the exact text), `legal_holds` (while on, the database refuses to delete that client).
  Row-level security everywhere: clients see only their own rows. Admin powers need a two-step code (aal2).
- **Client bots:** made automatically when a client funds their practice account (`client_<id>` profiles, max 30).
  Admin → Bots → Test clients makes/removes 10 pretend clients (`test_*`, no logins, no emails).
- **Plan rules** (in `mixFor` in `index.html`): need from the timeline (90% stocks until 20 years out, 60% at
  retirement, rising to 80% over the first 10 retired years), lowered by capacity caps (money needed soon, no
  emergency fund, unsteady income, "keep what I have") and comfort caps (crash answers). The lowest wins. A third of
  stocks are international. Re-figured from the client's age each time they open the app. Chosen by testing 84 paths
  on 1871–2026 data; **re-run the backtest before changing them** and explain the result in plain numbers.
- **Fees (planned, not charged; decided Dec 15, 2026, #192):** $3 a month or 0.25% a year, whichever is more, never more than $1,400 a year, billed quarterly. No deposit conditions (uneven pay is who we serve). The app and legal pages still show the old wording until launch.
- **Secrets** (names only; values live in GitHub → Settings → Secrets → Actions, never in the repo):
  `PORTFOLIO_SUPABASE_SECRET`, `PORTFOLIO_SMTP_USER`, `PORTFOLIO_SMTP_PASSWORD`, optional `PORTFOLIO_NTFY_TOPIC`,
  `PORTFOLIO_ALPACA_KEY_ID`, `PORTFOLIO_ALPACA_SECRET_KEY`, `PORTFOLIO_PUSH_PRIVATE_KEY` (phone notifications, private half), `CLAUDE_CODE_OAUTH_TOKEN` (Ethan's Claude plan, for @claude; renew with `claude setup-token` when it expires), `PORTFOLIO_DB_URL` (Supabase → Connect → Session pooler connection string with the database password; used by `apply-sql.yml`, and tried daily by `token-check.yml`), `PORTFOLIO_GH_TOKEN` (GitHub token, this repo only:
  Contents, Pull requests and Workflows read/write; used by auto-merge and keep-current). The Supabase publishable key in `index.html` is public by design.
- **Email:** sign-up emails go through Supabase's SMTP settings (Gmail `ballastline.app@gmail.com` + app password);
  bot emails use the SMTP secrets above. Error "535 Username and Password not accepted" = wrong username or app password.

## Rules
1. **Never put keys, passwords, tokens, account numbers, or the dashboard key in the repo or the site.** The site
   build refuses to publish if it finds forbidden strings (`build_site.FORBIDDEN`). Don't weaken that check.
2. **Practice money only.** No real trading, no performance promises, no "beats the market" claims, no
   testimonials. The site must keep saying it's a test version and not a registered adviser.
3. **Test before pushing:**
   - Bot: `cd bot && python -m pytest -q portfolio_bot` (all pass)
   - Both run automatically on every pull request (`.github/workflows/checks.yml`).
   - App: `python bot/tests_app/app_test.py` (must end with `ERRORS: []`)
   - App syntax quick check: open the page and watch the console, or run the app test.
4. **Pushing to `main` changes the live app and bot within minutes.** Never push to it directly: use a branch and a
   pull request (see "How we work as a team"). Pull first: the bot itself commits `bot/keepalive.txt`
   about every 30 days, so `main` can move without you.
5. **Database changes go in a new `bot/supabase_*.sql` file** that is safe to run twice (`if not exists`, `drop policy if exists`).
   Once its pull request has `owner-approved` and merges, `apply-sql.yml` runs it on the live database by itself (needs the
   `PORTFOLIO_DB_URL` secret; without it the owners get a "run it by hand" ping). Keep row-level security on for every table.
6. **Plain words for clients.** No jargon on screens or in emails. Explain what happens next and what to do.
7. Ask the owners before changing billing, plan rules, security, email settings, or anything clients get charged or emailed.

## How we work as a team (people + AIs)
Three AIs can work at the same time: **Sam's Claude Code**, **Ethan's Claude Code** (the partner), and **Codex**. They never
share a branch, so one can't break another's work in progress. Everything meets only in a pull request, where the
automatic checks and a review happen before anything reaches `main`.

### T3 Code runs

In `ballastline-team`, the operator is the person at the keyboard. Use the assigned builder's prefix and label even if the operator has a different default below. A reviewer never claims the issue. For `review #123`, inspect only the specified PR and report findings privately with the head SHA. Never turn a review into an edit or a GitHub approval.

Get confirmation for the issue claim, recheck for overlapping work, then let one builder edit. Before publishing, ask the operator and use a draft only. Record the reviewed SHA, tests and any same-model fallback in the PR. If the head changes, review the new diff before relying on previous findings. Only a person marks a T3 draft ready. Follow the [T3 handoff steps](docs/PLAYBOOK.md#t3-code).

**Who am I talking to?** If the person says they're Ethan (or "the partner"), you are Ethan's Claude Code: use
`claude-partner/<task>` branches and the `claude-partner` label, and his own projects are the open issues titled
"Ethan's project: …" (suggest the most important one and wait for his OK). If it's Sam, you are Sam's Claude Code
(`claude-sam/<task>`). If you can't tell, ask once. Nobody needs to paste a special starting message.

Who does what by default (anyone can do anything, but this avoids collisions):
| Who | Main job | Branch names |
|---|---|---|
| Sam's Claude Code | Money, the bot, trades, database, security (`bot/`, `*.sql`, workflows); quick fixes and checks | `claude-sam/<task>` |
| Ethan's (partner's) Claude Code | The bigger, longer jobs (Ethan's plan has about 5x the usage): new features, admin tools, multi-step builds, research and backtests. Logic in `index.html` script parts, emails, notifications | `claude-partner/<task>` |
| Codex (ChatGPT) | How the app looks and reads: design, layout, colors, wording (`index.html` `<style>` and text, `sw.js`) | `codex/<task>` |
| Sam and Ethan | Pick what gets built, approve risky changes (that also runs their SQL), set secrets, talk to clients | — |
Whoever didn't write a pull request reviews it: Claude reviews Codex's, and Codex (or the other Claude) reviews Claude's.

**Not stepping on each other**
- **Claim before you start.** Every task is a GitHub Issue. Before working, check nobody else is assigned or has
  commented "working on this", then assign it with your label (`claude-sam`, `claude-partner`, `codex`) and comment.
  If it's already claimed, pick something else.
- **One owner per area at a time.** If an open pull request already changes the same part of a file (say the
  Home screen in `index.html`, or `cloud_run.py`), don't start a second change there. Wait for it to merge, or
  ask the owners. In `index.html`, design changes stay in the `<style>` block and wording; logic changes stay in
  the script. Git merges different parts of the same file on its own.
- **Branch from the latest `main`, every time**, and keep pull requests small, so they merge in hours, not days.
- **The checks are the referee.** `.github/workflows/checks.yml` runs both tests on every pull request. Red means
  it can't be merged. Don't weaken or skip it.
- **Merging is automatic (practice-money phase).** `auto-merge.yml` turns on auto-merge for every ready pull request,
  so it goes live by itself once the checks are green. **Open it as a draft while you're still working**, and mark
  it "Ready for review" only when it's finished. Never merge with red checks, and never weaken the checks.
- **Owner check** (`.github/workflows/owner-check.yml`, #4). Design, wording, docs and tests merge by themselves. Anything
  touching trades, money, emails, notifications, sign-in, roles, plan rules, fees, the database, legal pages, `sw.js`,
  workflows or the vendor library waits until an owner adds the label `owner-approved` (the check reruns when they do).
  **AIs never add, remove or ask to skip that label**, and never weaken that check. If you push new commits to a pull
  request that already has the label, say so in a comment so the owner looks again. Write in the description
  "Needs owner-approved: yes" when it will be held, so the phone ping makes sense.
- **Always tested against the latest app.** `main` requires pull requests to be up to date before merging, and
  `keep-current.yml` updates waiting pull requests after every merge so they're retested. The checks also rerun on
  `main` after each merge and open an issue if it went red: fixing that comes before anything else.
- **@claude in GitHub** (`claude.yml`, runs on Ethan's Claude plan): anyone with write access comments `@claude ...` on an
  issue or pull request. Its branches start with `claude/`. It follows this guide like any other session. Small jobs only.
  `claude-review.yml` has Claude review pull requests that Codex or a person wrote; Codex reviews Claude's.
- **Labels.** `this-week` = picked at the Monday meeting (work on these first). `idea` = not decided, don't build.
  `owner-action` = waiting on an owner. `client-facing` = clients will see it. Claim with `claude-sam`,
  `claude-partner` or `codex`. Issues are opened from templates (bug, feature, quick idea) so they come with what you need.
- **Asking the owners.** Anything an owner must do (SQL, a secret, a decision) goes under "What the owners need to do"
  in the pull request. `owner-alerts.yml` then labels it `owner-action` and pings their phones. Write "Nothing." when
  nothing is needed, so they aren't pinged for no reason.
- **Decisions.** `DECISIONS.md` lists choices the owners made. Don't undo one without asking; add a line when the
  owners decide something new.
- **Incidents.** If clients were affected, after it's fixed open an "Incident report" issue (blameless: what
  happened and how to prevent it, never who), and turn each prevention step into its own issue.
- **Releases.** Every Friday an owner publishes a release (Releases → Draft a new release → tag like `v2026.12.18`
  → Generate release notes). Label pull requests well, because that's how the notes get grouped.
- **Updates.** Dependabot opens weekly pull requests for newer versions of the building blocks; they're tested and
  merge like anything else. If one breaks the tests, leave it closed and say why.
- **Don't pull the rug out.** Before renaming or removing anything (a function, a button id, a database column, a
  setting), search the whole repo for every use and update them in the same pull request. Prefer adding the new
  thing and keeping the old one working over deleting it.
- **`sw.js` version:** each pull request that changes the app sets `pf-vN` to one more than `main`'s number at
  the time. If two collide, whoever merges second takes `main`'s number + 1 while fixing the conflict.
- **Database and secrets are shared and live.** Only one SQL change in flight at a time; it runs only after an owner approves it.
  Never change the live database, secrets, or the running bot from an AI session.

The workflow, every time:
1. **Work comes from GitHub Issues.** If an owner just asks in plain words, make the issue for them first (clear title, plain words), then claim it. Owners never have to open GitHub to give you work. Start of a session: read this file, then look at open issues. Work on the one
   the owner names, or suggest the most important unclaimed one and wait. Claim it (see above). One issue per session.
2. **Never push to `main`.** Branch from the latest `main` using your branch name above.
3. **Stay in your lane.** Only change files the issue needs. If you must touch another worker's area, say so in the PR.
4. **Small pull requests.** One issue per PR. The description says, in plain words: what changed, why, how it was
   tested, what the owners must do (SQL to run, secrets to add), and anything risky. Link the issue ("Closes #12").
5. **Done means:** the checks are green, the `sw.js` version is bumped if the app changed, this file is updated if
   anything here became untrue, and screenshots are attached for anything visible.
6. **Reviewing:** when asked to review a PR, check it against this file's rules (keys, practice-money wording, plain
   words, tests, scope). Leave specific comments; approve only if you'd merge it yourself.
7. **When `main` moves under you:** update your branch from `main`, fix conflicts, rerun the tests, then ask for review again.
8. **Leave things better:** at the end of each session, list up to 3 improvements you noticed (bugs, confusing
   screens, missing tests, risks) and open them as unclaimed issues with clear titles and the `idea` label (the owners'
   phones get a ping for every new idea). Don't fix them in the same PR.
9. **Never guess about money, law or security.** Check current sources, say what you checked, and ask the owners
   before acting on anything that affects clients, fees, emails or access.

## Gotchas
- A merge made with GitHub's built-in token starts no other workflow (no deploy, no after-merge checks). That's why
  `auto-merge.yml` uses `PORTFOLIO_GH_TOKEN`; without that secret, self-merged changes go live only at the next bot publish.
- `main` is protected (pull request + green `tests` and `owner-check` required), and green pull requests merge themselves (auto-merge). The bot's 30-day keepalive commit may be blocked by
  that; it's harmless (`|| true`), because merged pull requests also keep the schedule alive.
- GitHub Pages deploys from the workflow (Settings → Pages → Source = GitHub Actions). A plain commit by the bot's
  own token doesn't deploy, which is why the workflow uploads the site itself.
- `README.md` mentions secret names, so it is deliberately not published with the site.
- Supabase free plan: built-in email allows 2/hour; that's why custom Gmail SMTP is set up.
- **Changing the logo:** replace `bot/portfolio_bot/icon.png`, then raise `ICON_V` in `index.html` and the `?v=` on the icon links (`index.html` head, `app.webmanifest`). Android updates the home-screen icon by itself within a day or two; iPhones never do, so the app shows iPhone users installed with an older icon a "re-add the app" card. Everything inside the app updates on its own.
- Yahoo prices can fail from cloud servers; the bot retries, then uses Alpaca if those secrets exist, else waits a run.
- **The app refreshes itself** (`refreshLive` in `index.html`): while visible it re-reads the client's own portfolio and
  alerts every 5 minutes (every minute while the account is being set up) and when the app comes back to the front, and
  redraws Home or Activity only if something changed and nobody is typing. It's an `async function`, so it isn't reachable
  from a test's `page.evaluate`; the app test moves `Date.now` forward and fires `visibilitychange` instead.
- **Accessibility checks live in the app test** (`A11Y_JS`, #168): client screens and every Admin tab, light and dark.
  Text contrast 4.5:1 (3:1 large), labels, button names, tap targets (24px; main client buttons 44px; Admin buttons are
  compact by design) and sideways scrolling. A design change that fails them goes red like any other test.
- **Values typed by a client and shown again** (inputs saved in `ME`, even numbers) must go through `esc(...)` before
  `innerHTML`; CodeQL flags it (`js/xss-through-dom`), and CodeQL isn't a required check, so a pull request can merge with it.
- **Nothing is saved or sent twice** (#245). In `index.html`, anything that adds a row to `commands` or `requests` goes through
  `once(buttons, ...)` (buttons off while it's on its way) and `sendOnce(table, row)` (its own ID number; trying again after a
  lost connection reuses it; on/off switches pass `null`, so a second pause or stop always goes out). In the bot, deposits carry the command's ID (`pay_id`) and every order has an ID
  (`order_ids` in `run_portfolio.py`, Alpaca's `client_order_id`); the same ID twice raises `AlreadySent` instead of trading.
  The cloud run marks account commands done only after their files are saved (`poll(later=...)`, then `mark_done`, #255), so
  a run that stops in between does them again; an answered plan keeps its command ID (`answered` in state.json) so a repeat says done.
  New money or trade code must do the same. Tests: `test_no_doubles.py` and the "never twice" parts of the app test.
- **Client data added in Dec 2026** (all in `client_data`, nothing new in the database): `ME.match` (free money at work,
  #174), `ME.pause` ("Decide tomorrow" in the stay-the-course pause, #175), `ME.reviews` / `ME.reviewFrom` /
  `ME.checkupHint` (plan check-ups with what changed, #166; shown in Admin → Clients), `ME.settings.saveMore` (#160).
- **Saving `client_data` (#268):** each save writes the whole record, so it's written only if it's still the copy this device
  read: `save()` (0.4 s later) or `await saveNow()` (at once; `null` once the database has it) update with the `updated_at` it
  loaded. If another device saved since, the app merges (`mergeData`: lists record by record by `id`, so give new list records
  an `id`) and saves again. Never upsert `client_data` directly. The bot does the same in `drop_push_devices`. Tests:
  `test_client_record.py` and "two devices" in the app test.

## What's next (ideas, not commitments)
- Phone notifications (web push, #53) are built end to end: app side (Settings → Notifications, `#install`, `sw.js`),
  bot side (`bot/portfolio_bot/push.py`), keys (public in `CFG.pushKey`, private in the GitHub secret). Test: Admin → Bots → Test clients.
- App Store / Google Play versions (wrap with Capacitor; needs a company developer account and a D-U-N-S number).
- Move bots to an always-on server before real money (seconds instead of a minute or two).
- **Legal documents** live in `legal/`. Changing one changes its fingerprint, so Admin shows clients who signed an older version. Raise its `doc-version` tag when you change it.
- Before public marketing: keep backtests/returns behind sign-in, and have a compliance consultant review the site.
- Registration as an investment adviser, then a brokerage API for real accounts.
