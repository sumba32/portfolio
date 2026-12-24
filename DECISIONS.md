# Decision log

Why things are the way they are. Newest first. Add a line when an owner makes a decision an AI shouldn't undo on
its own (format: date, decision, why, who decided). Changing one of these needs the owners.

| Date | Decision | Why | Decided by |
|---|---|---|---|
| 2026-12-23 | Build tax tools for self-employed people first as the way to earn beyond the investing fee, starting with Miles and costs (#471). Free during the test; no charge until a lawyer says it can be sold and both owners pick a price | People already pay $70 to $240 a year for this elsewhere, and it may not need the adviser registration | Sam (Ethan to confirm) |
| 2026-12-23 | Price at launch: $4 a month or 0.25% a year, whichever is more, capped at $1,400 a year (was $3 a month). For very small accounts the minimum would take no more than about 3% of the account a year, if the compliance consultant agrees | Acorns moved new customers from $3 to $4 on Aug 17, 2026 and Betterment charges $5, so $4 is still at or below both. It leaves about $37 a year per small account after our ~$11 cost guess, up from $25. Alpaca's quote could change it (#267) | Sam (Ethan to confirm) |
| 2026-12-22 | During the practice test people sign two documents (client agreement, privacy notice), not six | The other four are about fees, a brokerage and a registered adviser, which the test doesn't have. All six come back before real accounts (`TEST_DOCS` in `index.html`) | Sam (Ethan to confirm) |
| 2026-12-21 | Name: Ellesmont, slogan "Your plan. Your pace.", the Three Ridges logo, midnight blue and gold; gains stay green; address ellesmont.com | Sam wanted something fancier than the sail, with a .com that costs about $11 a year. A trademark check is still to do (#438) | Sam (Ethan to confirm) |
| 2026-12-21 | Name: Keelstrand (was Ballastline), with a sail logo | Released in #396 (#395). The support email and saved-setting names keep the old name | Owners |
| 2026-12-15 | Everyone is signed out after 2 idle hours; after 30 idle minutes, Admin asks staff for the 2-step code again (instead of signing staff out) | Staff were signed out every 30 minutes, e.g. while waiting for an update to go live. The lock is in the app; a database-side check (is_admin() requiring a recent code) is a possible owner SQL change | Ethan (Sam to review) |
| 2026-12-13 | Changes merge by themselves when tests pass; the owner check (PR #4) turns on before real money | Fast while it's practice money; a person's OK once clients' money is real | Sam |
| 2026-12-13 | Supabase's scheduler starts the bot runs | GitHub's own timer never fired on this repository | Sam |
| 2026-12-13 | Client accounts keep 1% as cash (at most $1,000) | A flat $1,000 left small accounts uninvested | Sam |
| 2026-12-13 | Three AIs work in separate lanes (Sam's Claude Code, partner's Claude Code, Codex) and review each other | Work at the same time without breaking each other's changes | Sam + partner |
| 2026-12-13 | Plan rules: 90% stocks until 20 years out, 60% at retirement, rising to 80% over 10 retired years; a third of stocks international | Won an 84-path backtest on 1871–2026 data (a Vanguard-style path lost) | Sam |
| 2026-12-13 | Name: Ballastline | Fits a steady, long-term product; not taken | Sam |
| 2026-12-13 | Bots run in the cloud (GitHub Actions + Supabase), not on Sam's PC | Always on, even when the PC is off | Sam |
| 2026-12-13 | Practice money only until registered as an investment adviser and a brokerage is connected | The law requires registration before giving advice for pay | Sam |
| 2026-12-15 | Price at launch: $3 a month or 0.25% a year, whichever is more, capped at $1,400 a year; no deposit conditions | Covers our ~$11 a year cost on every account, $2 under Betterment's $5 small-account fee, same 0.25% as Betterment and Wealthfront, and fair to people with uneven pay who can't promise a fixed monthly deposit (#192) | Sam |
| 2026-12-15 | Smaller rewards from Jan 15, 2027: 1 fee-free month each per invite (up to 6 a year), 1 for the Learn lessons; at launch an invite counts only once the friend funds a real account | 6 months for a friend who only finished practice setup gave away too much revenue; Wealthfront's referral is about the same size (\$5,000 managed free). Earlier rewards keep the old amounts (30 days' notice) | Sam |
| 2026-12-24 | Optional "Ease in over 6 months" for the first deposit, off by default (#490) | For people nervous about starting all at once; since 1871 it typically cost about 1% or less, so it isn't the default | Sam |
- 2026-12-15 (Sam): rewards in fee-free months, kept for when real accounts open: 6 each for an invited friend who finishes setting up (up to 12 a year from invites), 3 for finishing the Learn lessons. Friends are told the inviter is rewarded. No cash rewards; lawyer review before real money (#145).
