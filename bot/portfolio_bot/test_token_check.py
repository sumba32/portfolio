"""The daily token check also tries the saved database password (#259). Fake psql and a fake GitHub: nothing real runs."""
import importlib.util
import os
import subprocess
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("token_check", os.path.join(HERE, "..", "..", ".github", "scripts", "token_check.py"))
TC = importlib.util.module_from_spec(spec)
spec.loader.exec_module(TC)

URL = "postgresql://postgres.auuejxbdlpokmjyirtzc:s3cret@aws-0-us-west-1.pooler.supabase.com:5432/postgres"
WRONG = ('psql: error: connection to server at "aws-0-us-west-1.pooler.supabase.com" (52.8.1.2), port 5432 failed: '
         'FATAL:  password authentication failed for user "postgres.auuejxbdlpokmjyirtzc"')


def psql(code=0, out="1\n", err=""):
    calls = []

    def run(cmd, **kw):
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, code, out, err)
    run.calls = calls
    return run


class GitHub:
    """Open issues, plus everything the check sent."""
    def __init__(self, issues=()):
        self.issues, self.sent, self.pings = list(issues), [], []

    def api(self, method, path, body=None):
        self.sent.append((method, path, body))
        if method == "GET":
            return self.issues
        if method == "POST" and path.endswith("/issues"):
            new = {"number": 300, "html_url": "https://github.com/x/y/issues/300", "body": body["body"]}
            self.issues.append(new)
            return new
        return {}

    def ping(self, title, text, click=""):
        self.pings.append((title, text, click))


def test_a_good_password_stays_quiet():
    gh = GitHub()
    run = psql()
    assert TC.db_part(URL, gh.api, gh.ping, run) == "quiet"
    assert run.calls[0][-1] == "select 1", "it runs select 1 and nothing else"
    assert gh.pings == [] and [s[0] for s in gh.sent] == ["GET"]


def test_a_wrong_password_pings_once_and_not_every_day():
    gh = GitHub()
    assert TC.db_part(URL, gh.api, gh.ping, psql(2, "", WRONG), today=date(2026, 12, 17)) == "opened"
    title, body, labels = gh.sent[-1][2]["title"], gh.sent[-1][2]["body"], gh.sent[-1][2]["labels"]
    assert labels == ["owner-action"] and TC.DB_MARK in body and "password in PORTFOLIO_DB_URL is wrong" in body
    assert "Session pooler" in body and "Token check" in body, "the issue says exactly what to click"
    assert len(gh.pings) == 1 and "issues/300" in gh.pings[0][2]
    for leak in ("auuejxbdlpokmjyirtzc", "pooler.supabase.com\"", "52.8.1.2", "s3cret"):
        assert leak not in body and leak not in gh.pings[0][1], f"{leak} must never be written down: this repo is public"
    assert TC.db_part(URL, gh.api, gh.ping, psql(2, "", WRONG), today=date(2026, 12, 18)) == "still broken"
    assert len(gh.pings) == 1, "no second ping while the issue is open"
    assert gh.sent[-1][0] == "PATCH" and "2026-12-18" in gh.sent[-1][2]["body"]


def test_fixed_closes_the_issue_by_itself():
    gh = GitHub([{"number": 300, "body": TC.DB_MARK + "\nbroken"}])
    assert TC.db_part(URL, gh.api, gh.ping, psql(), today=date(2026, 12, 19)) == "closed"
    assert ("PATCH", f"repos/{TC.REPO}/issues/300", {"state": "closed"}) in gh.sent and gh.pings == []


def test_a_missing_secret_says_so(capsys):
    gh = GitHub()
    assert TC.db_part("", gh.api, gh.ping, psql()) == "missing"
    assert "No PORTFOLIO_DB_URL secret" in capsys.readouterr().out and gh.sent == [] and gh.pings == []


def test_plain_reasons():
    assert "YOUR-PASSWORD" in TC.db_check("postgresql://postgres:[YOUR-PASSWORD]@x:5432/postgres", psql())
    assert "start with postgresql://" in TC.db_check("https://x.supabase.co", psql())
    assert "user name is wrong" in TC.db_check(URL, psql(2, "", "FATAL: Tenant or user not found"))
    assert "Session pooler" in TC.db_check(URL, psql(2, "", "could not translate host name \"db.x.supabase.co\""))
    other = TC.db_check(URL, psql(2, "", "FATAL: something new at aws-0-us-west-1.pooler.supabase.com"))
    assert "another reason" in other and "pooler" not in other

    def slow(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd, 60)
    assert "didn't answer in time" in TC.db_check(URL, slow)
