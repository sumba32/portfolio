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


def test_public_feed_only_has_the_example_accounts_own_trades(monkeypatch, tmp_path):
    """The public page once listed "new client practice account ..." lines, because the bot wrote them in the example's log (#501)."""
    d = tmp_path / "logs" / "portfolio" / "demo"
    d.mkdir(parents=True)
    mine = ["2026-12-11 07:16:34     FILLED buy 12.5984 VTI @ $347.59", "2026-12-11 07:16:34     plan: BUY  $4,379.12 VTI  -- Invest cash",
            "2026-12-12 07:16:34     dividend: BND paid $3.10 (2026-12-12) -- cash gets invested by the plan"]
    private = ["2026-12-12 19:57:19     new client practice account client_abc123def456: $10,000, 50% stocks",
               "2026-12-12 19:57:20     test_robot_01: something", "2026-12-13 09:18:22  cloud: connected. cloud: uploaded 4 portfolio(s)",
               "2026-12-25 07:22:49  [demo] value $50,369.61  cash $1,000.00", "2026-12-26 07:22:49  a new kind of line nobody has thought about"]
    (d / "bot.log").write_text("\n".join(private[:3] + mine + private[3:]), encoding="utf-8")
    monkeypatch.setattr(portfolio_dashboard, "ROOT", str(tmp_path))
    assert build_site.public_log("demo") == mine[::-1]
    inside = " ".join(build_site.PD_log_lines("demo"))                # the signed-in feed keeps its own lines, never another account's
    assert "value $50,369.61" in inside and "client_abc" not in inside and "test_robot" not in inside


def test_public_copy_drops_how_our_settings_did():
    assert "tuned" not in build_site.public_copy({"tuned": "beat every narrower band"})
    page = open(build_site.os.path.join(build_site.HERE, "dashboard.html"), encoding="utf-8").read()
    assert "about 3% a year" not in page
