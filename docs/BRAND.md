# Keelstrand brand and launch kit (issue #49)

Ethan leads the brand; Codex does the visual design. This page is the kit for social accounts and sharing.
The look itself lives in `index.html` (the "harbor guide" style) and the icon in `view/icon*.png`.

## The basics
- **Name:** Keelstrand (one word, capital K only). It was Ballastline until December 2026 (#395); the support email address still says so.
- **What it is, in one line:** Long-term investing on autopilot: a plan that fits your age and comfort with risk,
  low-cost index funds, and a bot that keeps you on track.
- **Right now:** a test version with practice money and real prices. Not a registered investment adviser yet.
- **Links:** app https://sumba32.github.io/portfolio/ · waitlist https://sumba32.github.io/portfolio/#waitlist ·
  lessons https://sumba32.github.io/portfolio/#learn

## Logo and colors
- **Profile picture:** `view/icon.png` (512 × 512). It's also the picture shown when someone shares a link to the app.
- **Colors** (light theme, from `index.html`):

| Use | Color |
|---|---|
| Main green (buttons, links) | `#096951` |
| Dark text | `#193B37` |
| Sky | `#CEEBFC` |
| Sea | `#DFF4FA` |
| Sun | `#FFF1BB` |
| Page background | `#F1F8FB` |

- **Type:** a rounded, friendly sans (the app uses the device's rounded system font, then Avenir Next).

## Bios, ready to paste
Character limits change, so check each platform before pasting.

- **Short (TikTok, about 80 characters):** Long-term investing on autopilot. Test version, practice money only.
- **Instagram / X (under 150 characters):** Long-term investing on autopilot: a plan for your age, cheap index funds, a bot that keeps you on track. Test version: practice money only.
- **LinkedIn tagline:** Automated long-term investing for everyday people. Currently a test version with practice money; not yet a registered investment adviser.

## Setting up the accounts (owners do this)
1. Pick a handle. Check the same one is free everywhere first: `keelstrand`, then `keelstrandapp`, then `keelstrand.app`.
2. Sign up with the business email (`ballastline.app@gmail.com`), not a personal one, so both owners can get in.
3. Turn on two-step sign-in for every account. Keep the passwords in a password manager both owners can use, never in this repo or a chat.
4. Use the bio above, `view/icon.png` as the picture, and the app link.

## What we post (and what we never post)
**Good posts:** short lessons from the Learn tab (one idea per post), how the app works, what we're building and
why, behind-the-scenes from two founders, and "join the waitlist".

**Never:**
- Performance claims: no returns, "beats the market", or screenshots of practice gains. Practice results aren't real results.
- Testimonials or reviews, including from testers.
- Advice to a specific person ("you should buy…"), or posts about what the market will do.
- Anything that hides that this is a test version with practice money.

Before Keelstrand goes public with real money, the owners plan to have a compliance consultant review the site and
posts (HOW_IT_WORKS.md, "What's next").

## The waitlist
- The page is `#waitlist`, linked from the site footer. People leave an email (and an optional first name) to hear
  once when real accounts open.
- Admin → More → Tools → **Waitlist** lists everyone, with Download CSV and Remove (for removal requests).
- It needs `bot/supabase_waitlist.sql` to be run once (owners). Until then, the page asks people to email us instead.
- Nobody is emailed automatically. Emailing the list is an owners' decision.
