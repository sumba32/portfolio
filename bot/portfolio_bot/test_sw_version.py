"""sw.js stays well-formed (#185). On Dec 15 a version bump glued numbers together (pf-v6466646664666467), which also
broke the old-cache cleanup pattern, and nothing caught it. These checks fail unless line 2 is one plain
`static-pf-v<number>` and the cleanup line still matches the old caches. The number in the repo no longer matters: the
site build sets the real one from the app's files (#414), so nobody edits that line."""
import os
import re

import pytest

from portfolio_bot import build_site as BS

SW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "sw.js")


def _lines():
    with open(SW, encoding="utf-8") as f:
        return f.read().splitlines()


def test_version_line_is_one_sane_number():
    lines = _lines()
    m = re.fullmatch(r'const C = self\.registration\.scope \+ "static-pf-v(\d+)";', lines[1])
    assert m, f"line 2 of sw.js should be the cache version line, got: {lines[1]!r}"
    assert 0 < int(m.group(1)) < 100000, f"the version number looks garbled: {m.group(1)}"
    assert sum("static-pf-v" in line for line in lines) == 1, "there should be exactly one version line"


def test_cleanup_line_still_matches_old_caches():
    src = "\n".join(_lines())
    assert r"/^pf-v\d+$/.test(k)" in src, "the old-cache cleanup must still match the old pf-vN cache names"
    assert 'k.startsWith(scope + "static-")' in src, "the old-cache cleanup must still match static-pf-vN caches"


def test_a_glued_version_would_fail():
    bad = 'const C = self.registration.scope + "static-pf-v6466646664666467";'
    m = re.fullmatch(r'const C = self\.registration\.scope \+ "static-pf-v(\d+)";', bad)
    assert m and not (0 < int(m.group(1)) < 100000)


def _site(tmp_path, name="site", **files):
    d = tmp_path / name
    for rel, text in {"index.html": "<h1>app</h1>", "ks-assets/x.css": "a{}", "view/index.html": "one", "team.json": "{}", **files}.items():
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(text, encoding="utf-8")
    with open(SW, encoding="utf-8") as f:
        (d / "sw.js").write_text(f.read(), encoding="utf-8")
    return d


def test_the_build_sets_the_version_from_the_apps_files(tmp_path):
    first = BS.stamp_version(str(_site(tmp_path, "a")))
    built = (tmp_path / "a" / "sw.js").read_text(encoding="utf-8")
    assert built.splitlines()[1] == f'const C = self.registration.scope + "static-pf-v{first}";'
    assert built.splitlines()[2:] == _lines()[2:], "only the version line may change"
    assert BS.stamp_version(str(tmp_path / "a")) == first, "building the same app again keeps its number"
    # fresh bot numbers or a new team board aren't an app update; a changed, new or renamed app file is
    same = _site(tmp_path, "b", **{"view/index.html": "two", "team.json": "[]"})
    assert BS.stamp_version(str(same)) == first
    others = [BS.stamp_version(str(_site(tmp_path, n, **f))) for n, f in (
        ("c", {"index.html": "<h1>App</h1>"}), ("d", {"ks-assets/x.css": "b{}"}), ("e", {"new.svg": ""}))]
    assert len({first, *others}) == 4


def test_the_number_in_the_repo_doesnt_matter_but_the_line_must_be_there(tmp_path):
    a, b = _site(tmp_path, "a"), _site(tmp_path, "b")
    (b / "sw.js").write_text(re.sub(r"static-pf-v\d+\"", 'static-pf-v7"', (b / "sw.js").read_text(encoding="utf-8")), encoding="utf-8")
    assert BS.stamp_version(str(a)) == BS.stamp_version(str(b))
    (b / "sw.js").write_text("nothing here", encoding="utf-8")
    with pytest.raises(SystemExit):
        BS.stamp_version(str(b))


def test_owner_check_still_holds_app_changes():
    """Every app change used to edit sw.js, and that's what made the owner check hold it. The app's files are on its list now."""
    with open(os.path.join(os.path.dirname(SW), ".github", "workflows", "owner-check.yml"), encoding="utf-8") as f:
        rule = re.search(r"SENSITIVE='(.+)'", f.read()).group(1)
    for path in ("index.html", "learn.json", "beta.json", "sw.js", "legal/privacy.html"):
        assert re.search(rule, path), path
    for path in ("docs/BRAND.md", "bot/tests_app/app_test.py", "view/index.html"):
        assert not re.search(rule, path), path


def test_files_saved_for_offline_exist():
    """The first visit saves what the app needs to open without internet (#500). A renamed file would quietly drop out of it."""
    src = "\n".join(_lines())
    core = re.findall(r'"([^"]+)"', re.search(r"const CORE = \[(.*?)\];", src).group(1))
    root = os.path.dirname(SW)
    html = open(os.path.join(root, "index.html"), encoding="utf-8").read()
    assert core[0] == "./" and len(core) >= 4
    for f in core[1:]:
        assert os.path.isfile(os.path.join(root, f)), f"{f} is saved for offline but isn't there"
        assert f in html, f"{f} is saved for offline but the app doesn't use it"
