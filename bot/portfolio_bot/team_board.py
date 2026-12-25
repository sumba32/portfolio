"""Team board (Admin -> Team): a snapshot of the GitHub work board, published with the site as team.json.
Run by bots.yml right before the site is uploaded, with GitHub's own read-only token. The repo is public, so this holds
nothing secret: titles, labels, who's on what, and links. Never fails the deploy: on any error it writes what it has."""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = os.environ.get("GITHUB_REPOSITORY", "sumba32/portfolio")
WHO = {"claude-sam": "Sam's Claude", "claude-partner": "Ethan's Claude", "codex": "Codex", "claude": "@claude"}
APP = Path(__file__).resolve().parents[2] / "index.html"       # main's copy: where each change in a pull request sits
QUIET_DAYS = 2                                                  # a claimed job with nothing new for this long stands out
NOT_CLASHES = {"sw.js"}                                         # every app change bumps its version line: routine, not a clash
NEEDS_OK = re.compile(r"needs owner-approved:\s*yes", re.I)          # the line AGENTS.md asks for when a change will be held
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@ ?(.*)$")
DECL = re.compile(r"^(?:async\s+)?function\s+([\w$]+)\s*\(|^(?:const|let|var)\s+([\w$]+)\s*=")


def gh(path, token):
    req = urllib.request.Request("https://api.github.com" + (path if path.startswith("/") else f"/repos/{REPO}/{path}"),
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


DONE_DRAFT = "Done: needs an owner's OK, then Ready for review"


def pr_status(p, checks):
    labels = [l["name"] for l in p.get("labels", [])]
    by = {c["name"]: c.get("conclusion") or c.get("status") for c in checks}
    if p.get("draft"):
        # an AI may not mark its own risky change ready before an owner approved it, so a finished one waits as a draft
        # (and drafts get no phone ping): it says "Needs owner-approved: yes", its tests pass and only the owner check fails
        if ("owner-approved" not in labels and NEEDS_OK.search(p.get("body") or "")
                and by.get("tests") == "success" and by.get("owner-check") == "failure"):
            return DONE_DRAFT
        return "Draft (still being worked on)"
    if by.get("tests") == "failure":
        return "Tests failing: being fixed"
    if by.get("owner-check") == "failure" and "owner-approved" not in labels:
        return "Needs an owner's OK"
    if "owner-approved" in labels or by.get("owner-check") == "success":
        return "Approved: goes live when checks finish" if by.get("tests") != "success" else "Approved: merging"
    return "Checks running"


# ---- clashes (#152): two open pull requests from different workers changing the same part of one file
def sections(text):
    """For each line of index.html (list index = line number - 1), the part of the app it's in: the top-level function
    or constant in the script (like "payday()"), "styles" for the <style> block, or "page markup" before the script."""
    out, cur, style = [], "page markup", False
    for line in text.split("\n"):
        if not style and line.lstrip().startswith("<style"):
            style = True
        if style:
            out.append("styles")
            style = "</style>" not in line
            continue
        m = DECL.match(line)
        if m:
            cur = m.group(1) + "()" if m.group(1) else m.group(2)
        out.append(cur)
    return out


def hunks(patch):
    """Each changed part of a file's patch: (old first line, GitHub's heading, the old side's lines, the old-side
    positions next to a change). A '+' line sits after the old line before it, so it counts as that line."""
    out = []
    for line in (patch or "").split("\n"):
        m = HUNK.match(line)
        if m:
            out.append((int(m.group(1)), m.group(3).strip(), [], []))
        elif out and line[:1] in (" ", "-", "+"):
            old, near = out[-1][2], out[-1][3]
            if line[0] == "-":
                near.append(len(old))
            elif line[0] == "+":
                near.append(max(len(old) - 1, 0))
            if line[0] != "+":
                old.append(line[1:])
    return [h for h in out if h[3]]


def places(name, patch, app=None):
    """Where one file's changes are: [(first line, last line, labels)] in main's line numbers. For index.html (app =
    (sections, {line text: [line numbers]}) of main's copy) each change is found by its own text, so it lands right
    even when main has moved since the pull request started; labels = the functions it's in. Elsewhere: GitHub's lines,
    and the labels come from GitHub's heading when it names a Python function."""
    out = []
    for start, heading, old, near in hunks(patch):
        lo, hi, labels = start + min(near), start + max(near), set()
        if name == "index.html" and app:
            sec, where = app
            at = next((where[s][0] - k for k, s in ((k, l.strip()) for k, l in enumerate(old))
                       if len(s) >= 25 and len(where.get(s, ())) == 1), None)
            if at is None:
                continue                                  # its lines aren't in main any more: nothing to compare with
            lo, hi = at + min(near), at + max(near)
            labels = {sec[i - 1] for i in range(lo, hi + 1) if 0 < i <= len(sec)}
            if "styles" in labels:
                continue                                  # style rules meet at the end of the block all the time: easy to merge
        else:
            m = re.match(r"(?:async\s+)?def\s+(\w+)|class\s+(\w+)", heading)
            labels = {m.group(1) + "()" if m.group(1) else m.group(2)} if m else set()
        out.append((lo, hi, labels))
    return out


def clashes(prs, changed, near=3, most=10):
    """Pairs of open pull requests from different workers that change the same part of one file: the same function in
    index.html, or lines within `near` of each other. prs: {number: row}; changed: {number: {file: places}}."""
    rows, nums = [], sorted(changed)
    for i, a in enumerate(nums):
        for b in nums[i + 1:]:
            if prs[a]["who"] == prs[b]["who"]:
                continue                                  # one worker's stacked pull requests are planned that way
            for f in sorted(set(changed[a]) & set(changed[b]) - NOT_CLASHES):
                where = set()
                for lo1, hi1, l1 in changed[a][f]:
                    for lo2, hi2, l2 in changed[b][f]:
                        same = {x for x in l1 & l2 if x != "page markup"} if f == "index.html" else set()
                        if same or (lo1 <= hi2 + near and lo2 <= hi1 + near):
                            where |= same or (l1 & l2) or {f"line {max(lo1, lo2)}"}
                if where:
                    rows.append({"a": {k: prs[a][k] for k in ("n", "title", "url", "who")},
                                 "b": {k: prs[b][k] for k in ("n", "title", "url", "who")},
                                 "file": f, "where": sorted(where)[:3]})
    return rows[:most]


def app_index(path=APP):
    """(sections, {line text: [line numbers]}) for main's index.html, or None if it can't be read."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    where = {}
    for n, line in enumerate(text.split("\n"), 1):
        s = line.strip()
        if len(s) >= 25:
            where.setdefault(s, []).append(n)
    return sections(text), where


# ---- landed (#413): an open pull request whose work reached main another way (another branch included it)
SW_LINE = re.compile(r'static-pf-v\d+"')                         # the version line says nothing about whether work landed


def landed(prs, files, root=APP.parent, share=0.9, least=3):
    """Open pull requests whose added lines are nearly all in main's copy of the same files already. prs: {number: row};
    files: {number: GitHub's file list}. "left" = the files with something main doesn't have, so nobody closes one and loses
    a piece. #382 (100%) and #388 (97%) were like this on Dec 21; the ones still being worked on were at 66% or less."""
    rows = []
    for n in sorted(files):
        total = there = 0
        left = []
        for f in files[n]:
            path = root / f["filename"]
            if f.get("status") == "removed":
                total, there = total + 1, there + (not path.exists())
                if path.exists():
                    left.append(f["filename"])
                continue
            if not f.get("patch"):                        # a picture or a huge file: can't tell, so say so
                if f.get("changes") or not path.exists():
                    left.append(f["filename"])
                continue
            try:
                main = {l.strip() for l in path.read_text(encoding="utf-8").split("\n")}
            except (OSError, UnicodeDecodeError):
                main = set()
            added = [l[1:].strip() for l in f["patch"].split("\n") if l[:1] == "+"]
            added = [l for l in added if len(l) >= 12 and not SW_LINE.search(l)]      # short lines like "}" are everywhere
            same = sum(l in main for l in added)
            total, there = total + len(added), there + same
            if same < len(added):
                left.append(f["filename"])
        if total >= least and there >= share * total:
            rows.append(dict({k: prs[n][k] for k in ("n", "title", "url", "who")}, percent=100 * there // total, left=left[:4]))
    return rows


def quiet(issues, prs, now, days=QUIET_DAYS):
    """Claimed jobs that look stuck: a claim label, no open pull request mentions the issue, and nothing new for `days`."""
    said = {int(x) for p in prs for x in re.findall(r"#(\d+)", f"{p.get('title') or ''} {p.get('body') or ''}")}
    out = []
    for i in issues:
        labels = [l["name"] for l in i.get("labels", [])]
        if "pull_request" in i or "idea" in labels or "owner-action" in labels or i["number"] in said:
            continue
        if not any(k in labels for k in ("claude-sam", "claude-partner", "codex")):
            continue
        try:
            age = (now - datetime.fromisoformat(i["updated_at"].replace("Z", "+00:00"))).days
        except (KeyError, ValueError):
            continue
        if age >= days:
            out.append({"n": i["number"], "title": i["title"], "url": i["html_url"], "who": worker(labels), "days": age})
    return sorted(out, key=lambda r: -r["days"])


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
    open_prs, changed, files, app = [], {}, {}, app_index(APP)
    try:
        open_prs = gh("pulls?state=open&per_page=50", token)
        for p in open_prs:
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
            elif row["status"] == DONE_DRAFT:
                out["waiting"].insert(0, dict(row, why="Add the owner-approved label, then press Ready for review"))
            try:                                          # which parts of which files it changes, for the clash check
                got = gh(f"pulls/{p['number']}/files?per_page=100", token)
                changed[p["number"]] = {f["filename"]: places(f["filename"], f.get("patch"), app) for f in got}
                if len(got) < 100:                        # a longer list is cut off, so we couldn't say everything landed
                    files[p["number"]] = got
            except Exception as e:
                out["errors"].append(f"files of #{p['number']}: {e}")
    except Exception as e:
        out["errors"].append(f"pull requests: {e}")
    if not any(e.startswith(("issues:", "pull requests:")) for e in out["errors"]):   # only say "nothing stuck" when we looked
        try:
            out["clashes"] = clashes({r["n"]: r for r in out["prs"]}, changed)
        except Exception as e:
            out["errors"].append(f"clashes: {e}")
        try:
            out["landed"] = landed({r["n"]: r for r in out["prs"]}, files, APP.parent)
        except Exception as e:
            out["errors"].append(f"landed: {e}")
        try:
            out["quiet"] = quiet(issues, open_prs, now)
        except Exception as e:
            out["errors"].append(f"quiet: {e}")
    try:
        done = [p for p in gh("pulls?state=closed&sort=updated&direction=desc&per_page=40", token) if p.get("merged_at")]
        out["shipped"] = [{"n": p["number"], "title": p["title"], "url": p["html_url"], "when": p["merged_at"][:10],
                           "who": worker([l["name"] for l in p.get("labels", [])], p["head"]["ref"])}
                          for p in sorted(done, key=lambda p: p["merged_at"], reverse=True)[:12]]
    except Exception as e:
        out["errors"].append(f"shipped: {e}")
    try:                                             # how many changes ever went live, for the founder's card (#492)
        out["shipped_total"] = int(gh(f"/search/issues?q=repo:{REPO}+is:pr+is:merged&per_page=1", token)["total_count"])
    except Exception as e:
        out["errors"].append(f"shipped_total: {e}")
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
