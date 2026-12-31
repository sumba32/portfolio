# Ellesmont: rules for the AIs

Ellesmont (called Ballastline, then Keelstrand, until December 2026) is a long-term investing app for everyday people. A client answers
about 15 questions, gets a stock/bond mix, and a bot keeps their account on it. It's a **test version with practice money
only**: prices are real, nothing is bought or sold. Live at https://ellesmont.com/.

The owners are Sam and Ethan. They don't code, so use plain words, give exact clicks for anything they must do, and do
the rest yourself. Some addresses and saved-setting names still say `ballastline` or `ks`; they're in use, so leave them.

Look things up when you need them:
- [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md): each file and feature, and the traps in it. Read the parts for what you're changing.
- [DECISIONS.md](DECISIONS.md): what the owners decided. Don't undo one without asking; add a line when they decide something new.
- [docs/PLAYBOOK.md](docs/PLAYBOOK.md): how the owners work. [IDEAS.md](IDEAS.md): ideas, not decisions.

## Needs an owner first
- **Real-money trading.** Don't build it until the owners say the company is registered as an investment adviser and a
  brokerage is connected.
- **The live database, secrets and the running bot.** AI sessions never change them, and never start "Apply approved SQL"
  by hand. Database changes go in a `bot/supabase_*.sql` file that's safe to run twice, with row-level security on for
  every table. It runs by itself after an owner approves the pull request. One database change at a time.
- **The `owner-approved` label.** AIs never add it, remove it or ask to skip it, and never weaken the owner check or the
  tests. If you push to a pull request that already has it, say so in a comment so an owner looks again.
- **Fees, billing, plan rules, security, email settings, and anything clients are charged or sent.** Re-run the backtest
  (`bot/research/plan_rules_test.py`) before changing plan rules, and explain the result in plain numbers.
- **Legal pages.** Any edit to a signed document asks every client to sign again. See its row in HOW_IT_WORKS.
- **Strategy Lab strategies, or anything labeled `idea`.** Not decided, so don't build or offer them.

## Always
- This repo is public. No keys, passwords, tokens, account numbers, client details or private price quotes in files,
  issues or pull requests. Don't weaken the site build's check for them.
- The site keeps saying it's a test version and not a registered adviser. No performance promises, "beats the market"
  claims or testimonials: the law limits them.
- For money, law and security, check a current source and say which one you used.
- Anything a client typed goes through `esc(...)` before `innerHTML`. No inline `onclick=` and no `eval`: the live site
  blocks them.
- Money, trade and request code must never send twice: use `once()` and `sendOnce()` in the app, and order IDs in the bot.
- Save client data with `save()` or `saveNow()`, never a direct upsert, or two devices overwrite each other.
- Before renaming or removing something, find every use and change them together.
- Clients read plain words: no jargon on screens or in emails.

## Who does what
| Who | Usually does | Branch | Label |
|---|---|---|---|
| Sam's Claude | Money, the bot, database, security, workflows, quick fixes | `claude-sam/<task>` | `claude-sam` |
| Ethan's Claude | Bigger features, admin tools, app logic, emails, research | `claude-partner/<task>` | `claude-partner` |
| Codex | Design, layout, colors, wording | `codex/<task>` | `codex` |

Other labels: `this-week` (do these first), `owner-action` (waiting on an owner), `client-facing` (clients will see it).

In a T3 Code run (`ballastline-team`), follow the [T3 steps](docs/PLAYBOOK.md#t3-code): publish drafts only, and a person marks them ready.

If you can't tell whether you're working for Sam or Ethan, ask once. `@claude` on GitHub uses `claude/` branches, for small jobs.

## How a change goes live
1. Work from a GitHub issue. If an owner asks in plain words, write the issue for them. Check nobody has claimed it, then
   add your label and a comment. If an open pull request already changes the same part of a file, wait for it or ask.
2. Branch from the latest `main`. Never push to `main`: whatever lands there is live within minutes.
3. Do what was asked, one issue per pull request. If you notice something else worth doing, list it at the end and leave
   it alone. Open an issue only for a real problem.
4. Test what you changed, once. GitHub runs the full set on every pull request (about 8 minutes), and red can't merge.
   - Bot: `cd bot && python -m pytest -q portfolio_bot`
   - App: `python bot/tests_app/app_test.py` must end with `ERRORS: []`
5. In the pull request say what changed and why, how you tested it, the risks, and what the owners need to do ("Nothing."
   if nothing, so their phones stay quiet). Write "Needs owner-approved: yes" if it will be held. Link the issue
   ("Closes #12") and add a screenshot of anything visible.
6. A ready pull request merges itself once it's green. Docs and tests need no approval; the app, bot, database, legal pages
   and workflows wait for `owner-approved`. Keep unfinished work as a draft.
7. Someone who didn't write it reviews it. Judge a reviewer's comment, human or AI, on whether it's right; don't just obey it.

If the tests are red on `main`, fix that before anything else. If a problem reached clients, open an incident report once
it's fixed: what happened and how to prevent it, never who.

**GitHub from a Claude cloud session:** `gh pr view` and other GraphQL commands are blocked. Use
`gh api repos/sumba32/portfolio/...`. That can't turn a draft into a ready pull request, so open finished work as ready.

## Not decided yet
- **Price:** $4 a month or 0.25% a year, whichever is more, up to $1,400 a year (Sam, Dec 23, 2026, #267; Ethan to
  confirm). A limit on the minimum for very small accounts still needs the compliance consultant. Nothing is charged
  today, and the app and legal pages change once, in #219.
- **Earn, the side-job pay tracker:** its preview was retired (#378). Ask Sam before building it (#353).
