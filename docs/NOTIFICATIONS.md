# Phone notifications (issue #53)

Clients can get real phone notifications from Ballastline without an App Store app ("web push"). Phones allow this
for web apps added to the home screen (iPhone and iPad need iOS 16.4 or newer; Android and computers work in the
browser too).

**Split of the work**
- **App side (done, `index.html` + `sw.js`):** the on/off switch in Settings → Notifications, the choice of kinds, a
  test notification, the "Add to your home screen" guide (`#install`, linked from Settings and Help), and the code
  that shows a notification and opens the right screen when it's tapped.
- **Bot side (done, `bot/portfolio_bot/push.py`):** sends them after each run, using the list and wording below; removes phones that unsubscribed; Admin → Bots → Test clients → "Send a test notification to my phone".
- **Owners:** make the sending key pair (see the end). Done Dec 14, 2026: the public half is in `CFG.pushKey`.

## The rules
1. Only saving and plan news. **Never** "the market moved", price alerts, or anything that nudges someone to trade.
2. **No dollar amounts or balances** in a notification: it shows on the lock screen, where anyone can read it.
3. Useful, never spammy: at most one notification per kind per day, and a newer one replaces the older one (same `tag`).
4. Plain words, like the rest of the app.

## What gets a notification
Each kind has its own setting in the client's settings (`client_data.data.settings`). A kind is **on unless the
setting is `false`**. Send only to clients who have at least one device in `settings.pushDevices`.

| Setting | When the bot sends it | Title | Body | `url` | `tag` |
|---|---|---|---|---|---|
| `pushApprove` | Alert "Plan ready" (trades waiting for the client's OK) | Trades are waiting for your OK | Your bot made a plan. Tap to review it. | `#approve` | `approve` |
| `pushTraded` | Alert "Traded" | Your bot made trades | Tap to see what changed and why. | `#activity` | `traded` |
| `pushStatement` | When the monthly statement is emailed (`send_emails`) | Your {Month} statement is ready | Your account record for {Month} is in Documents. | `#documents` | `statement` |
| `pushMilestones` | The client's first trades are placed (once) | Your practice account is invested | Your bot placed its first trades on your plan. | `#activity` | `milestone` |
| `pushMilestones` | One year after the plan was made or last checked (`checkin`, else `plan.made`), once | Time for your yearly check-in | Has anything changed? It takes a minute. | `#home` | `milestone` |
| `pushTax` | A week before an IRS estimated tax date, if the client set money aside for it in Payday Split and hasn't marked it paid (`push.tax_due`, once per date) | Estimated tax due {Mon D} | You set money aside for it with Payday Split. Tap to see your total. | `#payday` | `tax` |
| `pushNews` | An owner sends it: Admin → More → Tools → Talk to clients (at most one a day; no dollar amounts or percentages) | The owner's title | The owner's message (up to 140 characters) | `#home` | `news` |

The weekly summary stays email-and-app only (no notification), to keep things quiet.

## Where the addresses are
`client_data.data.settings.pushDevices` is a list (newest first, at most 5) of:
```json
{"endpoint": "https://…", "p256dh": "…", "auth": "…", "device": "iPhone", "added": "2026-12-14"}
```
`endpoint` + `p256dh` + `auth` is the standard web-push subscription. The bot can already read settings with
`cloud.contacts()`. If the push service answers **404 or 410**, that device is gone: remove it from the list. The
app adds devices back on its own when they're still in use.

Signing out removes that device. "Sign out everywhere" clears the whole list.

## What to send
A web-push message (encrypted, VAPID-signed; in Python the `pywebpush` package does this) whose data is JSON:
```json
{"title": "Trades are waiting for your OK", "body": "Your bot made a plan. Tap to review it.", "url": "#approve", "tag": "approve"}
```
`url` must be an app screen like `#approve` (anything else opens `#home`). Use a short time-to-live (about 12 hours),
so an old "waiting for your OK" doesn't arrive days later.

## What the owners need to do (once)
1. Make a VAPID key pair, for example with `npx web-push generate-vapid-keys`.
2. **Private key:** GitHub → Settings → Secrets → Actions → new secret `PORTFOLIO_PUSH_PRIVATE_KEY`. Never in the repo.
3. **Public key** (public by design, like the Supabase publishable key): paste it into `pushKey` in `CFG` near the
   top of the script in `index.html` (a normal pull request; bump `sw.js`).
4. Until the public key is set, clients can already switch notifications on: the app saves their choice, tells them
   it's almost ready, and connects their device by itself the next time they open the app after the key is added.


## Testing that it really works
Settings → Notifications → **Send a test notification** asks the bot to send a real one through the same path as
every other notification (needs `bot/supabase_push_test.sql`; staff can always do it). The app then shows what
happened on each device, for example "iPhone: sent; Windows computer: no longer connected". "Sent" means the
phone's push service accepted it: if nothing appears, check that notifications for Ballastline are allowed and that
Focus or Do Not Disturb is off. On iPhone, notifications only work from the home-screen app (iOS 16.4+), not a
Safari tab. Failed sends on our side are also listed in the run log, and the owners get one ping a day about them.
