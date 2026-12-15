# Sign in with Google (and Apple or Microsoft later)

The buttons are built into the app (`OAUTH` in `index.html`). Each one appears **only after its provider is switched on
in Supabase**: the app reads Supabase's public settings, so nothing half-set-up ever shows to clients.

## Turn on Google (about 15 minutes, free)

**1. Google Cloud** (sign in with the Ballastline Gmail, `ballastline.app@gmail.com`)
1. Go to https://console.cloud.google.com → project picker at the top → **New project** → name it `Ballastline` → Create.
2. Left menu → **Google Auth Platform** → **Get started**:
   - **App name:** `Ballastline`. **Support email:** the Ballastline Gmail.
   - **Audience:** External.
   - **Contact email:** the Ballastline Gmail → Create.
3. **Branding:** add the logo (`view/icon.png`, 512×512), home page `https://sumba32.github.io/portfolio/`, privacy policy
   `https://sumba32.github.io/portfolio/legal/privacy.html`, terms `https://sumba32.github.io/portfolio/legal/agreement.html` → Save.
4. **Data Access** → Add or remove scopes → tick `openid`, `.../auth/userinfo.email`, `.../auth/userinfo.profile` → Update → Save.
   These are basic scopes, so Google doesn't need to review the app.
5. **Audience** → **Publish app** (otherwise only listed test users can sign in).
6. **Clients** → **Create client** → type **Web application** → name `Ballastline web`:
   - **Authorized JavaScript origins:** `https://sumba32.github.io`
   - **Authorized redirect URIs:** `https://auuejxbdlpokmjyirtzc.supabase.co/auth/v1/callback`
   - Create → keep the window with the **Client ID** and **Client secret** open.

**2. Supabase**
1. Authentication → **Sign In / Providers** → **Google** → turn it on → paste the Client ID and Client secret → Save.
   (Never paste the secret anywhere else: not in chat, not in the repo.)
2. Authentication → **URL Configuration**: Site URL `https://sumba32.github.io/portfolio/`, and the same address under
   Redirect URLs (it's probably already there for the email links).

That's it: reload the app and "Sign in with Google" appears on the sign-in and sign-up pages.

## How it behaves
- **New people** who use Google skip the sign-up form, so the app asks one question first: the state they live in
  (Google doesn't tell us, and it decides which rules apply). Their name comes from Google and they can correct it.
- **Invite-only sign-ups:** Google can't carry an invite code, so a brand-new Google sign-up is refused while
  sign-ups are invite-only, and the app tells them to sign up with email and their code. Existing clients can still
  sign in with Google any time.
- **Same email, two ways in:** someone who signed up with email and later uses Google with the same address gets the
  same account (Supabase links them once Google confirms the email).
- **Staff** still need their two-step code after Google.
- **Google's screen** shows `auuejxbdlpokmjyirtzc.supabase.co` as where you're signing in. A custom sign-in domain
  (like `auth.ballastline.com`) needs our own domain and Supabase's paid custom-domain add-on; worth it before launch.

## Apple and Microsoft (later)
- **Apple** needs an Apple Developer account ($99 a year) and a "Services ID". If we ever ship an iPhone app that
  offers Google sign-in, Apple's App Store rules ask for an equally private option too, and Sign in with Apple is the usual one.
- **Microsoft:** free, through Azure (Microsoft Entra) → App registrations; Supabase calls it the "Azure" provider.
Switch either on in Supabase and its button appears by itself; no code change.
