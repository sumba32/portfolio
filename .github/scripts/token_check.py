"""Warn the owners before the tokens that keep Ballastline running expire (issue #62).

Runs once a day from .github/workflows/token-check.yml. It checks:
  - PORTFOLIO_GH_TOKEN (auto-merge, keep-current): GitHub reports its expiry date in a response header.
  - The github_wake_token in the Supabase Vault (the 15-minute alarm and instant wake-ups) and the Claude key
    (CLAUDE_CODE_OAUTH_TOKEN): nothing here can read those, so the owners type their expiry dates into the
    repository variables WAKE_TOKEN_EXPIRES and CLAUDE_TOKEN_EXPIRES (YYYY-MM-DD) when they make them.
14 days before, 3 days before, and every day from 1 day before: a phone ping (ntfy) and one open GitHub issue.
Never prints a token.
"""
import json
import os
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


def main():
    items = checks()
    for name, _, exp, _ in items:
        print(f"{name}: {'no expiry date' if exp is None else exp}")
    ping, issue = decide(items)
    if not issue:
        print("Nothing expires in the next 14 days.")
        return 0
    title = "A token that keeps Ballastline running expires soon"
    body = ("\n".join("- " + x for x in issue) + "\n\nThis issue was opened by the daily token check (.github/workflows/token-check.yml). "
            "Close it after renewing. If a token expires, things stop quietly: see CLAUDE.md, Key facts.")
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
    topic = os.environ.get("NTFY", "")
    if ping and topic:
        req = urllib.request.Request("https://ntfy.sh/" + topic, data="\n".join(ping).encode()[:3000], method="POST",
                                     headers={"Title": "Ballastline: a token expires soon", "Tags": "warning", "Click": mine.get("html_url", "")})
        try:
            urllib.request.urlopen(req, timeout=10)
        except Exception as e:   # a missed ping isn't worth failing the check; the issue is there
            print("ntfy ping failed:", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
