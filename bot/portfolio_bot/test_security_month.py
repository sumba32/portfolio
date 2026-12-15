"""The monthly security check: runs once a month, after 9 AM, and tells the owners what it found."""
from datetime import datetime

from portfolio_bot import cloud_run as CR


class FakeCloud:
    def __init__(self, rows):
        self.rows, self.alerts, self.calls = rows, [], 0

    def security_check(self):
        self.calls += 1
        return self.rows

    def add_alert(self, pid, level, title, body="", client=None):
        self.alerts.append((pid, level, title, body))


def run(rows, now, meta=None):
    sent, cloud, meta = [], FakeCloud(rows), meta if meta is not None else {}
    out = CR.monthly_security(cloud, meta, now, ping=lambda t, b: sent.append((t, b)))
    return out, sent, cloud, meta


def test_all_clear_lists_staff_and_runs_once_a_month():
    rows = [{"problem": "STAFF ACCOUNT (check you expect it)", "item": "sam@x.com = owner", "fix": ""}]
    out, sent, cloud, meta = run(rows, datetime(2027, 1, 4, 9, 30))
    assert out == "Monthly security check: all clear" and "sam@x.com = owner" in sent[0][1]
    assert cloud.alerts[0][1] == "info" and meta["security_month"] == "2027-01"
    out2, sent2, cloud2, _ = run(rows, datetime(2027, 1, 20, 10), meta)
    assert out2 is None and not sent2 and cloud2.calls == 0          # already done this month


def test_problems_are_a_warning():
    rows = [{"problem": "DATABASE UPDATE NOT RUN YET", "item": "log_view_as()", "fix": "Paste bot/supabase_records.sql"},
            {"problem": "STAFF ACCOUNT (check you expect it)", "item": "e@x.com = admin", "fix": ""}]
    out, sent, cloud, _ = run(rows, datetime(2027, 2, 1, 11))
    assert out.startswith("Monthly security check: 1 thing") and "log_view_as" in sent[0][1] and cloud.alerts[0][1] == "warn"


def test_waits_for_morning_and_explains_missing_setup():
    out, sent, _, meta = run([], datetime(2027, 3, 1, 6))
    assert out is None and not sent and "security_month" not in meta
    out, sent, _, _ = run(None, datetime(2027, 3, 1, 9))
    assert "set-up needed" in out and "supabase_monthly_check.sql" in sent[0][1]
