"""Warn the owners before the tokens that keep Ballastline running expire (issue #62).

Runs once a day from .github/workflows/token-check.yml. It checks:
  - PORTFOLIO_GH_TOKEN (auto-merge, keep-current): GitHub reports its expiry date in a response header.
  - The github_wake_token in the Supabase Vault (the 15-minute alarm and instant wake-ups) and the Claude key
    (CLAUDE_CODE_OAUTH_TOKEN): nothing here can read those, so the owners type their expiry dates into the
    repository variables WAKE_TOKEN_EXPIRES and CLAUDE_TOKEN_EXPIRES (YYYY-MM-DD) when they make them.
14 days before, 3 days before, and every day from 1 day before: a phone ping (ntfy) and one open GitHub issue.
Never prints a token.

It also tries the saved database password (PORTFOLIO_DB_URL, #259) with `select 1` and nothing else, so a wrong one is
found before an approved database update fails on it (#256). If it fails: one phone ping and one owner-action issue with
the clicks to fix it (no ping on the following days while that issue is open); once it works again the issue closes
itself. The issue says only what kind of problem it is, never the address or the user name: this repo is public.
"""
import json
import os
import subprocess
import sys
import urllib.request
from datetime import date, datetime

REPO = os.environ.get("GITHUB_REPOSITORY", "sumba32/portfolio")
TODAY = date.fromisoformat(os.environ["TODAY"]) if os.environ.get("TODAY") else date.today()
DRY = os.environ.get("DRY_RUN") == "1"
PING_DAYS = {14, 3}


def gh_token_expiry(token):
    """The expiry date GitHub reports for this token, None if it never expires, or 'bad' if GitHub refuses it."""
    req = urllib.request.Request("https://api.github.com/rate_limit", headers={
        "Authorization": "Bearer " + token, "Accept": "application/vnd.github+json", "User-Agent": "ballastline-token-check"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.headers.get("github-authentication-token-expiration", "")
    except urllib.error.HTTPError as e:
        return "bad" if e.code == 401 else None
    except Exception as e:   # GitHub unreachable: say so and try again tomorrow
        print("Couldn't reach GitHub to check PORTFOLIO_GH_TOKEN:", type(e).__name__)
        return None
    # looks like "2027-03-01 00:00:00 UTC" (or "... -0800")
    return date.fromisoformat(raw.strip()[:10]) if raw.strip() else None


def parse_day(text):
    try:
        return date.fromisoformat((text or "").strip()[:10])
    except ValueError:
        return None


def checks():
    """[(name, what it runs, expiry date or None or 'bad', where to renew)]"""
    out = []
    tok = os.environ.get("GH_TOKEN_TO_CHECK", "")
    if tok:
        out.append(("PORTFOLIO_GH_TOKEN", "auto-merge and keeping pull requests up to date", gh_token_expiry(tok),
                    "make a new fine-grained token (this repo only: Contents, Pull requests and Workflows, read and write), "
                    "then GitHub > Settings > Secrets and variables > Actions > PORTFOLIO_GH_TOKEN > Update"))
    for var, name, what, how in (
        ("WAKE_TOKEN_EXPIRES", "github_wake_token (Supabase Vault)", "the 15-minute alarm and instant wake-ups after approvals",
         "make a new token, run the set-token step in bot/supabase_instant.sql with it, then update the WAKE_TOKEN_EXPIRES variable"),
        ("CLAUDE_TOKEN_EXPIRES", "CLAUDE_CODE_OAUTH_TOKEN", "@claude in GitHub and Claude's reviews",
         "run `claude setup-token`, update the secret, then update the CLAUDE_TOKEN_EXPIRES variable")):
        raw = os.environ.get(var, "")
        if raw.strip():
            out.append((name, what, parse_day(raw) or "unreadable", how))
    return out


def decide(items):
    """Lines worth a ping today, and lines for the issue (anything within 14 days or broken)."""
    ping, issue = [], []
    for name, what, exp, how in items:
        if exp == "bad":
            line = f"{name} no longer works (GitHub refused it). It runs {what}. To fix: {how}."
            ping.append(line); issue.append(line); continue
        if exp == "unreadable":
            issue.append(f"The expiry date set for {name} isn't a date like 2027-03-01. Fix the repository variable."); continue
        if exp is None:
            continue
        left = (exp - TODAY).days
        if left > 14:
            continue
        when = f"expired on {exp}" if left < 0 else "expires today" if left == 0 else f"expires in {left} day{'s' if left != 1 else ''} ({exp})"
        line = f"{name} {when}. It runs {what}. To renew: {how}."
        issue.append(line)
        if left in PING_DAYS or left <= 1:
            ping.append(line)
    return ping, issue


def api(method, path, body=None):
    tok = os.environ.get("GITHUB_TOKEN", "")
    req = urllib.request.Request("https://api.github.com/" + path, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json", "User-Agent": "ballastline-token-check"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read() or "null")


# ---------------------------------------------------------------- the saved database password (#259)
DB_MARK = "<!-- db-password-check -->"          # how this check (and owner-check.yml) finds its issue
DB_TITLE = "The saved database password (PORTFOLIO_DB_URL) is not working"
# what psql says -> plain words (the same reasons as apply-sql.yml). Never the raw message: it names the host and user.
DB_REASONS = (
    ("password authentication failed", "the password in PORTFOLIO_DB_URL is wrong (or the database password was reset after it was saved)."),
    ("Tenant or user not found", "the user name is wrong. Copy the Session pooler string again; the user looks like postgres.auuej..."),
    ("Network is unreachable", "GitHub couldn't reach that address. Use the Session pooler string (it ends in pooler.supabase.com:5432/postgres), not the direct one."),
    ("could not translate host", "GitHub couldn't reach that address. Use the Session pooler string (it ends in pooler.supabase.com:5432/postgres), not the direct one."),
    ("timeout", "the database didn't answer in time. If it happens again tomorrow, check that the Supabase project isn't paused."),
    ("invalid", "the address is malformed. If the password has symbols like @ # / : ? or %, reset it to letters and numbers only and save the string again."),
    ("missing", "the address is malformed. If the password has symbols like @ # / : ? or %, reset it to letters and numbers only and save the string again."),
    ("URI", "the address is malformed. If the password has symbols like @ # / : ? or %, reset it to letters and numbers only and save the string again."),
)
DB_FIX = ("1. Supabase → **Connect** → **Session pooler** → copy the connection string, with the current database password in it.\n"
          "2. GitHub → **Settings** → **Secrets and variables** → **Actions** → **PORTFOLIO_DB_URL** → **Update**.\n"
          "3. Actions → **Token check** → **Run workflow**. This issue closes itself once it connects.")


def db_check(url, run=subprocess.run):
    """'ok', 'missing' (no secret saved), or the plain-words reason it couldn't connect."""
    if not url:
        return "missing"
    if not url.startswith(("postgres://", "postgresql://")):
        return "PORTFOLIO_DB_URL should start with postgresql:// . Copy it again from Supabase → Connect → Session pooler."
    if "YOUR-PASSWORD" in url:
        return "PORTFOLIO_DB_URL still says [YOUR-PASSWORD]. Put the database password in its place."
    try:
        r = run(["psql", url, "-v", "ON_ERROR_STOP=1", "-tAc", "select 1"], capture_output=True, text=True, timeout=60,
                env=dict(os.environ, PGCONNECT_TIMEOUT="20"))
    except subprocess.TimeoutExpired:
        return dict(DB_REASONS)["timeout"]
    except OSError:
        return "the check itself couldn't run (psql is missing on the runner). Nothing is known about the password."
    if r.returncode == 0 and r.stdout.strip() == "1":
        return "ok"
    err = r.stderr or ""
    return next((why for key, why in DB_REASONS if key in err), "it couldn't connect for another reason (see the Token check run's log).")


def db_part(url, api, ping, run=subprocess.run, today=None):
    """Try the password; open, update or close the one issue about it. Returns what it did (for the log and tests)."""
    today = today or TODAY
    result = db_check(url, run)
    if result == "missing":
        print("No PORTFOLIO_DB_URL secret: approved database updates can't run by themselves (the owners run them by hand).")
        return "missing"
    open_issues = api("GET", f"repos/{REPO}/issues?state=open&labels=owner-action&per_page=100") or []
    mine = next((i for i in open_issues if DB_MARK in (i.get("body") or "")), None)
    if result == "ok":
        print("Database password: OK (select 1 worked).")
        if not mine:
            return "quiet"
        api("POST", f"repos/{REPO}/issues/{mine['number']}/comments", {"body": f"The daily check connected fine on {today}. Closing."})
        api("PATCH", f"repos/{REPO}/issues/{mine['number']}", {"state": "closed"})
        return "closed"
    print("Database password: NOT working:", result)
    body = (f"{DB_MARK}\nThe daily check ({today}) couldn't sign in to the database with the saved `PORTFOLIO_DB_URL`: {result}\n\n"
            "**Why it matters:** approved database updates (`bot/supabase_*.sql`) can't run until this is fixed, and they fail "
            "after the code that needs them is already live (#256).\n\n**To fix (an owner: secrets live on the repo owner's account)**\n"
            + DB_FIX + "\n\nOpened by the daily token check (.github/workflows/token-check.yml).")
    if mine:                                   # already told: keep the issue current, no second ping
        api("PATCH", f"repos/{REPO}/issues/{mine['number']}", {"body": body})
        return "still broken"
    mine = api("POST", f"repos/{REPO}/issues", {"title": DB_TITLE, "body": body, "labels": ["owner-action"]})
    ping("Ballastline: the database password doesn't work", f"{result} Database updates can't run until it's fixed.", (mine or {}).get("html_url", ""))
    return "opened"


def ntfy(title, text, click=""):
    topic = os.environ.get("NTFY", "")
    if not topic:
        return
    req = urllib.request.Request("https://ntfy.sh/" + topic, data=text.encode()[:3000], method="POST",
                                 headers={"Title": title, "Tags": "warning", "Click": click})
    try:
        urllib.request.urlopen(req, timeout=10)
    except Exception as e:   # a missed ping isn't worth failing the check; the issue is there
        print("ntfy ping failed:", e)


def main():
    if DRY:
        print("Database:", db_check(os.environ.get("DB_URL", "")))
    else:
        try:
            db_part(os.environ.get("DB_URL", ""), api, ntfy)
        except Exception as e:   # GitHub's API hiccuped: the token check below still runs
            print("Couldn't finish the database password check:", type(e).__name__)
    items = checks()
    for name, _, exp, _ in items:
        print(f"{name}: {'no expiry date' if exp is None else exp}")
    ping, issue = decide(items)
    if not issue:
        print("Nothing expires in the next 14 days.")
        return 0
    title = "A token that keeps Ballastline running expires soon"
    body = ("\n".join("- " + x for x in issue) + "\n\nThis issue was opened by the daily token check (.github/workflows/token-check.yml). "
            "Close it after renewing. If a token expires, things stop quietly: see docs/HOW_IT_WORKS.md, Key facts.")
    if DRY:
        print("PING:" if ping else "no ping today", *ping, sep="\n  ")
        print("ISSUE:", title, body, sep="\n")
        return 0
    open_issues = api("GET", f"repos/{REPO}/issues?state=open&labels=owner-action&per_page=100") or []
    mine = next((i for i in open_issues if i.get("title") == title), None)
    if mine:
        api("PATCH", f"repos/{REPO}/issues/{mine['number']}", {"body": body})
    else:
        mine = api("POST", f"repos/{REPO}/issues", {"title": title, "body": body, "labels": ["owner-action"]})
    if ping:
        ntfy("Ballastline: a token expires soon", "\n".join(ping), mine.get("html_url", ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
