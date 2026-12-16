"""Team board (Admin -> Team): a snapshot of the GitHub work board, published with the site as team.json.
Run by bots.yml right before the site is uploaded, with GitHub's own read-only token. The repo is public, so this holds
nothing secret: titles, labels, who's on what, and links. Never fails the deploy: on any error it writes what it has."""
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone

REPO = os.environ.get("GITHUB_REPOSITORY", "sumba32/portfolio")
WHO = {"claude-sam": "Sam's Claude", "claude-partner": "Ethan's Claude", "codex": "Codex", "claude": "@claude"}


def gh(path, token):
    req = urllib.request.Request(f"https://api.github.com/repos/{REPO}/{path}",
                                 headers={"Accept": "application/vnd.github+json", "User-Agent": "ballastline-team-board",
                                          **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def worker(labels=(), branch=""):
    for k, v in WHO.items():
        if k in labels or branch.startswith(k + "/"):
            return v
    if branch.startswith("dependabot/"):
        return "Dependabot"
    return "Unassigned"


def pr_status(p, checks):
    labels = [l["name"] for l in p.get("labels", [])]
    if p.get("draft"):
        return "Draft (still being worked on)"
    by = {c["name"]: c.get("conclusion") or c.get("status") for c in checks}
    if by.get("tests") == "failure":
        return "Tests failing: being fixed"
    if by.get("owner-check") == "failure" and "owner-approved" not in labels:
        return "Needs an owner's OK"
    if "owner-approved" in labels or by.get("owner-check") == "success":
        return "Approved: goes live when checks finish" if by.get("tests") != "success" else "Approved: merging"
    return "Checks running"


def build(token=None):
    now = datetime.now(timezone.utc)
    out = {"made": now.isoformat(timespec="minutes"), "repo": REPO, "prs": [], "this_week": [], "waiting": [], "queue": {},
           "ideas": [], "ideas_count": 0, "milestones": [], "shipped": [], "releases": [], "errors": []}
    try:
        issues = gh("issues?state=open&per_page=100", token)
    except Exception as e:
        out["errors"].append(f"issues: {e}")
        issues = []
    for i in issues:
        labels = [l["name"] for l in i.get("labels", [])]
        row = {"n": i["number"], "title": i["title"], "url": i["html_url"], "labels": labels, "who": worker(labels),
               "updated": i.get("updated_at", "")[:10]}
        if i.get("pull_request"):
            continue
        if "this-week" in labels:
            out["this_week"].append(row)
        if "owner-action" in labels:
            out["waiting"].append(dict(row, why="Decision or setup step"))
        if "idea" in labels:
            out["ideas"].append(row)
        else:
            out["queue"].setdefault(row["who"], []).append(row)
    out["ideas_count"] = len(out["ideas"])
    out["ideas"] = sorted(out["ideas"], key=lambda r: -r["n"])[:6]
    try:
        for p in gh("pulls?state=open&per_page=50", token):
            try:
                checks = gh(f"commits/{p['head']['sha']}/check-runs?per_page=50", token).get("check_runs", [])
            except Exception:
                checks = []
            labels = [l["name"] for l in p.get("labels", [])]
            row = {"n": p["number"], "title": p["title"], "url": p["html_url"], "who": worker(labels, p["head"]["ref"]),
                   "status": pr_status(p, checks), "opened": p.get("created_at", "")[:10]}
            out["prs"].append(row)
            if row["status"] == "Needs an owner's OK":
                out["waiting"].insert(0, dict(row, why="Add the owner-approved label"))
    except Exception as e:
        out["errors"].append(f"pull requests: {e}")
    try:
        done = [p for p in gh("pulls?state=closed&sort=updated&direction=desc&per_page=40", token) if p.get("merged_at")]
        out["shipped"] = [{"n": p["number"], "title": p["title"], "url": p["html_url"], "when": p["merged_at"][:10],
                           "who": worker([l["name"] for l in p.get("labels", [])], p["head"]["ref"])}
                          for p in sorted(done, key=lambda p: p["merged_at"], reverse=True)[:12]]
    except Exception as e:
        out["errors"].append(f"shipped: {e}")
    try:
        out["milestones"] = [{"title": m["title"], "url": m["html_url"], "open": m["open_issues"], "closed": m["closed_issues"],
                              "due": (m.get("due_on") or "")[:10], "about": (m.get("description") or "")[:200]}
                             for m in gh("milestones?state=open&sort=due_on&per_page=20", token)]
    except Exception as e:
        out["errors"].append(f"milestones: {e}")
    try:
        out["releases"] = [{"name": r.get("name") or r["tag_name"], "url": r["html_url"], "when": (r.get("published_at") or "")[:10]}
                           for r in gh("releases?per_page=5", token)]
    except Exception as e:
        out["errors"].append(f"releases: {e}")
    return out


if __name__ == "__main__":
    dest = sys.argv[1] if len(sys.argv) > 1 else "team.json"
    data = build(os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN"))
    with open(dest, "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
    print(f"team board: {len(data['prs'])} pull request(s), {len(data['waiting'])} waiting on owners, errors: {data['errors']}")
