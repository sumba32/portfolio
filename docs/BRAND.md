# Ellesmont brand and launch kit (issue #49)

Ethan leads the brand; Codex does the visual design. This page is the kit for social accounts and sharing.
The look itself lives in `index.html` (the colors at "Coastal client interface", then the "Ellesmont look" block) and the icon in `view/icon*.png`.

## The basics
- **Name:** Ellesmont (one word, capital E only), said "ELLZ-mont". It was Ballastline, then Keelstrand, until December 2026 (#438); the support email address still says so.
- **Slogan:** Your plan. Your pace.
- **What it is, in one line:** Long-term investing on autopilot: a plan that fits your age and comfort with risk,
  low-cost index funds, and a bot that keeps you on track.
- **Right now:** a test version with practice money and real prices. Not a registered investment adviser yet.
- **Links:** app https://sumba32.github.io/portfolio/ · waitlist https://sumba32.github.io/portfolio/#waitlist ·
  lessons https://sumba32.github.io/portfolio/#learn

## Logo and colors
- **Logo:** Three Ridges, three folded ridges that make an E. Each is a part of a plan: US stocks (blue, bottom),
  international stocks (gold, middle), bonds (cream, top; navy on light backgrounds). Files: `el-assets/mark-dark.svg`,
  `el-assets/mark-light.svg`, and `ellesmont.svg` (on a tile). Don't stretch it, recolor it or put it on a busy photo.
- **Profile picture:** `view/icon.png` (512 × 512). It's also the picture shown when someone shares a link to the app.
- **Colors**, from `index.html`. Gains are always green, never the brand color.

| Use | Dark theme | Light theme |
|---|---|---|
| Page | `#050b1c` | `#f6f8fd` |
| Cards | `#0c1630` | `#ffffff` |
| Text | `#f6f2e6` | `#0a1838` |
| Buttons | gold `#f0c36b` | blue `#174fb0` |
| US stocks | `#3f8ff5` | `#1f72e6` |
| International stocks | `#e6b45a` | `#dd9a26` |
| Bonds | `#fbeecb` | `#1c377c` |
| Gains | `#63d79e` | `#0f6b42` |

- **Type:** Bricolage Grotesque, narrow and bold, for headlines and big numbers. Figtree for everything else.
- **Shape:** pages are open sections split by thin lines, with the title beside the content on wide screens. Only something that needs you gets a box. Slanted edges follow the logo's ridges. The homepage mountains are drawn from the real plan rules, so never swap them for made-up shapes. They're folded paper: flat facets, a flat sun with flat rings, no glow or blur. Every number in a homepage scene is a labeled example.

## Bios, ready to paste
Character limits change, so check each platform before pasting.

- **Short (TikTok, about 80 characters):** Long-term investing on autopilot. Test version, practice money only.
- **Instagram / X (under 150 characters):** Long-term investing on autopilot: a plan for your age, cheap index funds, a bot that keeps you on track. Test version: practice money only.
- **LinkedIn tagline:** Automated long-term investing for everyday people. Currently a test version with practice money; not yet a registered investment adviser.

## Setting up the accounts (owners do this)
1. Pick a handle. Check the same one is free everywhere first: `ellesmont`, then `ellesmontapp`, then `ellesmont.app`.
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

Before Ellesmont goes public with real money, the owners plan to have a compliance consultant review the site and
posts (HOW_IT_WORKS.md, "What's next").

## The waitlist
- The page is `#waitlist`, linked from the site footer. People leave an email (and an optional first name) to hear
  once when real accounts open.
- Admin → More → Tools → **Waitlist** lists everyone, with Download CSV and Remove (for removal requests).
- It needs `bot/supabase_waitlist.sql` to be run once (owners). Until then, the page asks people to email us instead.
- Nobody is emailed automatically. Emailing the list is an owners' decision.
