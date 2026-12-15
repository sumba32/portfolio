"""Regression tests for public rendering and local profile selection."""
import base64
import hashlib

from portfolio_bot import build_site, portfolio_dashboard


def test_profile_selection(monkeypatch):
    monkeypatch.setattr(portfolio_dashboard, "profiles", lambda: ["demo_1", "other-2"])
    assert portfolio_dashboard.requested_profile({"profile": ["demo_1"]}) == "demo_1"
    assert portfolio_dashboard.requested_profile({"profile": ["unknown"]}) is None
    assert portfolio_dashboard.requested_profile({}) is None
    assert portfolio_dashboard.requested_profile({"profile": ["demo_1/sub"]}) is None


def test_script_fingerprints_include_exact_text():
    body = "const label = 'A & B';\n"
    digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
    page = ('<!-- <script>ignore</script> --><script src="app.js"></script>'
            '<script type="module">' + body + '</script>')
    assert build_site._script_hashes(page) == ["'sha256-" + digest + "'"]
