"""The client's record (client_data) is written whole, so every writer checks it's still the copy it read (#268).
Here: the bot dropping a phone that unsubscribed. The app's side is in bot/tests_app/app_test.py."""
import json
from urllib.parse import unquote

from portfolio_bot import cloud_sync as CS

PHONE, LAPTOP = {"endpoint": "https://push.example/phone"}, {"endpoint": "https://push.example/laptop"}
STAMP = "2026-12-17T07:40:01.123+00:00"


class R:
    def __init__(self, status, body): self.status, self.body = status, body
    def read(self): return self.body
    def __enter__(self): return self
    def __exit__(self, *a): return False


def cloud(record, written):
    """A fake database holding one client's record. `written` is what the PATCH answers: the rows it changed."""
    sent = []

    def opener(req, timeout=30):
        sent.append((req.get_method(), unquote(req.full_url), json.loads(req.data) if req.data else None))
        if req.get_method() == "GET":
            return R(200, json.dumps([record]).encode())
        return R(200, json.dumps(written).encode())
    return CS.Cloud(url="https://x.supabase.co", key="sb_secret_test", opener=opener), sent


def test_the_phone_is_dropped_only_from_the_copy_it_read():
    record = {"data": {"settings": {"pushDevices": [PHONE, LAPTOP]}, "quiz": {"born": 1990}}, "updated_at": STAMP}
    c, sent = cloud(record, [{"user_id": "u1"}])
    assert c.drop_push_devices("u1", ["https://push.example/phone"])
    method, url, body = sent[-1]
    assert method == "PATCH" and "user_id=eq.u1" in url and f"updated_at=eq.{STAMP}" in url, url
    assert body["data"]["settings"]["pushDevices"] == [LAPTOP] and body["data"]["quiz"] == {"born": 1990}
    assert body["updated_at"] != STAMP, "the write gets a new time, so the app sees that something changed"


def test_a_save_in_between_is_not_written_over():
    """The client saved a payment after the bot read the record: the PATCH matches no row, and nothing is lost."""
    record = {"data": {"settings": {"pushDevices": [PHONE]}}, "updated_at": STAMP}
    c, sent = cloud(record, [])
    assert not c.drop_push_devices("u1", ["https://push.example/phone"])
    assert [s[0] for s in sent] == ["GET", "PATCH"]


def test_nothing_to_drop_writes_nothing():
    record = {"data": {"settings": {"pushDevices": [LAPTOP]}}, "updated_at": STAMP}
    c, sent = cloud(record, [{"user_id": "u1"}])
    assert not c.drop_push_devices("u1", ["https://push.example/phone"])
    assert [s[0] for s in sent] == ["GET"]


def test_a_record_with_no_time_yet():
    record = {"data": {"settings": {"pushDevices": [PHONE]}}, "updated_at": None}
    c, sent = cloud(record, [{"user_id": "u1"}])
    assert c.drop_push_devices("u1", ["https://push.example/phone"])
    assert "updated_at=is.null" in sent[-1][1]
