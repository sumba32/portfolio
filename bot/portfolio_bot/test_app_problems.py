"""New errors on people's phones ping the owners once (#435)."""
from portfolio_bot import cloud_run as CR


class Cloud:
    def __init__(self, rows, get=200, patch=204):
        self.rows, self.get, self.patch, self.calls = rows, get, patch, []

    def _req(self, method, path, body=None, prefer=None):
        self.calls.append((method, path, body))
        return (self.get, self.rows) if method == "GET" else (self.patch, None)


ROW = {"id": 7, "message": "TypeError: x is undefined", "page": "home", "device": "iPhone", "times": 3}


def test_one_ping_then_marked():
    said, c = [], Cloud([ROW, dict(ROW, id=9)])
    assert CR.app_problems(c, lambda t, b: said.append(b)) == "2 new app problem(s)"
    assert len(said) == 1 and "On home (iPhone): TypeError" in said[0] and "And 1 more" in said[0]
    assert c.calls[1] == ("PATCH", "app_errors?id=in.(7,9)", {"told": True})


def test_quiet_when_nothing_is_new_or_it_cannot_be_marked():
    said = []
    for c in (Cloud([]), Cloud(None, get=404), Cloud([ROW], patch=500)):
        assert CR.app_problems(c, lambda t, b: said.append(b)) is None
    assert said == []
