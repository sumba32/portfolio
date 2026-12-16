"""sw.js stays well-formed (#185). On Dec 15 a version bump glued numbers together (pf-v6466646664666467), which also
broke the old-cache cleanup pattern, and nothing caught it. These checks fail unless line 2 is one plain
`static-pf-v<number>` and the cleanup line still matches the old caches. Bump safely with: python bot/bump_sw.py"""
import os
import re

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
