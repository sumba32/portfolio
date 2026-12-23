# Ellesmont team playbook

How Sam, Ethan and the AIs work together. New here? Start with [Ethan's setup guide](ETHAN_SETUP.md).

## The team

| Who | Does |
|---|---|
| Sam | Decides what's next. Runs SQL, adds secrets. Money and legal calls. |
| Ethan | Decides what's next. Leads his own projects (below). |
| Ethan's Claude | Big, long jobs (his plan has 5x the usage). Also runs `@claude` in GitHub. |
| Sam's Claude | Money, the bot, the database, security, quick fixes. |
| Codex | Looks and wording. Reviews Claude's work. |

## Issues in one minute

An **issue** is a to-do card on GitHub. One card = one task, with a number like #48.

| To | Do |
|---|---|
| See all the cards | [Issues tab](https://github.com/sumba32/portfolio/issues) |
| Make a card | **Issues** → **New issue** → pick a form. Or just tell any AI: "Make an issue for ____." |
| Get it done | Tell an AI: "Work on issue #48." |
| See where it's at | Open the card. The AI comments as it works. |
| Know it's done | The card closes by itself when the change goes live. |

**Don't want to touch GitHub?** Skip it. Tell your Claude what you want in plain words. It makes the card, does the work, and the card closes itself.

## How a change goes live

You ask, the AI builds, a robot checks, it goes live. You don't click anything.

1. **You ask.** Tell an AI what you want, in plain words.
2. **The AI builds it on the side.** Clients can't see it yet. (GitHub calls this a "pull request": a proposed change.)
3. **A robot tests it.** About 8 minutes. If anything breaks, nothing goes live.
4. **It goes live by itself.** About 3 minutes later. Your phone pings "update is live."

**The only time you act:** your phone pings that a change *needs you* (for example: paste something into Supabase).

**Most changes wait for you (Owner check).** Anything that touches the app, money, trades, fees, emails, notifications,
sign-in, the database or legal pages doesn't go live by itself. Both owners get a loud "Approve PR #__?" ping
(ntfy) plus a GitHub notification that mentions you, once per pull request. It shows a red **Owner check**, and the
description says what it does. Either owner can approve. To let it go live:
1. Open the pull request and read the description (the "What changed" and "Risky?" parts).
2. On the right, click **Labels** → tick **owner-approved**.
3. That's it: the check turns green and it goes live a few minutes later.

Not sure? Ask your Claude "explain PR #__ in plain words" before you add the label. The AIs never add it themselves.

**Didn't like what went live?** Tell your Claude "undo the last change."

## T3 Code

Use **ballastline-team** for one issue at a time. Each person runs it on their own computer with their own eligible providers. Choose one builder for a mixed request so two agents don't edit the same file.

| Operator | Work | Builder and GitHub label | Local reviewer |
|---|---|---|---|
| Sam | Layout and wording | Codex (`codex`) | Claude |
| Sam | Logic or mixed changes | Claude (`claude-sam`) | Codex |
| Ethan | Features and fixes | Claude (`claude-partner`) | Gemini |

1. Check the proposed scope and public issue text before confirming the claim. Look at open PRs and the issue again after claiming. Pause if someone else is working there. If you abandon a run, release your own claim.
2. Check the local tests and review report. Record any fallback. A fresh thread on the same model counts as a self-check. Keep the existing GitHub reviews and owner checks.
3. **Publish draft** shares a branch and draft PR. Send the number to your teammate for another look. They enter `review #123` with the actual number in the task field. No new claim, public comment or approval is needed for that read-only run.
4. Compare the reviewed commit with the latest PR head. After updates, including automated branch updates, inspect the new diff and repeat affected checks. Only a person marks a T3 draft ready. That can start automatic merging and deployment.

For the AIs in a T3 run:
- The operator is the person at the keyboard. Use the assigned builder's branch prefix and label, even if the operator usually uses a different one.
- A reviewer never claims the issue. For `review #123`, look only at that pull request and report privately, with the commit ID you read. Never turn a review into an edit or a GitHub approval.
- Get a yes before claiming, check again for overlapping work, then let one builder edit. Ask the operator before publishing, and publish as a draft only.
- Record the reviewed commit ID, the tests and any same-model fallback in the pull request.

## Weekly routine

- **Monday, 20 min:** pick this week's issues together.
- **Friday:** Ethan tests the app on his phone. Sam clicks **Releases** → **Draft a new release** → **Generate release notes**.

## Sam's to-do

- [ ] Add Ethan: repo **Settings** → **Collaborators** → **Add people**.
- [ ] Install the Claude app: github.com/apps/claude → **Install** → only **portfolio**.
- [ ] With Ethan: paste his `@claude` key into **Settings** → **Secrets and variables** → **Actions** as `CLAUDE_CODE_OAUTH_TOKEN`.
- [ ] Codex: chatgpt.com/codex → **Settings** → **Code review** → on for portfolio → **Automatic reviews** on.
- [ ] Phone: GitHub app + ntfy app. Add the ntfy topic as secret `PORTFOLIO_NTFY_TOPIC`.
- [ ] In the Ellesmont app: make Ethan an admin (**Admin** → **Tools** → **Team**).
- [ ] Calendar reminders for when the 2 GitHub tokens expire.
- [ ] Let approved database changes run by themselves: in Supabase click **Connect** (top of the project) → **Session pooler** →
  copy the connection string and put your database password where it says `[YOUR-PASSWORD]`. Then GitHub → **Settings** →
  **Secrets and variables** → **Actions** → **New repository secret**, name `PORTFOLIO_DB_URL`, paste, **Add secret**.
  Never paste it in a chat.

## Ethan's projects

His to own, with his Claude doing the building. Pick one to start.

| Project | What it is | Issue |
|---|---|---|
| Phone notifications | Notifications for clients, no App Store needed | [#53](https://github.com/sumba32/portfolio/issues/53) |
| Learn section | Short, friendly money lessons in the app | [#48](https://github.com/sumba32/portfolio/issues/48) |
| Brand and launch | Logo polish, socials, a waitlist page | [#49](https://github.com/sumba32/portfolio/issues/49) |
| Goals and milestones | Progress rings, milestone moments, a yearly recap | [#50](https://github.com/sumba32/portfolio/issues/50) |
| Tester program | Who gets in, welcome message, feedback | [#51](https://github.com/sumba32/portfolio/issues/51) |
| Path A: Ellesmont for advisers | Gate 0 first: lawyer answer, adviser calls, first price ([kit](PATH_A.md)) | [#78](https://github.com/sumba32/portfolio/issues/78) |

All follow the same rules: no return promises, and money or legal calls are made together.

## If something breaks

| You see | Do |
|---|---|
| App looks wrong after an update | Tell your Claude "undo the last change", or open the last merged pull request → **Revert**. |
| "This branch is out-of-date" | Click **Update branch**. |
| Not sure, something's urgent | Ellesmont app: **Admin** → **Pause all trading**. |

## Rules

- Never paste a password or key into any AI chat.
- Practice money only.
- Fees, legal and client emails: decide together.
- Nobody turns off the tests.

## Later: make Ethan a full owner

A personal repo can't have two owners. Moving it into a free GitHub organization fixes that, but changes the app's web address, so do it on a weekend with Sam's Claude ([issue #46](https://github.com/sumba32/portfolio/issues/46)).

## Links

- App: https://sumba32.github.io/portfolio/
- Project: https://github.com/sumba32/portfolio
- Changes waiting or live: https://github.com/sumba32/portfolio/pulls
- Rules every AI follows: [AGENTS.md](../AGENTS.md)

## Your team board
Open the app → **Admin → More → Team**. It shows what's waiting on you, every change in progress and where it stands, what each
worker (Sam's Claude, Ethan's Claude, Codex) has queued, the three milestones with progress bars, and what shipped
lately. **Worth a look** flags two workers changing the same part of a file at once (merge one, then the other
updates) and claimed jobs with nothing new for 2 days. It refreshes every time a change goes live. On Mondays, pick the week's work by adding the `this-week` label to
issues; the weekly check posts a "Week of …" update issue every Monday morning.

