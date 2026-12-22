# Security checklist (owners)

Settings that only an owner can change, because they live in your accounts, not in the code. Each one takes a
minute or two. Tick them off in the pull request or issue that sent you here. Redo the "monthly" ones on the first
Monday of each month.

## What the code already does (nothing for you to do)
- **Every connection is encrypted** (HTTPS/TLS 1.2 or 1.3) between phones, the website, the database and the bot.
  Supabase also encrypts the stored data on disk.
- **Each client can only see their own data**, enforced by the database itself (row-level security), not by the app.
- **Staff powers need a two-step code**, and every staff action is logged. Everyone is signed out after 2 idle hours.
  After 30 idle minutes, Admin asks staff for the 2-step code again before it opens (decided Dec 15, 2026; staff
  used to be signed out at 30 minutes). That 30-minute lock is enforced by the app: the database still accepts the
  staff session until it signs out. Making the database require a recent code too is an owner SQL change (see DECISIONS.md).
- **Scripts are locked down on the live site:** the site only runs our own scripts (checked by fingerprint). An
  injected script is refused by the browser. This is tested on every pull request.
- **The app refuses to run inside another site's frame** (stops "clickjacking").
- **No keys in the code or the website**; the site build refuses to publish if it finds one.
- **Code scanning** (GitHub CodeQL) looks for security bugs on every pull request and every Monday.

## Your accounts: turn on two-step sign-in everywhere (once)
Anyone who gets into one of these accounts gets into Keelstrand.
- [ ] **GitHub** (both owners): Settings → Password and authentication → Two-factor authentication → enable (an
      authenticator app or a passkey, not text messages).
- [ ] **Supabase** (both owners): Account → Security → Multi-factor authentication → enable. Then the organization:
      Organization settings → Security → **Require MFA** for all members.
- [ ] **Gmail `ballastline.app@gmail.com`**: myaccount.google.com → Security → 2-Step Verification → on. (The bot's
      app password keeps working.)
- [ ] **ntfy**: the alert topic name is the only "password" for the phone alerts. Never post it publicly.

## Supabase (once, then the Advisor monthly)
- [ ] **Authentication → Sign In / Providers → Email**: "Confirm email" ON; "Secure email change" ON; "Secure
      password change" ON; minimum password length **10**; password requirements "letters and digits".
- [ ] **Authentication → Rate Limits**: keep the defaults or lower them (sign-ups and sign-ins per hour per address).
- [ ] **Authentication → Attack Protection**: "Prevent use of leaked passwords" ON (needs the Pro plan, $25/month:
      do it before real money). CAPTCHA (Cloudflare Turnstile) too, when we launch publicly (tell Claude; the
      website's script rule must allow it).
- [ ] **Database → Settings → SSL Configuration**: "Enforce SSL on incoming connections" ON.
- [ ] **Database → Settings → Network Restrictions**: allow only the places that need to connect directly to the
      database. (The app and the bot use the web API, which this doesn't affect.)
- [ ] **Once: paste `bot/supabase_monthly_check.sql`** into the SQL Editor and run it. After that **the bot runs the
      database self-check by itself on the first morning of every month** and pings both owners' phones (and
      Admin → Alerts) with "all clear" or the list of things to fix, plus the staff accounts to confirm. You can
      still run `bot/security_check.sql` by hand any time (read-only).
- [ ] **Monthly: Advisors → Security Advisor** → fix anything red (the monthly ping reminds you).
- [ ] **Monthly: who has access.** Admin → More → Oversight → Access review, and Supabase → Organization → Team.

## GitHub repository (once)
- [ ] **Settings → Code security**: Dependabot alerts ON, Dependabot security updates ON, **Secret scanning ON with
      Push protection ON** (blocks a commit that contains a key), **Private vulnerability reporting ON**.
- [ ] **Settings → Collaborators**: only people who need it, and with the lowest role that works.
- [ ] Tokens: `token-check.yml` warns before tokens expire. When you make a new one, give it only this repository
      and only the permissions listed in HOW_IT_WORKS.md.

## Before real money
- [ ] **Move the website off GitHub Pages** (Cloudflare Pages or similar, with our own domain). GitHub Pages can't
      send security headers, so some protections only exist as a `<meta>` tag today. With real headers we add
      HSTS (always HTTPS), frame blocking at the server, and stricter isolation.
- [ ] **Supabase Pro plan** (leaked-password check, daily backups you can restore, longer logs).
- [ ] **An outside security test** (a penetration test) and a written incident-response plan (Regulation S-P).
- [ ] **Cyber insurance** (see `legal/business-terms.html`, section 13).

## If something goes wrong
1. Admin → Today → System → **Pause all trading** stops every bot.
2. Rotate the key that may have leaked (Supabase → Project Settings → API Keys; GitHub → Settings → Secrets).
3. Email the person who found it (`SECURITY.md`), write down what happened and when, and open an "Incident report" issue.
