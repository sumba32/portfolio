"""Phone notifications (docs/NOTIFICATIONS.md): who gets one, how often, and that a real encrypted message can be built."""
import base64
import json
import os
import unittest
from datetime import datetime
from unittest import mock

from portfolio_bot import push as P

DEV = {"endpoint": "https://push.example/abc", "p256dh": "x", "auth": "y", "device": "iPhone"}


class Cloud:
    def __init__(self, people):
        self.people, self.dropped = people, []

    def contacts(self):
        return self.people

    def drop_push_devices(self, uid, endpoints):
        self.dropped.append((uid, endpoints))


class Who(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.sender = lambda d, m: (self.sent.append((d["endpoint"], m)), "ok")[1]
        self.now = datetime(2026, 12, 15, 8, 0)

    def test_trades_waiting_goes_to_the_client_with_no_dollar_amounts(self):
        cloud = Cloud({"u1": {"settings": {"pushDevices": [DEV]}}})
        n = P.send_all(cloud, [("client_u1", "info", "Plan ready", "Buy $8,800 VTI", "u1")], {}, self.now, self.sender)
        self.assertEqual(n, 1)
        msg = self.sent[0][1]
        self.assertEqual((msg["url"], msg["tag"]), ("#approve", "approve"))
        self.assertNotIn("$", json.dumps(msg))

    def test_setting_off_means_nothing_sent(self):
        cloud = Cloud({"u1": {"settings": {"pushDevices": [DEV], "pushApprove": False}}})
        self.assertEqual(P.send_all(cloud, [("c", "info", "Plan ready", "", "u1")], {}, self.now, self.sender), 0)

    def test_no_devices_means_nothing_sent(self):
        cloud = Cloud({"u1": {"settings": {}}})
        self.assertEqual(P.send_all(cloud, [("c", "info", "Plan ready", "", "u1")], {}, self.now, self.sender), 0)

    def test_at_most_one_per_kind_per_day(self):
        cloud, meta = Cloud({"u1": {"settings": {"pushDevices": [DEV]}}}), {}
        a = [("c", "info", "Plan ready", "", "u1")]
        self.assertEqual(P.send_all(cloud, a, meta, self.now, self.sender), 1)
        self.assertEqual(P.send_all(cloud, a, meta, self.now, self.sender), 0)
        self.assertEqual(P.send_all(cloud, a, meta, datetime(2026, 12, 16, 8), self.sender), 1)

    def test_first_trades_get_the_milestone_once_then_normal_trade_notices(self):
        cloud, meta = Cloud({"u1": {"settings": {"pushDevices": [DEV]}}}), {}
        t = [("c", "info", "Traded", "", "u1")]
        P.send_all(cloud, t, meta, self.now, self.sender)
        P.send_all(cloud, t, meta, datetime(2026, 12, 16, 8), self.sender)
        self.assertEqual([m["title"] for _, m in self.sent], ["Your practice account is invested", "Your bot made trades"])

    def test_unsubscribed_phone_is_removed(self):
        cloud = Cloud({"u1": {"settings": {"pushDevices": [DEV]}}})
        P.send_all(cloud, [("c", "info", "Plan ready", "", "u1")], {}, self.now, lambda d, m: "gone")
        self.assertEqual(cloud.dropped, [("u1", [DEV["endpoint"]])])

    def test_yearly_check_in_once(self):
        cloud, meta = Cloud({"u1": {"settings": {"pushDevices": [DEV]}, "plan_made": "2025-12-01"}}), {}
        P.send_all(cloud, [], meta, self.now, self.sender)
        P.send_all(cloud, [], meta, datetime(2026, 12, 20, 8), self.sender)
        self.assertEqual([m["title"] for _, m in self.sent], ["Time for your yearly check-in"])

    def test_statement_after_it_was_emailed(self):
        cloud = Cloud({"u1": {"settings": {"pushDevices": [DEV]}}})
        meta = {"statements": {"client_u1": "2026-11"}, "statement_users": {"client_u1": "u1"}}
        P.send_all(cloud, [], meta, self.now, self.sender)
        P.send_all(cloud, [], meta, self.now, self.sender)
        self.assertEqual([m["title"] for _, m in self.sent], ["Your November statement is ready"])

    def test_test_button_explains_whats_missing(self):
        with mock.patch.dict(os.environ, {"PORTFOLIO_PUSH_PRIVATE_KEY": ""}):
            ok, msg = P.send_test(Cloud({}), "u1")
        self.assertFalse(ok)
        self.assertIn("PORTFOLIO_PUSH_PRIVATE_KEY", msg)


    def test_test_button_reports_each_device(self):
        devs = [dict(DEV, device="iPhone"), dict(DEV, endpoint="https://push.example/old", device="Windows computer"),
                dict(DEV, endpoint="https://push.example/bad", device="Android phone")]
        cloud = Cloud({"u1": {"settings": {"pushDevices": devs}}})
        answers = {DEV["endpoint"]: "ok", "https://push.example/old": "gone", "https://push.example/bad": "error: 403"}
        with mock.patch.dict(os.environ, {"PORTFOLIO_PUSH_PRIVATE_KEY": "k"}), mock.patch.object(P, "_lib", lambda: (None, Exception)):
            ok, msg = P.send_test(cloud, "u1", sender=lambda d, m: answers[d["endpoint"]])
        self.assertTrue(ok)
        self.assertEqual(msg, "iPhone: sent; Windows computer: no longer connected (removed; turn notifications on again on that device); "
                              "Android phone: failed (403)")


class RealMessage(unittest.TestCase):
    """A real VAPID-signed, encrypted message is built from a key in the same format the owners made (raw, base64url)."""
    def test_encrypts_and_signs(self):
        from cryptography.hazmat.primitives.asymmetric import ec
        from cryptography.hazmat.primitives import serialization as s
        b = lambda x: base64.urlsafe_b64encode(x).rstrip(b"=").decode()
        server = ec.generate_private_key(ec.SECP256R1())
        phone = ec.generate_private_key(ec.SECP256R1())
        dev = {"endpoint": "https://fcm.googleapis.com/fcm/send/test",
               "p256dh": b(phone.public_key().public_bytes(s.Encoding.X962, s.PublicFormat.UncompressedPoint)),
               "auth": b(os.urandom(16))}
        seen = {}

        def post(url, data=None, headers=None, timeout=None, **kw):
            seen.update(url=url, headers=headers, body=data)
            return mock.Mock(status_code=201, text="")
        with mock.patch.dict(os.environ, {"PORTFOLIO_PUSH_PRIVATE_KEY": b(server.private_numbers().private_value.to_bytes(32, "big"))}), \
                mock.patch("requests.post", post):
            self.assertEqual(P.send_one(dev, P.message(P.TEST)), "ok")
        self.assertTrue(seen["headers"]["Authorization"].startswith("vapid "))
        self.assertEqual(seen["headers"]["content-encoding"], "aes128gcm")
        self.assertNotIn(b"Ballastline test", seen["body"])          # encrypted, not plain text


if __name__ == "__main__":
    unittest.main()


class News(unittest.TestCase):
    """Admin -> Message every client."""
    def setUp(self):
        self.sent = []
        self.sender = lambda d, m: (self.sent.append(m), "ok")[1]

    def test_goes_to_clients_with_notifications_on_except_those_who_switched_news_off(self):
        cloud = Cloud({"a": {"settings": {"pushDevices": [DEV]}}, "b": {"settings": {"pushDevices": [DEV], "pushNews": False}},
                       "c": {"settings": {}}})
        with mock.patch.dict(os.environ, {"PORTFOLIO_PUSH_PRIVATE_KEY": "k"}), mock.patch.object(P, "_lib", lambda: (None, Exception)):
            ok, msg = P.send_news(cloud, "Everything's working {again}", "This morning's delay is fixed.", self.sender)
        self.assertTrue(ok, msg)
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0]["title"], "Everything's working {again}")    # owners' words sent as written
        self.assertIn("1 client", msg)

    def test_money_and_long_messages_are_refused(self):
        self.assertTrue(P.check_news("Up 5% today", "Nice"))
        self.assertTrue(P.check_news("Hi", "You made $300"))
        self.assertTrue(P.check_news("x" * 41, "ok"))
        self.assertEqual(P.check_news("Fixed", "All good again."), "")


def test_failed_sends_are_reported_once_a_day():
    from datetime import datetime
    from portfolio_bot import cloud_run as CR, push as P
    P.FAILS.clear()
    dev = {"endpoint": "https://push.example/1", "p256dh": "k", "auth": "a"}
    n = P.to_client(None, "u1", {"pushDevices": [dev]}, P.TEST, sender=lambda d, m: "error: 403")
    assert n == 0 and P.FAILS == ["error: 403"]
    pings, meta, now = [], {}, datetime(2026, 12, 15, 10)
    note = CR.push_failures(meta, now, 0, ping=lambda t, b: pings.append((t, b)))
    assert "1 phone notification(s) failed (error: 403)" == note and "sending key" in pings[0][1]
    assert CR.push_failures(meta, now, 0, ping=lambda t, b: pings.append((t, b))) and len(pings) == 1   # once a day
    P.FAILS.clear()
    assert CR.push_failures(meta, now, 3) is None


class TaxReminder(unittest.TestCase):
    """Payday Split: a week before an estimated tax date, one reminder to clients who set money aside for it."""
    def setUp(self):
        self.sent = []
        self.sender = lambda d, m: (self.sent.append(m), "ok")[1]

    def test_due_dates_follow_the_irs_periods_and_skip_weekends(self):
        from datetime import date
        self.assertEqual(P.tax_due(date(2026, 12, 15)), (date(2027, 1, 15), date(2026, 9, 1), date(2026, 12, 31)))
        self.assertEqual(P.tax_due(date(2027, 1, 16))[0], date(2027, 4, 15))
        self.assertEqual(P.tax_due(date(2027, 5, 1))[0], date(2027, 6, 15))
        self.assertEqual(P.tax_due(date(2027, 7, 1))[0], date(2027, 9, 15))
        self.assertEqual(P.tax_due(date(2028, 1, 10))[0], date(2028, 1, 18))     # Sat Jan 15, then King Day Mon 17
        # past IRS dates that holidays moved: Jan 16 2024 (King Day), Apr 18 2022 and 2023 (Emancipation Day)
        self.assertEqual(P.tax_due(date(2024, 1, 2))[0], date(2024, 1, 16))
        self.assertEqual(P.tax_due(date(2022, 4, 1))[0], date(2022, 4, 18))
        self.assertEqual(P.tax_due(date(2023, 4, 1))[0], date(2023, 4, 18))

    def test_reminds_once_without_dollar_amounts_only_if_money_was_set_aside(self):
        pay = {"log": [{"d": "2026-11-03", "amt": 1200, "tax": 360}, {"d": "2026-08-20", "amt": 500, "tax": 150}]}
        cloud = Cloud({"u1": {"settings": {"pushDevices": [DEV], "payday": pay}},
                       "u2": {"settings": {"pushDevices": [DEV], "payday": {"log": [{"d": "2026-08-20", "tax": 150}]}}},   # earlier period
                       "u3": {"settings": {"pushDevices": [DEV]}}})
        meta = {}
        self.assertEqual(P.send_all(cloud, [], meta, datetime(2027, 1, 2, 8), self.sender), 0)     # 13 days out: too early
        self.assertEqual(P.send_all(cloud, [], meta, datetime(2027, 1, 8, 8), self.sender), 1)
        self.assertEqual(P.send_all(cloud, [], meta, datetime(2027, 1, 9, 8), self.sender), 0)     # once per due date
        self.assertEqual(self.sent[0]["title"], "Estimated tax due Jan 15")
        self.assertEqual(self.sent[0]["url"], "#payday")
        self.assertNotIn("$", json.dumps(self.sent[0]))

    def test_marked_paid_or_switched_off_means_no_reminder(self):
        pay = {"log": [{"d": "2026-11-03", "tax": 360}], "paid": {"2027-01-15": "2027-01-05"}}
        off = {"pushDevices": [DEV], "pushTax": False, "payday": {"log": [{"d": "2026-11-03", "tax": 360}]}}
        cloud = Cloud({"u1": {"settings": {"pushDevices": [DEV], "payday": pay}}, "u2": {"settings": off}})
        self.assertEqual(P.send_all(cloud, [], {}, datetime(2027, 1, 10, 8), self.sender), 0)

    def test_money_set_aside_after_paying_still_gets_a_reminder(self):
        """#246: paid on Dec 20 with $360 set aside, then $300 more on Dec 28: the Jan 15 reminder is about that $300."""
        from datetime import date
        pay = {"log": [{"d": "2026-12-28", "tax": 300}, {"d": "2026-11-03", "tax": 360}],
               "paid": {"2027-01-15": "2026-12-20"}, "paidAmt": {"2027-01-15": 360}}
        self.assertEqual(P.tax_set_aside(pay, date(2027, 1, 15), date(2026, 9, 1), date(2026, 12, 31)), 300.0)
        cloud = Cloud({"u1": {"settings": {"pushDevices": [DEV], "payday": pay}}})
        self.assertEqual(P.send_all(cloud, [], {}, datetime(2027, 1, 8, 8), self.sender), 1)
        self.assertNotIn("$", json.dumps(self.sent[0]))
        done = dict(pay, paidAmt={"2027-01-15": 660})                  # "I've paid this too": nothing left for that date
        self.assertEqual(P.tax_set_aside(done, date(2027, 1, 15), date(2026, 9, 1), date(2026, 12, 31)), 0.0)
        old = {"log": pay["log"], "paid": pay["paid"]}                 # marked paid before the amount was kept: all paid
        self.assertEqual(P.tax_set_aside(old, date(2027, 1, 15), date(2026, 9, 1), date(2026, 12, 31)), 0.0)

    def test_bad_log_entries_are_skipped(self):
        from datetime import date
        pay = {"log": [{"d": "2026-11-03", "tax": "oops"}, None, {"d": "2026-10-01", "tax": 100}]}
        self.assertEqual(P.tax_set_aside(pay, date(2027, 1, 15), date(2026, 9, 1), date(2026, 12, 31)), 100.0)
