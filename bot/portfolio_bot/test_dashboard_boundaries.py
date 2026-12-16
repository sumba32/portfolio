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


def test_public_copy_has_no_returns():
    """The public page never carries returns, gains, market comparisons or backtested averages."""
    d = {"growth": [{"date": "2026-12-01", "bot": 1.05, "spy": 1.02}], "twin": [{"bot": 1, "twin": 1}],
         "bench": {"label": "Target-date fund", "value": 99000}, "last": {"deposits": 100000, "date": "x"},
         "insights": {"record": {"cagr": 0.07}, "stress": [{"name": "2008", "change": -0.4}]},
         "pilots": [{"name": "Standard", "cagr": 0.06, "up10": 0.9, "worst_crash": -0.45, "targets": {"Bonds": 40}}]}
    out = build_site.public_copy(d)
    assert out["public"] is True and out["growth"] == [] and out["twin"] == []
    assert "value" not in out["bench"] and "deposits" not in out["last"]
    assert "record" not in out["insights"] and out["insights"]["stress"], "risk facts (crash replays) stay"
    assert out["pilots"][0]["cagr"] is None and out["pilots"][0]["up10"] is None
    assert out["pilots"][0]["worst_crash"] == -0.45, "worst drops stay: they're risk facts"
