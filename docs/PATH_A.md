# Path A, Gate 0 kit (issue #78)

Path A is Ballastline for financial advisers: small independent advisers use the bot for the clients they already
have, and the adviser stays responsible for the advice. The issue says **no code until Gate 0 is done**, because the
lawyer's answer can change the design. This page has what you need to finish Gate 0 quickly.

Ethan leads Path A. Legal and money calls are made together (PLAYBOOK.md), so the owners decide the price and read
the lawyer's answer together.

## The checklist

- [ ] **Lawyer answer.** Send section 1. Write the answer in `DECISIONS.md`.
- [ ] **5 to 10 adviser calls, plus 3 tax preparers or bookkeepers.** Use section 2. Post each call's notes as a
  comment on #78.
- [ ] **First price to test.** Use section 3 and what advisers said. Write it in `DECISIONS.md`.
- [ ] **Database layout (Sam, for #81).** Run the two queries in #78's "Traps" in Supabase → SQL Editor and paste
  the result in #78. The first piece of code can't start without it.

When all four are ticked, piece 1 (#81: firms, adviser role and firm invite codes) can start.

**This repository is public.** Anything in an issue comment or `DECISIONS.md` can be read by anyone. Don't post an
adviser's name, firm or contact details without their OK, and never post client information. Use labels like
"Adviser A".

## 1. The question for the lawyer

Fill in the brackets and send it from the business email. The lawyer decides; nothing here is legal advice.

> **What Ballastline is today.** Ballastline is software that turns a person's answers to 17 questions into a target
> mix of low-cost index funds (US stocks, international stocks, bonds) and keeps the account on that mix: it
> rebalances when a part drifts too far and, in taxable accounts, harvests tax losses. Right now it is a test version with practice money
> and real market prices. We are not registered as an investment adviser, we don't open accounts, and no real money
> moves.
>
> **What we're thinking of building ("Path A").** We'd license the software to small registered investment advisers
> who already have clients, a license and a custodian (for example Schwab, Fidelity or Altruist). In that version:
> - the adviser approves every client's plan before it runs, and can use their own model portfolios instead of ours;
> - the adviser's firm name is shown to their clients;
> - we charge the adviser's firm a software fee (for example a monthly fee per adviser plus a small fee per account),
>   not the clients;
> - we never hold client money. Trading in real accounts would come only later, through the custodian, after any
>   registration and agreements are done.
>
> **Our questions.**
> 1. If registered advisers use our software to manage their own clients and approve every plan, does Ballastline
>    need to register as an investment adviser (with the SEC or a state)? What facts would change the answer?
> 2. Does the answer change if our software suggests each plan from the client's answers and the adviser approves
>    it? If advisers use our default model portfolios rather than their own?
> 3. Does the way we charge matter: a flat software fee, a fee per account, or a fee based on the assets managed?
> 4. What must our contract with an adviser say? For example: who is responsible for the advice and for client
>    disclosures, what happens if the software makes a trading error, limits on liability, who owns the data, and
>    what happens when an adviser leaves.
> 5. What will advisers need from us for their own compliance (records, cybersecurity, notice if data is exposed,
>    reviewing us as a vendor), and what should we promise in writing?
> 6. Can we keep running the practice-money test version for the public while we do this? Does any wording on our
>    site need to change?
> 7. We may also offer tax preparers and bookkeepers a version with **no investing at all**: it only splits each
>    payment their self-employed clients receive into money for taxes, a cushion and spending, and sends the preparer
>    a year-end summary. Would that need any registration? Would adding our investing feature later change the answer?
> 8. Roughly what would the answer and a contract template cost, and how long would they take?
>
> Thank you, [name], Ballastline · ballastline.app@gmail.com

**Record the answer** as one row in `DECISIONS.md`: date, the decision ("Path A needs / doesn't need …"), why (a
one-line summary of the lawyer's reasoning), and who decided. If the answer changes the design, update the seven
pieces in #78 before any code.

## 2. Adviser calls (5 to 10)

### Who to talk to
Small independent advisers: 1 to 3 advisers, roughly 20 to 150 client households, ideally fee-only, using Schwab,
Fidelity or Altruist as their custodian. They're the ones most likely to want a simple tool and to say yes to a pilot.

Also talk to **3 tax preparers or bookkeepers** (#272). Their questions are at the end of this section.

### Where to find them
- **Investment Adviser Public Disclosure** (adviserinfo.sec.gov): search firms near you. It covers SEC-registered
  and state-registered firms. A firm's Form ADV brochure (Part 2A) says what they do and their fees, and its
  "Brokerage Practices" section (Item 12) usually names the custodian.
- **SEC's monthly adviser list** ("Information About Registered Investment Advisers and Exempt Reporting Advisers" on
  sec.gov): a spreadsheet of SEC-registered firms. Smaller firms are often state-registered instead, so they won't
  all be on it.
- **Advisor directories:** XY Planning Network's and NAPFA's "Find an Advisor" pages list fee-only advisers.
- **People you know:** a family member's adviser, or a local firm.

### Reaching out
Send it yourself from the business email (Claude doesn't send messages for you).

> **Subject:** 20 minutes on how you keep client portfolios on target?
>
> Hi [name], I'm [your name], one of two founders building Ballastline, software that keeps long-term portfolios of
> low-cost index funds on target. Right now it's a test version with practice money. We're thinking about a version
> for independent advisers, and before we build it we want to learn how advisers like you work today. Would you have
> 20 minutes for a call in the next two weeks? We're not selling anything yet.
>
> Thanks, [name] · ballastline.app@gmail.com

Rules for the calls (same as for posts, BRAND.md): no performance claims or practice-gain screenshots, don't
suggest we're registered, and don't promise a price or a date.

### Describing the idea (about one minute)
"Ballastline turns each client's answers into a target mix of low-cost index funds and keeps their accounts on it:
it rebalances when something drifts and, in taxable accounts, harvests tax losses. In the adviser version you'd approve every plan, could
use your own models, and would see every trade and why. Today it runs on practice money only: we aren't registered
and it doesn't trade real accounts. We'd only connect to a custodian once the legal side is done."

### Questions (about 20 minutes; skip what you already know)
**About them**
1. How many advisers, client households and accounts do you have?
2. Which custodian (or custodians) do you use?
3. What kinds of clients: retirees, families, business owners?
4. How many of your clients have uneven pay (self-employed, on commission, seasonal)? What goes wrong for them?

**How they work today**
5. How do you build portfolios: your own models, a model provider, something else?
6. How and how often do you rebalance? Which tool, if any?
7. Do you harvest tax losses? How?
8. What do you pay for software each month, roughly, and for what?
9. Do you use Altruist, or have you looked at it? (See section 3: it keeps portfolios on target with no software fee
   for accounts held there.)
10. Do you turn away small accounts? What would make them worth taking?
11. What's the most annoying part of keeping accounts on target?

**Our idea** (after the one-minute description)
12. Would this help you? What would have to be true for you to try it?
13. For clients with uneven pay: would a Payday Split under your firm's name help (each payment split into taxes, a
    cushion, investing and spending), with a list telling you who's short on taxes, whose cushion is low and who just
    got a big payment?
14. Must-haves? (For example: your custodian, approving every plan, your own models, tax-loss harvesting, reports,
    billing, your firm's name on client screens.)
15. Anything that would rule it out?
16. What would your compliance person ask us? (Security questions, records, contracts.)
17. Show the price shapes in section 3. Which feels fair, and why? What would you expect to pay?
18. Would you try a free practice-money pilot with 3 to 5 accounts? Who at your firm decides?

**Wrap up**
19. Can we follow up when there's something to see? Do you know another adviser we should talk to?

### Notes template (paste as a comment on #78)
```
Adviser call: Adviser [letter], [date]
- Firm size: [advisers] advisers, [households] households, [accounts] accounts
- Custodian: [Schwab / Fidelity / Altruist / other]
- Today: [models + tool + how often they rebalance]
- Pays for tools now: [$ per month, for what]
- Biggest pain: [one line]
- Uneven-pay clients: [how many; what goes wrong]
- Altruist: [uses it / looked at it / no]
- Small accounts: [turns them away? below what amount?]
- Payday Split under their name: [reaction]
- Must-haves: [list]
- Deal breakers: [list]
- Compliance would ask: [list]
- Price reaction: [which shape felt fair; what they'd pay]
- Pilot? [yes / maybe / no] — who decides: [role]
- Follow up OK? [yes / no] — referrals: [yes / no]
```

After the calls, add one comment that sums them up: the custodian most of them use (that's where a future custodian
connection should start), the must-haves several advisers named, and the price range they'd accept.

### Tax preparers and bookkeepers (3 calls)
Their self-employed clients often show up in April with nothing set aside. The idea to test: a Payday Split they can
hand to those clients, with a year-end summary coming back to them. That version involves no investing, so the legal
question may be simpler, but **ask the lawyer, don't assume** (question 7 in section 1). Find them the same way:
people you know, and local firms that work with self-employed people and small businesses. Same rules for the calls.

1. How many of your clients are self-employed, on commission or seasonal?
2. What goes wrong for them at tax time? How often do they owe a penalty for paying too little during the year?
3. What do you tell them to set aside, and do they?
4. Would an app that splits each payment they get (taxes, a cushion, spending) help? Would you hand it to clients?
5. What would you want back at year end: a summary, a file for your software?
6. Who would pay for it, your firm or the client? What feels fair?

Post notes the same way, as "Preparer [letter]".

## 3. Picking a first price

This is a menu for the owners, not a recommendation. Pick one shape and one number to **test** with pilot advisers.
Practice money means nothing is charged yet; #86 only calculates the bill.

### Three shapes, worked through
| Shape | 1 adviser, 50 accounts, about $10M | 2 advisers, 200 accounts, about $25M |
|---|---|---|
| **A. Per adviser + per account** (the issue's example: $99 a month per adviser + $2 a month per account) | $99 + $100 = **$199 a month** | $198 + $400 = **$598 a month** |
| **B. Flat by households** (example tiers: $149 up to 25 households, $299 up to 100, $499 up to 250) | about 25 households: **$149 a month** | about 100 households: **$299 a month** |
| **C. Share of assets** (example: 3 basis points a year, at least $99 a month) | $10M × 0.03% = $3,000 a year = **$250 a month** | $25M × 0.03% = $7,500 a year = **$625 a month** |

The B and C tier numbers are made up so there's something to react to. The household counts in B assume about two
accounts per household.

- **A** is easy to explain and grows as the adviser uses it more; small firms pay little.
- **B** is the simplest bill, and it's how several reporting tools charge.
- **C** grows with the assets you manage, but a fee tied to assets may matter for the lawyer's answer (question 3 in
  section 1). Ask before picking it.

### Sell what Altruist doesn't have (#272)
Altruist (in the table below) keeps portfolios on target with no software fee for accounts held there. So "we keep
portfolios on target" is hard to sell on its own: with shape A, a 50-account firm would pay us $199 a month for
something Altruist includes. What we could sell instead, the part it doesn't have:
1. **Payday Split under the adviser's name**, for clients who are self-employed, on commission or seasonal. It brings
   steady contact and deposits between yearly meetings.
2. **A heads-up list for the adviser:** who's short on taxes, whose cushion is low, who just got a big payment.
3. **Small clients they turn away today:** a simple plan the adviser approves, for accounts under their minimum.

Price shapes to test on calls (examples to react to, not decisions):
- **Payday Split for their clients:** $49 a month for up to 25 clients, $99 for up to 100.
- **With portfolios too:** shape A ($99 a month per adviser + $2 a month per account).

### What advisers pay for similar tools now
From the companies' own pages, checked Dec 15, 2026 (Altruist on Dec 17). Prices change, so check again before deciding.

| Tool | Published price | Source |
|---|---|---|
| Alphathena Essentials (models, rebalancing, direct indexing) | $399 a month for the first $25M on the platform (up to $5M of it direct-indexed, one custodian connection), then 3 basis points a year on assets above $25M and 10 on direct-indexed assets above $5M. For firms with $10M to $25M under management; month to month, no per-account fees. | [alphathena.com](https://alphathena.com/solutions/alphathena-essentials/) |
| Capitect (performance reporting; rebalancing is an add-on) | Retail: $215 a month up to 10 households, $385 up to 50, $500 for the first 100. The rebalancing add-on's price is on request. (XY Planning Network's member page, last updated August 2026.) | [XYPN help page](https://help.xyplanningnetwork.com/article/82-capitect) |
| Altruist (a custodian with its own software for advisers: account opening, trading, billing, reporting, and model portfolios with tax-sensitive rebalancing and tax-loss harvesting). Vanguard bought it (announced Aug 26, 2026, closed Dec 1, 2026); it still runs as its own business. | **No software fee for accounts held at Altruist.** Accounts held at other custodians: $1 a month each, with the first 100 free every month. Tax-loss harvesting is included at no extra charge on fee-based model-marketplace portfolios (its FAQ from July 2024). Optional "Altruist One" bundle: 0.01% of the account balance a month (about 0.12% a year), at least $1 a month per account, for premium tax and rebalancing tools, $0 trading fees on stocks and funds, and extra interest on cash. | [Pricing](https://altruist.com/legal/subscription-pricing/), [models](https://altruist.com/model-marketplace/), [tax FAQ](https://altruist.com/guidance/taxiq-faqs), [Altruist One](https://altruist.com/one/), [Vanguard's announcement](https://corporate.vanguard.com/content/corporatesite/us/en/corp/who-we-are/pressroom/press-release-vanguard-completes-acquisition-of-altruist-120126.html) |
| Blueleaf (reporting; billing and rebalancing are add-ons) | No public price. Priced per client household ("1 or 10 accounts = same price"); quote on request. | [blueleaf.com/pricing](https://blueleaf.com/pricing) |

The big platforms advisers mention (Orion, Black Diamond, Tamarac, Addepar) don't publish prices.

**Record the choice** as one row in `DECISIONS.md`: date, the price to test (for example "$99 a month per adviser
+ $2 per account, practice pilots only"), why (what advisers said), and who decided.
