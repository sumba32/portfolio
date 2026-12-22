"""The "main is red" issue opens once and closes itself (#412). A fake GitHub: nothing real runs."""
import importlib.util
import os

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("main_red", os.path.join(HERE, "..", "..", ".github", "scripts", "main_red.py"))
M = importlib.util.module_from_spec(spec)
spec.loader.exec_module(M)
RUN = "https://github.com/x/y/actions/runs/1"


class GitHub:
    def __init__(self, *issues):
        self.issues, self.sent = list(issues), []

    def __call__(self, method, path, body=None):
        if method == "GET":
            return self.issues
        self.sent.append((method, path.split("/issues", 1)[1], body))


def issue(n, body="", title="x", who=M.ROBOT, **kw):
    return dict({"number": n, "title": title, "body": body, "user": {"login": who}}, **kw)


def test_first_failure_opens_one_issue_it_can_find_again():
    g = GitHub()
    assert M.update("failure", "abcdef123456", RUN, g) == "opened"
    (method, path, body), = g.sent
    assert (method, path) == ("POST", "") and M.MARK in body["body"] and RUN in body["body"] and "abcdef1" in body["title"]
    again = GitHub(issue(5, body["body"], body["title"]))
    assert M.update("failure", "bbbbbbb", RUN, again) == "commented"
    assert [s[:2] for s in again.sent] == [("POST", "/5/comments")]


def test_green_closes_it_including_one_from_before_the_mark():
    g = GitHub(issue(5, M.MARK), issue(6, title="Tests failed on main after a merge (1234567)"))
    assert M.update("success", "abcdef1", RUN, g) == "closed"
    assert [(m, p) for m, p, _ in g.sent] == [("POST", "/5/comments"), ("PATCH", "/5"), ("POST", "/6/comments"), ("PATCH", "/6")]
    assert all(b["state"] == "closed" for m, _, b in g.sent if m == "PATCH")


def test_other_issues_are_left_alone():
    g = GitHub(issue(7, "something else"), issue(8, M.MARK, who="a-stranger"), issue(9, M.MARK, pull_request={}))
    assert M.update("success", "abcdef1", RUN, g) == "quiet" and g.sent == []
