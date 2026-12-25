"""Team board (#152): where each pull request's changes sit, clashes between workers, and claimed jobs that went quiet.
No network: GitHub's answers are made up here."""
from datetime import datetime, timezone

from portfolio_bot import team_board as T

APP = """<!doctype html>
<style>
.card{padding:16px 18px 18px 18px;border-radius:14px}
.safe{margin:14px 0 6px;padding:14px 16px;border-radius:14px}
</style>
<main id="app" class="app-shell-with-a-long-name"></main>
<script>{
const PAY_SOURCES = [["job", "A job (pay stub)"], ["tips", "Tips"]];
function payday() {
  const pd = ME.settings.payday || {log: []};
  if (!(r.amt >= 1)) { toast("Enter how much you got paid."); return; }
  pd.log.unshift(entry); pd.log = pd.log.slice(0, 120);
  toast("Saved. It goes into your practice account at the next check.");
}
async function admin(tab) {
  const box = document.querySelector("#adminBox");
  box.innerHTML = `<p class="dim">Loading the admin screens…</p>`;
}
}</script>"""
APP_LINES = APP.split("\n")


def line_of(text):
    return APP_LINES.index(text) + 1


def patch(start, old, new):
    """A one-hunk patch that turns `old` (lines starting at `start` in the pull request's copy) into `new`."""
    body = [" " + l for l in old[:1]] + ["-" + l for l in old[1:2]] + ["+" + l for l in new] + [" " + l for l in old[2:]]
    return f"@@ -{start},{len(old)} +{start},{len(old) - 1 + len(new)} @@\n" + "\n".join(body)


def write_app(tmp_path):
    p = tmp_path / "index.html"
    p.write_text(APP, encoding="utf-8")
    return T.app_index(p)


def test_sections_name_the_function_each_line_is_in():
    sec = T.sections(APP)
    assert sec[line_of(".card{padding:16px 18px 18px 18px;border-radius:14px}") - 1] == "styles"
    assert sec[line_of('<main id="app" class="app-shell-with-a-long-name"></main>') - 1] == "page markup"
    assert sec[line_of("  pd.log.unshift(entry); pd.log = pd.log.slice(0, 120);") - 1] == "payday()"
    assert sec[line_of('  const box = document.querySelector("#adminBox");') - 1] == "admin()"
    assert sec[line_of('const PAY_SOURCES = [["job", "A job (pay stub)"], ["tips", "Tips"]];') - 1] == "PAY_SOURCES"


def test_a_change_is_found_by_its_text_even_when_main_has_moved(tmp_path):
    app = write_app(tmp_path)
    old = ['  if (!(r.amt >= 1)) { toast("Enter how much you got paid."); return; }',
           "  pd.log.unshift(entry); pd.log = pd.log.slice(0, 120);",
           '  toast("Saved. It goes into your practice account at the next check.");']
    for start in (2, line_of(old[0]), 400):             # the pull request started from an older or newer main: same answer
        (lo, hi, labels), = T.places("index.html", patch(start, old, ["  pd.log.unshift(entry); pd.log = pd.log.slice(0, 400);"]), app)
        assert labels == {"payday()"} and lo == hi == line_of(old[1])


def test_style_changes_and_lost_lines_are_left_out(tmp_path):
    app = write_app(tmp_path)
    css = [".card{padding:16px 18px 18px 18px;border-radius:14px}", ".safe{margin:14px 0 6px;padding:14px 16px;border-radius:14px}", "</style>"]
    assert T.places("index.html", patch(3, css, [".x{margin:0}"]), app) == []
    gone = ["  this line was in the pull request's copy of main, but main has changed it since then",
            "  and this one too, so there is nothing left to compare it with", "  …"]
    assert T.places("index.html", patch(10, gone, ["  new"]), app) == []


def test_python_files_use_github_line_numbers_and_function_names():
    p = "@@ -40,3 +40,4 @@ def apply_command(name, action, value=None):\n     a = 1\n-    b = 2\n+    b = 3\n+    c = 4\n     d = 5"
    assert T.places("bot/portfolio_bot/cloud_sync.py", p, None) == [(41, 41, {"apply_command()"})]
    assert T.places("bot/x.py", "@@ -1,0 +1,2 @@\n+new\n+file", None) == [(1, 1, set())]


def prs():
    row = lambda n, who: {"n": n, "title": f"PR {n} <i>", "url": f"https://github.com/x/pull/{n}", "who": who, "status": "Draft"}   # noqa: E731
    return {237: row(237, "Codex"), 241: row(241, "Ethan's Claude"), 242: row(242, "Ethan's Claude"), 250: row(250, "Sam's Claude")}


def test_clashes_are_between_different_workers_in_the_same_part_of_a_file():
    changed = {
        237: {"index.html": [(100, 104, {"payday()"})], "sw.js": [(2, 2, set())], "bot/tests_app/app_test.py": [(90, 90, set())]},
        241: {"index.html": [(130, 131, {"payday()"}), (300, 300, {"admin()"})], "sw.js": [(2, 2, set())]},
        242: {"index.html": [(130, 131, {"payday()"})], "sw.js": [(2, 2, set())]},          # stacked on 241: same worker
        250: {"index.html": [(500, 500, {"siteFooter()"})], "bot/tests_app/app_test.py": [(92, 93, {"swipe_tab()"})]},
    }
    rows = T.clashes(prs(), changed)
    got = {(r["a"]["n"], r["b"]["n"], r["file"], tuple(r["where"])) for r in rows}
    assert got == {(237, 241, "index.html", ("payday()",)), (237, 242, "index.html", ("payday()",)),
                   (237, 250, "bot/tests_app/app_test.py", ("line 92",))}, got
    assert rows[0]["a"] == {"n": 237, "title": "PR 237 <i>", "url": "https://github.com/x/pull/237", "who": "Codex"}


def test_the_markup_only_clashes_on_nearby_lines():
    changed = {237: {"index.html": [(10, 10, {"page markup"})]}, 250: {"index.html": [(40, 40, {"page markup"})]}}
    assert T.clashes(prs(), changed) == []
    changed[250]["index.html"] = [(12, 12, {"page markup"})]
    assert [r["where"] for r in T.clashes(prs(), changed)] == [["page markup"]]


def test_a_finished_draft_that_only_waits_for_an_owner_says_so():
    held = [{"name": "tests", "conclusion": "success"}, {"name": "owner-check", "conclusion": "failure"}]
    pr = lambda **kw: dict({"draft": True, "labels": [], "body": "Closes #230.\n\nNeeds owner-approved: yes (sw.js bump)."}, **kw)   # noqa: E731
    assert T.pr_status(pr(), held) == T.DONE_DRAFT
    assert T.pr_status(pr(body="Still working on it"), held) == "Draft (still being worked on)"
    assert T.pr_status(pr(), [{"name": "tests", "conclusion": "failure"}, held[1]]) == "Draft (still being worked on)"
    assert T.pr_status(pr(labels=[{"name": "owner-approved"}]), held) == "Draft (still being worked on)"
    assert T.pr_status(pr(draft=False), held) == "Needs an owner's OK"


NOW = datetime(2026, 12, 18, 12, tzinfo=timezone.utc)


def test_landed_finds_work_that_reached_main_another_way(tmp_path):
    (tmp_path / "a.py").write_text("\n".join(f"the_line_number_{i} = {i}" for i in range(20)), encoding="utf-8")
    (tmp_path / "kept.py").write_text("x", encoding="utf-8")

    def f(name, lines, **kw):
        return dict({"filename": name, "status": "modified", "changes": len(lines), "patch": "@@ -1 +1 @@\n" + "\n".join("+" + l for l in lines)}, **kw)
    here = [f"    the_line_number_{i} = {i}" for i in range(19)]             # indented differently: still the same line
    files = {
        1: [f("a.py", here), f("sw.js", ['const C = self.registration.scope + "static-pf-v9999";'])],   # all of it, bar the version
        2: [f("a.py", here), f("test_a.py", ["assert something_new()"])],     # 95%: flagged, and says what's missing
        3: [f("a.py", here[:5] + ["brand_new_line_1", "brand_new_line_2"])],  # still being worked on
        4: [f("a.py", here[:2] + ["}"])],                                     # too little to say
        5: [f("a.py", here), {"filename": "pic.png", "status": "added", "changes": 0}],                 # a picture main doesn't have
        6: [f("a.py", here[:3]), {"filename": "kept.py", "status": "removed", "changes": 1}],           # a removal that hasn't happened
        7: [f("a.py", here[:3]), {"filename": "gone.py", "status": "removed", "changes": 1}],           # one that has
    }
    prs = {n: {"n": n, "title": f"PR {n}", "url": "u", "who": "Codex"} for n in files}
    assert [(r["n"], r["percent"], r["left"]) for r in T.landed(prs, files, tmp_path)] == [
        (1, 100, []), (2, 95, ["test_a.py"]), (5, 100, ["pic.png"]), (7, 100, [])]


def issue(n, labels, updated, **kw):
    return dict({"number": n, "title": f"Issue {n}", "html_url": f"https://github.com/x/issues/{n}",
                 "labels": [{"name": l} for l in labels], "updated_at": updated}, **kw)


def test_quiet_lists_claimed_jobs_with_no_pull_request_and_nothing_new():
    issues = [
        issue(1, ["codex"], "2026-12-15T08:00:00Z"),                       # 3 days, nothing open for it
        issue(2, ["claude-partner"], "2026-12-17T20:00:00Z"),              # yesterday
        issue(3, ["claude-sam"], "2026-12-10T08:00:00Z"),                  # a pull request says "Closes #3"
        issue(4, ["claude-partner", "idea"], "2026-12-01T08:00:00Z"),      # an idea isn't being worked on
        issue(5, ["owner-action", "claude-sam"], "2026-12-01T08:00:00Z"),  # waiting on an owner: shown elsewhere
        issue(6, ["enhancement"], "2026-12-01T08:00:00Z"),                 # nobody claimed it
        issue(7, ["codex"], "2026-12-01T08:00:00Z", pull_request={}),      # a pull request, not an issue
        issue(8, ["claude-sam"], "2026-12-08T08:00:00Z"),                  # 10 days
    ]
    out = T.quiet(issues, [{"title": "Fix the thing", "body": "Closes #3"}], NOW)
    assert [(r["n"], r["who"], r["days"]) for r in out] == [(8, "Sam's Claude", 10), (1, "Codex", 3)]


def test_build_adds_clashes_and_quiet_and_never_fails(tmp_path, monkeypatch):
    p = tmp_path / "index.html"
    p.write_text(APP, encoding="utf-8")
    monkeypatch.setattr(T, "APP", p)
    old = ['  if (!(r.amt >= 1)) { toast("Enter how much you got paid."); return; }',
           "  pd.log.unshift(entry); pd.log = pd.log.slice(0, 120);",
           '  toast("Saved. It goes into your practice account at the next check.");']
    answers = {
        "issues?state=open&per_page=100": [issue(9, ["codex"], "2026-12-01T08:00:00Z")],
        "pulls?state=open&per_page=50": [
            {"number": 237, "title": "Homepage", "body": "", "html_url": "https://github.com/x/pull/237", "draft": True,
             "labels": [], "head": {"ref": "codex/home", "sha": "a"}, "created_at": "2026-12-16T00:00:00Z"},
            {"number": 241, "title": "Steady paycheck", "body": "#230. Needs owner-approved: yes", "html_url": "https://github.com/x/pull/241", "draft": True,
             "labels": [{"name": "claude-partner"}], "head": {"ref": "claude-partner/steady", "sha": "b"}, "created_at": "2026-12-16T00:00:00Z"}],
        "pulls/237/files?per_page=100": [{"filename": "index.html", "patch": patch(5, old, ["  pd.log.unshift(entry);"])}],
        "pulls/241/files?per_page=100": [{"filename": "index.html", "patch": patch(9, old, ["  pd.log = pd.log.slice(0, 400);"])}],
    }

    def gh(path, token):
        if path.startswith("commits/b/"):                # #241: tests pass, held by the owner check
            return {"check_runs": [{"name": "tests", "conclusion": "success"}, {"name": "owner-check", "conclusion": "failure"}]}
        if path.startswith("commits/"):
            return {"check_runs": []}
        if path in answers:
            return answers[path]
        if path.startswith("/search/issues"):
            return {"total_count": 250}
        if path.startswith(("pulls?state=closed", "milestones", "releases")):
            return []
        raise RuntimeError("GitHub is down")

    monkeypatch.setattr(T, "gh", gh)
    d = T.build()
    assert d["errors"] == [], d["errors"]
    assert d["shipped_total"] == 250
    assert [(c["a"]["n"], c["b"]["n"], c["where"]) for c in d["clashes"]] == [(237, 241, ["payday()"])]
    assert [q["n"] for q in d["quiet"]] == [9]
    assert d["landed"] == []
    assert [(w["n"], w["why"]) for w in d["waiting"]] == [(241, "Add the owner-approved label, then press Ready for review")]

    monkeypatch.setattr(T, "gh", lambda path, token: (_ for _ in ()).throw(RuntimeError("GitHub is down")))
    d = T.build()                                       # nothing reachable: still a board, with the reasons written down,
    assert "clashes" not in d and "quiet" not in d and "landed" not in d and d["errors"]   # and no "nothing stuck" when we couldn't look
