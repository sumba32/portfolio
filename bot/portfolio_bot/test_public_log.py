"""The run log is public on GitHub: a client's command must not put their email, words or account in it (#512)."""
from unittest import mock

from portfolio_bot import cloud_sync as CS


def test_a_command_logs_only_its_number_and_result():
    row = {"id": 7, "portfolio_id": "client_ab12cd34", "action": "deposit", "value": "432.10", "requested_email": "someone@example.com", "requested_by": "u1"}
    lines = []
    cloud = CS.Cloud.__new__(CS.Cloud)
    with mock.patch.object(CS.Cloud, "_req", lambda self, method, path, *a, **k: (200, [row]) if method == "GET" else (204, None)), \
         mock.patch.object(CS, "apply_command", lambda *a, **k: (True, "added $432.10 for someone@example.com")), \
         mock.patch.object(CS.PD, "audit", lambda *a, **k: None):
        assert cloud.poll(lines.append, cloud_mode=True, later=[]) == 1
    text = "\n".join(lines)
    assert "app command 7: done" in text
    for private in ("someone", "@", "432", "client_ab12cd34"):
        assert private not in text, text
