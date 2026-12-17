"""AGENTS.md (read by Codex) and CLAUDE.md (read by Claude) are the same guide under two names. On Dec 15 one was
updated without the other, so Codex was missing the accessibility and escaping notes and nothing caught it."""
import os

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")


def _read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


def test_both_guides_say_the_same_thing():
    assert _read("AGENTS.md") == _read("CLAUDE.md"), (
        "AGENTS.md and CLAUDE.md must match: make the change in CLAUDE.md, then copy it over (cp CLAUDE.md AGENTS.md)")
