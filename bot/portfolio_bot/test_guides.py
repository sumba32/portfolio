"""Claude reads CLAUDE.md and Codex reads AGENTS.md. They were two copies of one guide, and on Dec 15 one was updated
without the other. Now CLAUDE.md only points to AGENTS.md, so there is one guide. It's also read in full at the start of
every session, so it stays short: background goes in docs/HOW_IT_WORKS.md."""
import os
import re

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def test_claude_reads_the_same_guide_as_codex():
    text = re.sub(r"<!--.*?-->", "", _read("CLAUDE.md"), flags=re.S).split()
    assert text == ["@AGENTS.md"], "put the change in AGENTS.md: CLAUDE.md only points to it"


def test_the_guide_stays_short_and_its_links_work():
    guide = _read("AGENTS.md")
    assert len(guide.encode("utf-8")) < 12000, "AGENTS.md is getting long: move background to docs/HOW_IT_WORKS.md"
    for path in re.findall(r"\]\((?!http)([^)#]+)", guide):
        assert os.path.exists(os.path.join(ROOT, path)), path
