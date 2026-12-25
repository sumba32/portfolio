"""The bot's own stock limit (#367): stock_cap() must match the app's mixFor() cap on every answer that sets one, and a
saved plan above it is brought down when the bot builds the practice profile. The parity check runs the app's own
mixFor() from index.html in Node (skipped where Node isn't installed)."""
import itertools
import json
import os
import re
import shutil
import subprocess
import unittest
from datetime import date

from portfolio_bot import cloud_sync as CS

YEAR = date.today().year
OPTS = {"goal": ["retire", "preserve"], "lump": ["never", "7to15", "3to7", "lt3"], "share": ["half", "most"],
        "pension": ["most", "half", "little"], "emergency": ["yes", "no"], "income": ["very", "uneven", "unsure"],
        "drop": ["sell", "some", "hold", "buy"], "past": ["none", "sold"], "swing": ["safe", "balanced", "growth", "max"]}
TO_RETIRE = [25, 15, 14, 12, 10, 5, 0, -3]


def quizzes():
    for vals in itertools.product(*OPTS.values()):
        for to in TO_RETIRE:
            yield dict(zip(OPTS, vals), born=YEAR - (65 - to), retire=65, amount=0, monthly=0, target=0)


def app_caps(qs):
    html = open(os.path.join(os.path.dirname(__file__), "..", "..", "index.html"), encoding="utf-8").read()
    grab = lambda name: re.search(r"^function " + name + r"\(.*?^}", html, re.S | re.M).group(0)
    code = "const WORLD = 0.33;\n" + re.search(r"^const realReturn = .*$", html, re.M).group(0) + "\n" + "\n".join(
        grab(n) for n in ("mixFor", "grow", "goalCheck"))
    js = code + "\nconst qs = JSON.parse(require('fs').readFileSync(0, 'utf8'));\nprocess.stdout.write(JSON.stringify(qs.map(q => mixFor(q).cap)));"
    out = subprocess.run(["node", "-e", js], input=json.dumps(qs), capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


class SameAsTheApp(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "Node isn't installed")
    def test_every_cap_setting_answer_matches_mixFor(self):
        qs = list(quizzes())
        caps = app_caps(qs)
        bad = [(q, c, CS.stock_cap(q, YEAR)) for q, c in zip(qs, caps) if c != CS.stock_cap(q, YEAR)]
        self.assertEqual(len(qs), 9216 * len(TO_RETIRE))
        self.assertEqual(bad[:3], [])


class Limits(unittest.TestCase):
    def test_sams_cases(self):
        base = dict(goal="retire", lump="never", share="half", pension="half", emergency="yes", income="steady",
                    drop="buy", past="held", swing="max", born=YEAR - 65, retire=65)
        self.assertEqual(CS.stock_cap(dict(base, emergency="no"), YEAR), 60)
        young = dict(base, born=YEAR - 30)
        self.assertEqual(CS.stock_cap(dict(young, emergency="no"), YEAR), 75)            # 15+ years to go: 75%
        self.assertEqual(CS.stock_cap(dict(base, emergency="no", born=YEAR - 50), YEAR), 75)
        self.assertEqual(CS.stock_cap(dict(base, emergency="no", born=YEAR - 51), YEAR), 60)
        self.assertEqual(CS.stock_cap(dict(young, income="uneven"), YEAR), 95)           # uneven pay alone: no limit
        self.assertEqual(CS.stock_cap(dict(young, income="uneven", emergency="no"), YEAR), 75)
        self.assertEqual(CS.stock_cap(dict(young, income="unsure"), YEAR), 60)
        self.assertEqual(CS.stock_cap(dict(base, lump="7to15", born=YEAR - 55), YEAR), 75)
        self.assertEqual(CS.stock_cap(dict(base, drop="hold", born=YEAR - 49), YEAR), 85)
        self.assertEqual(CS.stock_cap(base, YEAR), 95)
        self.assertEqual(CS.stock_cap({}, YEAR), 85)                 # no answers: mixFor's defaults

    def test_capped_mix(self):
        self.assertEqual(CS.capped_mix({"US stocks": 47, "World stocks": 23, "Bonds": 30}, 60), {"US stocks": 40, "World stocks": 20, "Bonds": 40})
        ok = {"US stocks": 40, "World stocks": 20, "Bonds": 40}
        self.assertIs(CS.capped_mix(ok, 60), ok)                      # within the limit: untouched
        self.assertEqual(CS.capped_mix({"US stocks": 70, "World stocks": 30, "Bonds": 0}, 95)["Bonds"], 5)
        self.assertEqual(CS.capped_mix({"US stocks": 5, "World stocks": 5, "Bonds": 90}, 60), {"US stocks": 13, "World stocks": 7, "Bonds": 80})

    def test_the_bot_builds_a_capped_profile_from_an_over_limit_plan(self):
        import shutil as sh, tempfile
        from portfolio_bot import portfolio_dashboard as PD
        old, d = (PD.HERE, PD.ROOT), tempfile.mkdtemp()
        os.makedirs(os.path.join(d, "profiles"))
        json.dump({"name": "dad_practice", "mode": "sim", "rules": {}, "paycheck": {}, "transition": {"enabled": True},
                   "classes": {"US stocks": {"target": 54, "funds": ["VTI"]}, "World stocks": {"target": 26, "funds": ["VXUS"]},
                               "Bonds": {"target": 20, "funds": ["BND"]}}}, open(os.path.join(d, "profiles", "dad_practice.json"), "w"))
        PD.HERE, PD.ROOT = d, d
        self.addCleanup(lambda: (setattr(PD, "HERE", old[0]), setattr(PD, "ROOT", old[1]), sh.rmtree(d, ignore_errors=True)))
        data = {"plan": {"mix": {"US stocks": 47, "World stocks": 23, "Bonds": 30}}, "funded": {"amount": 20000, "method": "bank"},
                "quiz": dict(goal="retire", lump="never", share="half", pension="half", emergency="no", income="steady",
                             drop="buy", past="held", swing="max", born=YEAR - 65, retire=65, account="taxable"), "settings": {}}
        p = CS.client_profile_from("u-test-367", data)
        targets = {c: spec["target"] for c, spec in p["classes"].items()}
        self.assertEqual(targets, {"US stocks": 40, "World stocks": 20, "Bonds": 40})


if __name__ == "__main__":
    unittest.main()
