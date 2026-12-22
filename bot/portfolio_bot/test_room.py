"""The bot never skips a new tester silently (#434)."""
from datetime import datetime

from portfolio_bot import cloud_run as CR
from portfolio_bot import cloud_sync as CS


class FakeCloud:
    def __init__(self, rows):
        self.rows = rows

    def _req(self, *a, **k):
        return 200, self.rows


def test_someone_left_out_is_remembered(monkeypatch):
    monkeypatch.setattr(CS, "MAX_CLIENTS", 1)
    monkeypatch.setattr(CS, "client_profiles", lambda: ["client_already"])
    monkeypatch.setattr(CS, "client_profile_from", lambda uid, d, e: {"x": 1} if d else None)
    rows = [{"user_id": "aaaaaaaa-1111-2222", "data": {"funded": 1}}, {"user_id": "bbbbbbbb-1111-2222", "data": None}]
    assert CS.sync_clients(FakeCloud(rows)) == 0
    assert len(CS.LEFT_OUT) == 1          # only the one who added money is waiting
    monkeypatch.setattr(CS, "LEFT_OUT", [])


def test_owners_hear_once_a_day(monkeypatch):
    said, meta = [], {}
    monkeypatch.setattr(CS, "MAX_CLIENTS", 10)
    monkeypatch.setattr(CS, "LEFT_OUT", [])
    monkeypatch.setattr(CS, "client_profiles", lambda: ["c"] * 7)
    ping = lambda t, b: said.append(t)
    mon, tue = datetime(2027, 1, 4, 9), datetime(2027, 1, 5, 9)
    CR.room_left(meta, mon, ping); assert said == []
    monkeypatch.setattr(CS, "client_profiles", lambda: ["c"] * 8)
    CR.room_left(meta, mon, ping); CR.room_left(meta, tue, ping); assert len(said) == 1 and "Nearly full" in said[0]
    monkeypatch.setattr(CS, "LEFT_OUT", ["client_x"])
    CR.room_left(meta, mon, ping); CR.room_left(meta, mon, ping); CR.room_left(meta, tue, ping)
    assert len(said) == 3 and "waiting" in said[-1]


def test_app_and_bot_agree_on_the_limit():
    import os, re
    html = open(os.path.join(os.path.dirname(CS.__file__), "..", "..", "index.html"), encoding="utf-8").read()
    assert int(re.search(r"const BOT_ROOM = (\d+)", html).group(1)) == CS.MAX_CLIENTS
