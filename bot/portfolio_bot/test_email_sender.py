"""Sending from our own domain through Resend, and telling the owners when client emails fail (#295)."""
import json
from datetime import datetime

from portfolio_bot import cloud_run as CR
from portfolio_bot import mailer as M


class FakeSmtp:
    def __init__(self, error=None):
        self.error, self.out = error, []

    def send_message(self, m):
        if self.error:
            raise RuntimeError(self.error)
        self.out.append(m)

    def quit(self):
        pass


def test_the_key_decides_the_service():
    r = M.Mailer("hello@ellesmont.com", "re_abc_123")
    assert (r.host, r.login, r.user) == ("smtp.resend.com", "resend", "hello@ellesmont.com")
    g = M.Mailer("someone@gmail.com", "abcd efgh ijkl mnop")
    assert (g.host, g.login, g.password) == ("smtp.gmail.com", "someone@gmail.com", "abcdefghijklmnop")


def test_mail_comes_from_our_address():
    box = FakeSmtp()
    m = M.Mailer("hello@ellesmont.com", "re_abc", smtp=lambda: box)
    assert m.send("a@x.com", "Hi", "<p>Hi</p>", "Hi")
    got = box.out[0]
    assert got["From"] == "Ellesmont <hello@ellesmont.com>" and got["Reply-To"] == "hello@ellesmont.com"
    assert got["Message-ID"].endswith("@ellesmont.com>") and "re_abc" not in got.as_string()


def test_owners_hear_once_a_day_in_plain_words():
    said, meta = [], {}
    ping = lambda t, b: said.append(b)
    for error, words in (("(535, b'API key is invalid')", "refused the saved password or key"),
                         ("(450, b'You have reached your daily email sending quota.')", "sending limit is used up"),
                         ("(550, b'The ellesmont.com domain is not verified')", "isn't verified")):
        m = M.Mailer("hello@ellesmont.com", "re_abc", smtp=lambda: FakeSmtp(error))
        assert not m.send("a@x.com", "Hi", "Hi", "Hi")
        meta.clear(); said.clear()
        CR.email_failures(meta, datetime(2027, 1, 4, 8), m, ping); CR.email_failures(meta, datetime(2027, 1, 4, 9), m, ping)
        assert len(said) == 1 and words in said[0], said
        CR.email_failures(meta, datetime(2027, 1, 5, 8), m, ping); assert len(said) == 2
    assert CR.email_failures({}, datetime(2027, 1, 4, 8), M.Mailer("a@x.com", "p"), ping) is None


def test_waiting_for_your_ok_is_tried_again_only_while_it_waits(monkeypatch, tmp_path):
    plan = tmp_path / "plan.json"
    monkeypatch.setattr(CR.RP, "Store", lambda name: type("S", (), {"plan_path": str(plan)})())
    monkeypatch.setattr(CR, "names", lambda: [])

    class Cloud:
        def contacts(self): return {"u1": {"email": "a@x.com", "name": "Ann", "settings": {}}}
        def log_email(self, *a): pass

    class Box:
        last_error, ok, tries = "x", False, 0
        def send(self, *a, **k): self.tries += 1; return self.ok
    box, meta, now = Box(), {}, datetime(2027, 1, 4, 8)
    plan.write_text(json.dumps({"status": "pending approval"}))
    CR.send_emails(Cloud(), box, [("client_a", "info", "Plan ready", "Buy VTI", "u1"), ("client_a", "info", "Traded", "Bought", "u1")], meta, now)
    assert [a[2] for a in meta["email_again"]] == ["Plan ready"]            # the other kind isn't repeated
    meta = json.loads(json.dumps(meta)); box.ok, box.tries = True, 0       # it survives being saved between runs
    assert CR.send_emails(Cloud(), box, [], meta, now) == 1 and "email_again" not in meta
    meta["email_again"] = [["client_a", "info", "Plan ready", "Buy VTI", "u1"]]
    plan.write_text(json.dumps({"status": "approved"})); box.tries = 0
    assert CR.send_emails(Cloud(), box, [], meta, now) == 0 and box.tries == 0   # they already answered
