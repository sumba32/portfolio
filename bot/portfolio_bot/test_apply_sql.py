"""apply-sql.yml runs only what an owner approved, after a merge or by hand (#411). The real step runs here with a fake
gh, psql, git and curl: no database and no network."""
import glob
import os
import re
import shutil
import subprocess
import textwrap

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
FLOW = open(os.path.join(ROOT, ".github", "workflows", "apply-sql.yml"), encoding="utf-8").read()
SCRIPT = textwrap.dedent(FLOW.split("        run: |\n", 1)[1])
FILE = "bot/supabase_rewards.sql"
bash = pytest.mark.skipif(os.name == "nt" or not shutil.which("bash"), reason="the step runs on GitHub's Linux machines")


def test_the_list_has_every_database_file():
    listed = re.findall(r"^          - (bot/\S+)$", FLOW, re.M)
    here = [os.path.relpath(p, ROOT).replace(os.sep, "/") for p in glob.glob(os.path.join(ROOT, "bot", "supabase_*.sql"))]
    assert sorted(listed) == sorted(here), "add the new SQL file to the list in .github/workflows/apply-sql.yml"


def run(tmp_path, label="owner-approved", psql_fails_on="", **env):
    fakes = {
        "gh": f'''case "$2" in
          */commits\\?path=*) echo lastsha;;
          */commits/lastsha/pulls|*/commits/mergesha/pulls) echo 223;;
          */issues/223/labels) echo "{label}";;
          *) echo "unexpected: $2" >&2; exit 9;; esac''',
        "psql": f'''echo "$*" >> "$CALLS"; case "$*" in *"select 1"*) echo 1;; esac
          [ -n "{psql_fails_on}" ] && case "$*" in *"{psql_fails_on}"*) echo "ERROR: no"; exit 3;; esac; exit 0''',
        "git": f'echo "{FILE}"', "curl": "exit 0"}
    for name, body in fakes.items():
        p = tmp_path / name
        p.write_text("#!/bin/bash\n" + body + "\n")
        p.chmod(0o755)
    calls = tmp_path / "calls"
    calls.write_text("")
    base = dict(PATH=f"{tmp_path}:{os.environ['PATH']}", CALLS=str(calls), REPO="x/y", SHA="mergesha", NTFY="", GITHUB_RUN_ID="1",
                DB_URL="postgresql://u:p@h/db", EVENT="workflow_dispatch", REF="refs/heads/main", ACTOR="sumba32", FILE=FILE,
                OWNERS="sumba32 ethangbell1")
    r = subprocess.run(["bash", "-e", "-c", SCRIPT], cwd=ROOT, env={**base, **env}, capture_output=True, text=True)
    return r.returncode, f"-f {FILE}" in calls.read_text(), r.stdout + r.stderr


@bash
def test_an_owner_can_run_an_approved_file_by_hand(tmp_path):
    code, ran, out = run(tmp_path)
    assert (code, ran) == (0, True), out


@bash
@pytest.mark.parametrize("why, env", [
    ("not an owner", {"ACTOR": "someone-else"}), ("part of an owner's name", {"ACTOR": "sumba"}), ("nobody", {"ACTOR": ""}),
    ("another branch", {"REF": "refs/heads/claude-sam/x"}), ("not a database file", {"FILE": "bot/security_check.sql"}),
    ("a file that isn't there", {"FILE": "bot/supabase_nope.sql"}), ("a sneaky name", {"FILE": FILE + "; echo hi"}),
    ("never approved", {"label": "claude-sam"})])
def test_everything_else_is_refused_by_hand(tmp_path, why, env):
    code, ran, out = run(tmp_path, **env)
    assert code == 1 and not ran, (why, out)


@bash
def test_after_a_merge_it_works_as_before(tmp_path):
    code, ran, out = run(tmp_path, EVENT="push", FILE="", ACTOR="anyone")
    assert (code, ran) == (0, True), out
    code, ran, out = run(tmp_path, label="codex", EVENT="push", FILE="", ACTOR="anyone")
    assert (code, ran) == (0, False) and "no owner-approved label" in out, out


@bash
def test_a_file_that_stops_makes_the_run_red(tmp_path):
    code, _, out = run(tmp_path, psql_fails_on=FILE)
    assert code == 1 and "ERROR: no" in out, out
