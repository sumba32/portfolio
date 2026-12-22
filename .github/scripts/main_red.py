"""One issue for "main is red", opened when the tests fail on main and closed by itself once they pass again (#412).

Run by checks.yml after the tests on main: python3 .github/scripts/main_red.py failure|success
A second failure adds a comment to the open issue instead of opening another. Only issues opened by GitHub's own robot
count, so nobody can get their own issue closed (or used) by copying the hidden mark: this repo is public.
"""
import json
import os
import sys
import urllib.request

REPO = os.environ.get("GITHUB_REPOSITORY", "sumba32/portfolio")
MARK = "<!-- main-is-red -->"
OLD_TITLE = "Tests failed on main after a merge"          # issues opened before the mark existed
ROBOT = "github-actions[bot]"


def api(method, path, body=None):
    req = urllib.request.Request("https://api.github.com/" + path, method=method, data=json.dumps(body).encode() if body else None,
                                 headers={"Authorization": "Bearer " + os.environ.get("GITHUB_TOKEN", ""),
                                          "Accept": "application/vnd.github+json", "User-Agent": "keelstrand-checks"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read() or "null")


def open_ones(api):
    found = api("GET", f"repos/{REPO}/issues?state=open&creator={ROBOT.replace('[', '%5B').replace(']', '%5D')}&per_page=100") or []
    return [i for i in found if "pull_request" not in i and (i.get("user") or {}).get("login") == ROBOT
            and (MARK in (i.get("body") or "") or (i.get("title") or "").startswith(OLD_TITLE))]


def update(result, sha, run_url, api=api):
    """Returns what it did: 'opened', 'commented', 'closed' or 'quiet'."""
    mine = open_ones(api)
    if result == "success":
        for i in mine:
            api("POST", f"repos/{REPO}/issues/{i['number']}/comments",
                {"body": f"The tests pass on main again ({sha[:7]}): {run_url}. Closing."})
            api("PATCH", f"repos/{REPO}/issues/{i['number']}", {"state": "closed", "state_reason": "completed"})
        return "closed" if mine else "quiet"
    if mine:
        api("POST", f"repos/{REPO}/issues/{mine[0]['number']}/comments", {"body": f"Still failing on main ({sha[:7]}): {run_url}"})
        return "commented"
    api("POST", f"repos/{REPO}/issues", {
        "title": f"{OLD_TITLE} ({sha[:7]})",
        "body": f"{MARK}\nTwo changes probably broke each other. See {run_url}. Fix this before anything else: revert the last "
                "merge or fix forward. This issue closes itself once the tests pass on main."})
    return "opened"


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("failure", "success"):
        sys.exit("say how the tests went: failure or success")
    print("main is red issue:", update(sys.argv[1], os.environ["GITHUB_SHA"], os.environ["RUN_URL"]))
