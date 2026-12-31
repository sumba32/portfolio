"""Connects the bot to the app's database (Supabase) WITHOUT opening the PC to the internet.

The bot reaches out; nothing reaches in. Every ~30 seconds it:
  - says it's alive (heartbeat), so the Admin tab shows "online"
  - picks up commands admins sent from the app (pause, resume, mode, approve, reject, stop, unstop),
    carries them out with the same rules as the dashboard, and reports the result
After each check (and every 30 minutes) it uploads the portfolio's numbers for the app.

Needs: site.json -> "supabase_url", and the SECRET key saved with set_supabase_key.bat
(Windows variable PORTFOLIO_SUPABASE_SECRET). The secret key never goes in the app or on GitHub."""
import math
import hashlib
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone

from portfolio_bot import portfolio_dashboard as PD
from portfolio_bot import build_site as BS

KEY_VAR = "PORTFOLIO_SUPABASE_SECRET"
ACTIONS = ("pause", "resume", "mode", "approve", "reject", "stop", "unstop", "add_cash")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _cfg():
    return json.load(open(BS.SITE_CFG)) if os.path.exists(BS.SITE_CFG) else {}


class Cloud:
    def __init__(self, url=None, key=None, opener=None):
        cfg = _cfg()
        self.url = (url or cfg.get("supabase_url") or "").rstrip("/")
        self.key = key or os.environ.get(KEY_VAR, "")
        self.profiles = cfg.get("profiles") or []
        self.open = opener or urllib.request.urlopen

    @property
    def ready(self):
        return bool(self.url and self.key)

    def _req(self, method, path, body=None, prefer=None):
        h = {"apikey": self.key, "Content-Type": "application/json", "Accept": "application/json"}
        if self.key.startswith("eyJ"):                       # older service_role keys are JWTs
            h["Authorization"] = "Bearer " + self.key
        if prefer:
            h["Prefer"] = prefer
        req = urllib.request.Request(self.url + "/rest/v1/" + path, method=method, headers=h,
                                     data=None if body is None else json.dumps(body, default=str).encode())
        try:
            with self.open(req, timeout=30) as r:
                raw = r.read()
                return r.status, (json.loads(raw) if raw else None)
        except urllib.error.HTTPError as e:
            return e.code, None

    # ------------------------------------------------------------ outgoing
    def heartbeat(self):
        now = datetime.now(timezone.utc).isoformat()
        for name in set(self.profiles) | set(client_profiles()) | set(test_profiles()):
            self._req("POST", "portfolios?on_conflict=id", {"id": name, "heartbeat": now},
                      prefer="resolution=merge-duplicates,return=minimal")

    # ------------------------------------------------------------ settings, alerts, run log
    def settings(self):
        """App-wide switches the admins set in the app: runner, trading_paused, announcement, signup_mode."""
        code, rows = self._req("GET", "app_settings?select=key,value")
        return {r["key"]: r["value"] for r in rows} if code == 200 and rows else {}

    def set_setting(self, key, value):
        code, _ = self._req("POST", "app_settings?on_conflict=key",
                            {"key": key, "value": value, "updated_by": "bot",
                             "updated_at": datetime.now(timezone.utc).isoformat()},
                            prefer="resolution=merge-duplicates,return=minimal")
        return code in (200, 201, 204)

    def add_alert(self, portfolio_id, level, title, body="", client=None):
        self._req("POST", "alerts", {"portfolio_id": portfolio_id, "level": level, "title": title[:200],
                                     "body": (body or "")[:2000], "client": client}, prefer="return=minimal")

    def log_email(self, client, to, kind, subject, ok, error=""):
        """Admin -> Emails: a record of every client email the bot tried to send (needs supabase_oversight.sql)."""
        self._req("POST", "email_log", {"client": client, "to_email": (to or "")[:200], "kind": kind[:40],
                                         "subject": (subject or "")[:200], "ok": bool(ok), "error": (error or "")[:300]},
                  prefer="return=minimal")

    def security_check(self):
        """Rows from the database's monthly self-check (needs supabase_monthly_check.sql); None if it isn't set up yet."""
        code, rows = self._req("POST", "rpc/security_self_check", {})
        return rows if code == 200 and isinstance(rows, list) else None

    def start_run(self, runner):
        code, rows = self._req("POST", "bot_runs", {"runner": runner}, prefer="return=representation")
        return rows[0]["id"] if code in (200, 201) and rows else None

    def finish_run(self, run_id, ok, checks=0, trades=0, summary="", error=""):
        if run_id is None:
            return
        self._req("PATCH", f"bot_runs?id=eq.{int(run_id)}",
                  {"finished_at": datetime.now(timezone.utc).isoformat(), "ok": ok, "checks": checks, "trades": trades,
                   "summary": summary[:2000], "error": (error or "")[:4000]}, prefer="return=minimal")

    def contacts(self):
        """{user id: {email, name, settings}} for emailing clients (read with the secret key; never published)."""
        out = {}
        c1, people = self._req("GET", "profiles?select=id,email,full_name")
        c2, data = self._req("GET", "client_data?select=user_id,settings:data->settings,plan_made:data->plan->made,plan_reviewed:data->plan->reviewed,checkin:data->checkin")
        for p in (people or []) if c1 == 200 else []:
            out[p["id"]] = {"email": p.get("email") or "", "name": p.get("full_name") or "", "settings": {}}
        for d in (data or []) if c2 == 200 else []:
            if d.get("user_id") in out and isinstance(d.get("settings"), dict):
                out[d["user_id"]]["settings"] = d["settings"]
            if d.get("user_id") in out:
                out[d["user_id"]]["plan_made"] = d.get("plan_reviewed") or d.get("plan_made")   # an automatic age change isn't a review
                out[d["user_id"]]["checkin"] = d.get("checkin")
        return out

    def drop_push_devices(self, uid, endpoints):
        """A phone unsubscribed (the push service said 404/410): take it off that client's device list.

        The record also holds the client's answers, settings and Payday Split list, and it's written back whole. So,
        like the app (#268), it's written only if it's still the copy read here (same updated_at), and the write gets a
        new updated_at so the app sees the change. If the client saved in between, nothing is written; the phone is
        still gone at the next notification, and it's dropped then."""
        code, rows = self._req("GET", f"client_data?user_id=eq.{uid}&select=data,updated_at")
        if code != 200 or not rows:
            return False
        data, was = rows[0].get("data") or {}, rows[0].get("updated_at")
        st = data.get("settings") or {}
        keep = [d for d in st.get("pushDevices") or [] if d.get("endpoint") not in set(endpoints)]
        if len(keep) == len(st.get("pushDevices") or []):
            return False
        st["pushDevices"] = keep
        data["settings"] = st
        same = "updated_at=is.null" if was is None else "updated_at=eq." + urllib.parse.quote(str(was), safe="")
        code, out = self._req("PATCH", f"client_data?user_id=eq.{uid}&{same}",
                              {"data": data, "updated_at": datetime.now(timezone.utc).isoformat()}, prefer="return=representation")
        return code == 200 and bool(out)

    # ------------------------------------------------------------ the bots' saved files (so they can run anywhere)
    def get_files(self):
        out, offset = {}, 0
        while True:
            code, rows = self._req("GET", f"bot_files?select=path,body&order=path.asc&limit=500&offset={offset}")
            if code != 200:
                raise RuntimeError(f"could not read saved bot files (Supabase said {code})")
            for r in rows or []:
                out[r["path"]] = r["body"]
            if not rows or len(rows) < 500:
                return out
            offset += 500

    def put_files(self, files):
        now, groups, batches = datetime.now(timezone.utc).isoformat(), {}, [[]]
        for k, v in files.items():
            groups.setdefault(account_of(k), []).append({"path": k, "body": v, "updated_at": now})
        for g in groups.values():                             # about 40 at a time, but one account's files always go together (#496)
            if batches[-1] and len(batches[-1]) + len(g) > 40:
                batches.append([])
            batches[-1] += g
        for b in filter(None, batches):
            code, _ = self._req("POST", "bot_files?on_conflict=path", b, prefer="resolution=merge-duplicates,return=minimal")
            if code not in (200, 201, 204):
                raise RuntimeError(f"could not save bot files (Supabase said {code})")
        return len(files)

    def push_snapshot(self):
        names = set(self.profiles) | set(client_profiles()) | set(test_profiles())
        data = [d for d in PD.data() if d["name"] in names]
        sent = 0
        for d in data:
            d["log"] = BS.PD_log_lines(d["name"])
            prof = json.load(open(os.path.join(PD.HERE, "profiles", d["name"] + ".json")))
            owner = prof.get("client_user")
            label = prof.get("client_label") or {"dad_practice": "Practice portfolio"}.get(d["name"], d["name"].replace("_", " ").title())
            body = {"id": d["name"], "label": label, "is_demo": not owner and not prof.get("test") and d.get("mode") == "sim", "client": owner,
                    "snapshot": json.loads(json.dumps(d, default=str)),
                    "heartbeat": datetime.now(timezone.utc).isoformat(),
                    "updated_at": datetime.now(timezone.utc).isoformat()}
            text = json.dumps(body)
            if any(bad in text for bad in BS.FORBIDDEN):
                return "cloud: NOT uploaded, safety check failed"
            code, _ = self._req("POST", "portfolios?on_conflict=id", body, prefer="resolution=merge-duplicates,return=minimal")
            if code in (200, 201, 204):
                sent += 1
            else:
                return f"cloud: upload failed (Supabase said {code}; check the secret key)"
        return f"cloud: uploaded {sent} portfolio(s)"

    # ------------------------------------------------------------ incoming commands
    def poll(self, log=print, cloud_mode=False, later=None):
        """Carry out the commands the app sent and mark each one done (or refused).

        later: a list to keep the answers for account changes (deposits, approve / not today, pause, control) in, instead
        of marking them done here. The cloud run saves the bots' files first and then marks them done (mark_done, #255):
        until the files are saved the change exists only on this runner, and if the run stops in between, the next run
        must do it again. That's safe: a deposit keeps its ID and an answered plan remembers it, so neither is done twice.
        Notifications are always marked at once, so a run that stops can't send "message every client" twice."""
        code, rows = self._req("GET", "commands?status=eq.pending&order=id.asc&limit=20")
        if code != 200 or not rows:
            return 0
        for c in rows:
            if c.get("portfolio_id") == PUSH_ALL_ID:
                from portfolio_bot import push as PUSH
                since = (datetime.now(timezone.utc) - timedelta(hours=20)).strftime("%Y-%m-%dT%H:%M:%SZ")   # no "+" in the web address
                code, recent = self._req("GET", f"commands?portfolio_id=eq.{PUSH_ALL_ID}&status=eq.done&done_at=gte.{since}&select=id")
                if code == 200 and recent:
                    ok, msg = False, "one message to all clients per day: this one wasn't sent"
                else:
                    try:
                        v = json.loads(c.get("value") or "{}")
                    except ValueError:
                        v = {}
                    ok, msg = PUSH.send_news(self, v.get("title"), v.get("body"))
                self._req("PATCH", f"commands?id=eq.{int(c['id'])}",
                          {"status": "done" if ok else "refused", "result": msg, "done_at": datetime.now(timezone.utc).isoformat()},
                          prefer="return=minimal")
                log(f"   app command: message to all clients -> {msg}")
                continue
            if c.get("portfolio_id") == PUSH_ID:
                from portfolio_bot import push as PUSH
                ok, msg = PUSH.send_test(self, c.get("requested_by"))
                self._req("PATCH", f"commands?id=eq.{int(c['id'])}",
                          {"status": "done" if ok else "refused", "result": msg, "done_at": datetime.now(timezone.utc).isoformat()},
                          prefer="return=minimal")
                log(f"   app command: test notification -> {msg}")
                continue
            if c.get("portfolio_id") == TEST_ID:
                v = str(c.get("value") or "")
                if v == "tests:create":
                    ok, msg = True, f"created {make_test_clients()} test client(s); they make their first plans at the next weekday check"
                elif v == "tests:lab":
                    ok, msg = True, f"started {make_lab()} Strategy Lab account(s); they invest at the next weekday check"
                elif v == "tests:robots":
                    from portfolio_bot import robots as RB
                    n = RB.make(os.path.join(PD.HERE, "profiles"), os.path.join(PD.HERE, "profiles", TEMPLATE + ".json"),
                                PD.save_profile, set(test_profiles()))
                    ok, msg = True, f"made {n} robot tester(s); they start living their days at the next check"
                elif v == "tests:robots:remove":
                    ok, msg = True, f"removed {remove_test_clients(self if cloud_mode else None, only='test_robot_')} robot tester(s)"
                elif v == "tests:report":
                    from portfolio_bot import report_card as RC
                    card = RC.build(now=datetime.now())
                    RC.save(card)
                    try:
                        self.add_alert("report_card", "info", card["title"], card["text"], None)
                    except Exception:
                        pass
                    ok, msg = True, card["title"]
                elif v == "tests:remove":
                    ok, msg = True, f"removed {remove_test_clients(self if cloud_mode else None)} test client(s)"
                else:
                    ok, msg = False, "unknown test-client command"
                self._req("PATCH", f"commands?id=eq.{int(c['id'])}",
                          {"status": "done" if ok else "refused", "result": msg, "done_at": datetime.now(timezone.utc).isoformat()},
                          prefer="return=minimal")
                log(f"   app command: test clients {v.split(':')[-1]} -> {msg}")
                continue
            ok, msg = apply_command(c.get("portfolio_id", ""), c.get("action", ""), c.get("value"),
                                    cloud=self if cloud_mode else None, pay_id=f"cmd-{int(c['id'])}")
            answer = {"status": "done" if ok else "refused", "result": msg, "done_at": datetime.now(timezone.utc).isoformat()}
            if later is None:
                self._req("PATCH", f"commands?id=eq.{int(c['id'])}", answer, prefer="return=minimal")
            else:
                later.append((int(c["id"]), answer))
            PD.audit("cloud", "/api/" + str(c.get("action")), c.get("portfolio_id", ""), c.get("value") or "", 200 if ok else 400)
            # GitHub shows run logs to other people: never who asked, what they typed or the answer (#512). Admin has all of it.
            log(f"   app command {int(c['id'])}: {'done' if ok else 'refused'}")
        return len(rows)

    def mark_done(self, answers):
        """Send the answers poll(later=...) kept back, once the files with those changes are saved (#255)."""
        for cid, answer in answers:
            code, _ = self._req("PATCH", f"commands?id=eq.{int(cid)}", answer, prefer="return=minimal")
            if code not in (200, 204):
                raise RuntimeError(f"could not mark command {cid} done (Supabase said {code}); the next run does it again")
        return len(answers)


# ---------------------------------------------------------------- one practice bot per client
MAX_CLIENTS = 100                 # the app's Admin counts down to this too (BOT_ROOM in index.html)
SKIPPED = []                      # whose saved data couldn't be read (this run); cloud_run tells the owners
LEFT_OUT = []                     # who is waiting because the bot is full (this run); cloud_run tells the owners
TEMPLATE = "dad_practice"


# ---------------------------------------------------------------- test clients (Admin -> Create test clients)
TEST_PREFIX = "test_"
PUSH_ALL_ID = "_push_all"         # the app sends: portfolio "_push_all", action "mode", value {"title", "body"} (Admin -> Message every client)
PUSH_ID = "_push_test"            # the app sends: portfolio "_push_test", action "mode", value "push:test" (Admin -> test notification)
TEST_ID = "_test_clients"          # the app sends: portfolio "_test_clients", action "mode", value "tests:create" / "tests:remove"
# (id, label, practice $, US %, World %, Bonds %, control) -- mixes made by the app's own plan rules for each persona
TEST_CLIENTS = [
    ("young_saver", "Young saver", 5000, 60, 30, 10, "auto"),
    ("steady_midcareer", "Steady mid-career", 85000, 57, 28, 15, "approve"),
    ("nervous_beginner", "Nervous beginner", 10000, 20, 10, 70, "approve"),
    ("sold_in_2020", "Sold in 2020", 120000, 37, 18, 45, "suggest"),
    ("house_soon", "Buying a house soon", 40000, 20, 10, 70, "approve"),
    ("debt_no_savings", "Debt, no emergency fund", 8000, 40, 20, 40, "approve"),
    ("near_retirement", "Near retirement", 450000, 47, 23, 30, "approve"),
    ("new_retiree", "New retiree (paycheck on)", 600000, 40, 20, 40, "auto"),
    ("older_retiree", "Older retiree", 300000, 54, 26, 20, "approve"),
    ("keep_what_i_have", "Keep what I have", 250000, 27, 13, 60, "suggest"),
]


# How each pretend client answers "Trades are waiting for your OK" (chance to approve, chance to decline; the rest
# never answer that day, like a busy person). They answer at least 20 minutes after the plan is made, like a real person.
TEST_HABITS = {
    "steady_midcareer": (0.90, 0.05),
    "nervous_beginner": (0.55, 0.35),
    "house_soon": (0.80, 0.10),
    "debt_no_savings": (0.60, 0.10),
    "near_retirement": (0.85, 0.10),
    "older_retiree": (0.75, 0.15),
}
TEST_ANSWER_AFTER_MIN = 20


def test_client_answer(name, plan, now):
    """What a pretend client does about a waiting plan right now: "approve", "reject" or None (not yet / never today).
    Same answer every time for the same client and day, so reruns don't flip it."""
    import hashlib
    if not name.startswith(TEST_PREFIX) or (plan or {}).get("status") != "pending approval":
        return None
    try:
        made = datetime.fromisoformat(plan.get("made", ""))
    except ValueError:
        return None
    if (now - made).total_seconds() < TEST_ANSWER_AFTER_MIN * 60:
        return None
    key = name[len(TEST_PREFIX):]
    if key.startswith("robot_"):
        from portfolio_bot import robots as RB
        ok, no = RB.HABITS.get(key[len("robot_"):], (0.85, 0.10))
    else:
        ok, no = TEST_HABITS.get(key, (0.85, 0.10))
    roll = int(hashlib.sha256(f"{name}|{plan.get('date')}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    if any(o.get("side") == "sell" for o in plan.get("orders") or []):
        ok -= 0.15                                           # people hesitate a bit more when something gets sold
    return "approve" if roll < ok else "reject" if roll < ok + no else None


def test_profiles():
    d = os.path.join(PD.HERE, "profiles")
    return sorted(f[:-5] for f in os.listdir(d) if f.startswith(TEST_PREFIX) and f.endswith(".json")) if os.path.isdir(d) else []


# Strategy Lab (admins only): same practice money, different ways of running it. Named test_lab_* so they
# stay staff-only like test clients (and "Remove all test clients" removes them too). See bot/portfolio_bot/lab.py.
LAB = [
    ("control", "Lab: standard (the plan clients get)", {"US stocks": (60, ["VTI", "ITOT"]), "World stocks": (30, ["VXUS", "IXUS"]),
                                                          "Bonds": (10, ["BND", "AGG"])}, None),
    ("trend", "Lab: trend rule (steps aside in downtrends)", {"US stocks": (60, ["VTI", "ITOT"]), "World stocks": (30, ["VXUS", "IXUS"]),
                                                              "Bonds": (10, ["BND", "AGG"])}, {"months": 10, "delay": 1}),
    ("value", "Lab: small-value tilt", {"US stocks": (40, ["VTI", "ITOT"]), "US small value": (20, ["AVUV", "DFSV"]),
                                        "World stocks": (20, ["VXUS", "IXUS"]), "World small value": (10, ["AVDV", "DISV"]),
                                        "Bonds": (10, ["BND", "AGG"])}, None),
    ("momentum", "Lab: dual momentum (follows the strongest market)", {"US stocks": (60, ["VTI", "ITOT"]), "World stocks": (30, ["VXUS", "IXUS"]),
                                                                       "Bonds": (10, ["BND", "AGG"])}, {"kind": "dual_momentum", "months": 12}),
    ("allweather", "Lab: all-weather mix (bonds, gold, commodities)", {"US stocks": (30, ["VTI", "ITOT"]), "Long Treasuries": (40, ["TLT", "VGLT"]),
                                                                       "Mid Treasuries": (15, ["IEF", "VGIT"]), "Gold": (7.5, ["GLD", "IAU"]),
                                                                       "Commodities": (7.5, ["PDBC", "DBC"])}, None),
    ("bitcoin", "Lab: standard + 5% bitcoin", {"US stocks": (57, ["VTI", "ITOT"]), "World stocks": (28, ["VXUS", "IXUS"]),
                                               "Bonds": (10, ["BND", "AGG"]), "Bitcoin": (5, ["IBIT", "FBTC"])}, None),
    ("sp500", "Lab: S&P 500 fund only (how Trump Accounts invest)", {"US stocks": (100, ["SPYM", "IVV"])}, None),
]
LAB_CASH = 100000
# The trend and momentum rules move most of an account in one day by design; the normal safety limits (35% a day,
# 60% per order) would hold those trades for a human look forever. Lab accounts only, practice money only.
LAB_LIMITS = {"max_sell_pct_per_day": 100, "max_order_pct": 100}


def make_lab():
    have = set(test_profiles())
    made = 0
    for key, label, classes, trend in LAB:
        name = TEST_PREFIX + "lab_" + key
        if name in have:
            path = os.path.join(PD.HERE, "profiles", name + ".json")
            try:
                p = json.load(open(path))
            except (OSError, ValueError):
                continue
            if any((p.get("limits") or {}).get(k) != v for k, v in LAB_LIMITS.items()):   # older lab accounts
                p["limits"] = dict(p.get("limits") or {}, **LAB_LIMITS)
                PD.save_profile(name, p)
            continue
        p = json.load(open(os.path.join(PD.HERE, "profiles", TEMPLATE + ".json")))
        for k in ("glide", "_help_glide", "accounts", "_tuned", "_help"):
            p.pop(k, None)
        p.update({"name": name, "enabled": True, "mode": "sim", "test": True, "lab": True, "client_label": label,
                  "sim_start_cash": float(LAB_CASH), "created": date.today().isoformat(), "control": "auto",
                  "approval": False, "paused": False, "account_type": "ira"})
        p["classes"] = {c: {"target": t, "funds": f} for c, (t, f) in classes.items()}
        if trend:
            p["trend"] = trend
        p["limits"] = dict(p.get("limits") or {}, **LAB_LIMITS)
        p["transition"] = dict(p.get("transition") or {}, enabled=False)
        p["paycheck"] = dict(p.get("paycheck") or {}, enabled=False, amount=0)
        PD.save_profile(name, p)
        made += 1
    return made


def make_test_clients():
    have = set(test_profiles())
    made = 0
    for key, label, cash, us, world, bonds, ctl in TEST_CLIENTS:
        name = TEST_PREFIX + key
        if name in have:
            continue
        p = json.load(open(os.path.join(PD.HERE, "profiles", TEMPLATE + ".json")))
        for k in ("glide", "_help_glide", "accounts", "_tuned", "_help"):
            p.pop(k, None)
        p.update({"name": name, "enabled": True, "mode": "sim", "test": True, "client_label": "Test: " + label,
                  "sim_start_cash": float(cash), "created": date.today().isoformat(), "control": ctl,
                  "approval": ctl == "approve", "paused": False, "account_type": "taxable"})
        for c, t in (("US stocks", us), ("World stocks", world), ("Bonds", bonds)):
            p["classes"][c]["target"] = t
        p["transition"] = dict(p.get("transition") or {}, enabled=False)
        p["paycheck"] = dict(p.get("paycheck") or {}, enabled=key == "new_retiree", amount=2000 if key == "new_retiree" else 0,
                             start=date.today().replace(day=1).isoformat())
        PD.save_profile(name, p)
        made += 1
    return made


def remove_test_clients(cloud=None, only=TEST_PREFIX):
    """Remove test clients and all their records. only="test_robot_" removes just the robots."""
    import shutil
    names = [n for n in test_profiles() if n.startswith(only)]
    for n in names:
        try:
            os.remove(os.path.join(PD.HERE, "profiles", n + ".json"))
        except OSError:
            pass
        shutil.rmtree(os.path.join(ROOT, "logs", "portfolio", n), ignore_errors=True)
    if cloud is not None:                                     # wipe them from the database too
        cloud._req("DELETE", f"bot_files?path=like.logs/portfolio/{only}*", prefer="return=minimal")
        cloud._req("DELETE", f"bot_files?path=like.portfolio_bot/profiles/{only}*", prefer="return=minimal")
        cloud._req("DELETE", f"portfolios?id=like.{only}*", prefer="return=minimal")
        cloud._req("DELETE", f"alerts?portfolio_id=like.{only}*", prefer="return=minimal")
    return len(names)


def client_profiles():
    d = os.path.join(PD.HERE, "profiles")
    return sorted(f[:-5] for f in os.listdir(d) if f.startswith("client_") and f.endswith(".json"))


def _clean_mix(mix):
    try:
        us, world, bonds = (int(round(float(mix[k]))) for k in ("US stocks", "World stocks", "Bonds"))
    except (KeyError, TypeError, ValueError):
        return None
    if min(us, world, bonds) < 0 or us + world + bonds != 100:
        return None
    return {"US stocks": us, "World stocks": world, "Bonds": bonds}


def stock_cap(quiz, year=None):
    """The most stock (in %) a client's answers allow: the same caps as index.html mixFor(), kept in step by
    test_stock_cap.py, which runs the app's own function. The bot checks this itself (#367): a saved plan is the
    client's own data, so the app alone can't be the only guard. Unknown or missing answers use mixFor's defaults."""
    q = quiz if isinstance(quiz, dict) else {}
    year = year or date.today().year
    try:
        to_retire = float(q.get("retire")) - (year - float(q.get("born")))
    except (TypeError, ValueError):
        to_retire = None
    caps = [{"lt3": 30, "3to7": 50, "7to15": 75}.get(q.get("lump"), 100)]
    if q.get("emergency") == "no":
        caps.append(75 if to_retire is not None and to_retire >= 15 else 60)
    if q.get("income") == "unsure":
        caps.append(60)
    if q.get("goal") == "preserve":
        caps.append(40)
    if to_retire is not None and q.get("share") == "most" and to_retire <= 10 and q.get("pension") != "most":
        caps.append(70)
    if to_retire is not None and q.get("pension") == "little" and to_retire <= 5:
        caps.append(70)
    tol_drop = {"sell": 30, "some": 55, "hold": 85, "buy": 95}.get(q.get("drop"), 85)
    tol_swing = {"safe": 30, "balanced": 60, "growth": 85, "max": 95}.get(q.get("swing"), 85)
    tol_past = 55 if q.get("past") == "sold" else 95
    caps.append(min(tol_drop, tol_swing, tol_past))
    return max(20, min(95, min(caps)))


def capped_mix(mix, cap):
    """A clean mix with its stocks brought down to `cap` (and into 20-95%), split US / world like the app
    (world = 33% of stocks, rounded half up). Returns the same mix when it's already within the limits."""
    stocks = mix["US stocks"] + mix["World stocks"]
    want = max(20, min(95, cap, stocks))
    if want == stocks:
        return mix
    world = int(math.floor(want * 0.33 + 0.5))
    return {"US stocks": want - world, "World stocks": world, "Bonds": 100 - want}


def client_profile_from(user_id, data, existing=None):
    """Build or update a client's practice profile from what they entered in the app. Everything from the app
    is checked: only a valid mix, a bounded amount, and known choices are accepted."""
    if not isinstance(data, dict):
        return None
    mix = _clean_mix(((data.get("plan") or {}).get("mix")) or {})
    funded = data.get("funded") or {}
    if not mix or not funded:
        return None
    mix = capped_mix(mix, stock_cap(data.get("quiz")))         # a hard limit, checked here too (#367)
    s = data.get("settings") or {}
    quiz = data.get("quiz") or {}
    if existing:
        p = json.loads(json.dumps(existing))                  # a copy, so changes can be compared to what's saved
    else:
        p = json.load(open(os.path.join(PD.HERE, "profiles", TEMPLATE + ".json")))
        for k in ("glide", "_help_glide", "accounts", "_tuned", "_help"):
            p.pop(k, None)
        amount = 0
        for v in (funded.get("amount"), quiz.get("amount")):   # what they funded, else the amount from their answers
            try:
                amount = float(v or 0)
            except (TypeError, ValueError):
                amount = 0
            if amount >= 100:
                break
        p["sim_start_cash"] = round(min(10_000_000, amount if amount >= 100 else 10_000), 2)
        p["client_user"] = str(user_id)
        p["client_label"] = "Practice account"
        p["created"] = date.today().isoformat()
        p["paycheck"] = dict(p.get("paycheck") or {}, enabled=False, amount=0)
        acct = quiz.get("account")
        p["account_type"] = acct if acct in ("taxable", "traditional", "roth") else "taxable"
        p["transition"] = dict(p.get("transition") or {}, enabled=False)
    p["name"] = "client_" + "".join(ch for ch in str(user_id) if ch.isalnum())[:12]
    p["enabled"] = True
    p["mode"] = "sim"
    for c, t in mix.items():
        p["classes"][c]["target"] = t
    ctl = s.get("control")
    p["control"] = ctl if ctl in ("suggest", "approve", "auto") else "approve"
    p["approval"] = p["control"] == "approve"
    p["paused"] = bool(s.get("paused"))
    # a small cash cushion: 1% of the account's current value, at most $1,000 (a flat $1,000 left small accounts uninvested)
    p["rules"]["cash_reserve"] = 1000.0          # at most $1,000 ...
    p["rules"]["cash_reserve_pct"] = 1           # ... and only 1% of what the account is worth now (follows deposits/withdrawals)
    p["rules"]["min_trade"] = round(min(50.0, max(5.0, 0.02 * float(p.get("sim_start_cash") or 0))), 2)
    # Settings -> Taxes: most taxable gain the bot may take per year (0 = no limit), and stocks never to sell
    try:
        cap = float(s.get("taxCap") or 0)
    except (TypeError, ValueError):
        cap = 0.0
    p["rules"]["max_gain_per_year"] = round(min(max(cap, 0.0), 10_000_000.0), 2)
    # Goals -> Retirement paycheck. (Before this the app saved it but the client's bot never got it.)
    pc = s.get("paycheck") or {}
    try:
        amt = float(pc.get("amount") or 0)
    except (TypeError, ValueError):
        amt = 0.0
    start = str(pc.get("start") or "")
    on = bool(pc.get("on")) and 0 < amt <= 1_000_000 and bool(re.fullmatch(r"\d{4}-\d{2}", start))
    p["paycheck"] = dict(p.get("paycheck") or {}, enabled=on, amount=round(amt, 2) if on else 0,
                         start=(start + "-01") if on else "2100-01-01", day=1, flexible=bool(pc.get("flex")))
    # "Ease in over 6 months" (#490): the first deposit goes in a sixth at a time. Turned off = the rest goes in at the next check.
    p.pop("ease", None)
    if funded.get("ease") is True:
        try:
            p["ease"] = {"amount": float(p["sim_start_cash"]), "months": 6, "start": date.fromisoformat(str(funded.get("date"))[:10]).isoformat()}
        except (KeyError, TypeError, ValueError):
            pass
    keep = [str(k).strip().upper() for k in (s.get("keep") or []) if isinstance(k, str)]
    p["transition"] = dict(p.get("transition") or {}, keep=[k for k in keep if re.fullmatch(r"[A-Z.]{1,6}", k)][:50],
                           max_gain_per_year=p["rules"]["max_gain_per_year"])
    return p


def sync_clients(cloud, start_bot=None, log=print):
    """Create or update each funded client's practice bot from the app's records."""
    code, rows = cloud._req("GET", "client_data?select=user_id,data")
    if code != 200 or not rows:
        return 0
    made = 0
    LEFT_OUT.clear()
    SKIPPED.clear()
    have = set(client_profiles())
    for r in rows:
        uid = str(r.get("user_id") or "")
        if len(uid) < 12:
            continue
        name = "client_" + "".join(ch for ch in uid if ch.isalnum())[:12]
        path = os.path.join(PD.HERE, "profiles", name + ".json")
        try:                                              # one client's broken data never holds up everyone else (#496)
            existing = json.load(open(path)) if os.path.exists(path) else None
            p = client_profile_from(uid, r.get("data"), existing)
        except Exception as e:
            SKIPPED.append(name)
            log(f"   {name}: couldn't read their saved plan or settings ({type(e).__name__}); left as it was")
            continue
        if not p:
            continue
        if not existing and len(have) >= MAX_CLIENTS:     # full: never skip someone silently (#434)
            LEFT_OUT.append(name)
            continue
        if existing == p:
            continue
        PD.save_profile(name, p)
        if not existing:
            have.add(name)
            made += 1
            log(f"   new client practice account {name}")      # no amounts or mix: GitHub's run logs are public (#501)
            if start_bot:
                start_bot(name)
    return made


def apply_command(name, action, value=None, cloud=None, pay_id=None):
    """Same rules as the dashboard's buttons. Returns (ok, message).
    pay_id: the command's own ID number (cmd-<id>). A payment with it is never added to an account twice (#245), and a
    plan answered with it isn't answered again (#255): a repeat after a run that couldn't report back says it's done."""
    if action not in ACTIONS:
        return False, "unknown action"
    if action in ("stop", "unstop") and cloud is not None:   # in the cloud the switch lives in the database
        if not cloud.set_setting("trading_paused", action == "stop"):
            return False, "could not change the switch"
        return True, "emergency stop ON (all trading paused)" if action == "stop" else "emergency stop lifted"
    if action in ("stop", "unstop"):
        stop = os.path.join(PD.HERE, "STOP")
        if action == "stop":
            open(stop, "w").write("stopped from the app\n")
            return True, "emergency stop ON"
        if os.path.exists(stop):
            os.remove(stop)
        return True, "emergency stop lifted"
    if name not in PD.profiles():
        return False, "unknown portfolio"
    if action in ("approve", "reject"):
        from portfolio_bot import run_portfolio as RP
        store = RP.Store(name)
        st = store.load_state()
        if pay_id and pay_id in (st.get("answered") or []):  # done on an earlier run that couldn't report back (#255)
            return True, f"{'approved' if action == 'approve' else 'rejected'} (already done, not repeated)"
        path = os.path.join(PD.ROOT, "logs", "portfolio", name, "plan.json")
        if not os.path.exists(path):
            return False, "no plan"
        doc = json.load(open(path))
        if doc.get("status") != "pending approval":
            return False, f"plan is '{doc.get('status')}'"
        if doc.get("date") != date.today().isoformat():
            return False, "plan is from an earlier day"
        doc["status"] = "approved" if action == "approve" else "rejected"
        json.dump(doc, open(path, "w"), indent=1)
        dp = os.path.join(PD.ROOT, "logs", "portfolio", name, "decisions.csv")
        new = not os.path.exists(dp)
        with open(dp, "a", newline="", encoding="utf-8") as f:     # same file the dashboard writes (report card + trust)
            if new:
                f.write("date,choice,trades,dollars\n")
            f.write(f"{doc['date']},{doc['status']},{len(doc.get('orders') or [])},"
                    f"{round(sum(o.get('dollars', 0) for o in doc.get('orders') or []), 2)}\n")
        if pay_id:                                           # the plan file is rewritten after trading, so keep it here
            st["answered"] = (st.get("answered") or [])[-49:] + [pay_id]
            store.save_state(st)
        return True, doc["status"]
    prof = json.load(open(os.path.join(PD.HERE, "profiles", name + ".json")))
    if action == "add_cash":                                 # practice money only
        try:
            amt = round(float(value), 2)
        except (TypeError, ValueError):
            return False, "amount must be a number"
        if prof.get("mode", "sim") != "sim":
            return False, "only practice accounts can get practice money"
        if not 1 <= abs(amt) <= 1_000_000:
            return False, "amount must be between $1 and $1,000,000"
        from portfolio_bot import run_portfolio as RP
        store = RP.Store(name)
        broker = RP.make_broker(prof, store)
        if broker.has_payment(pay_id):                       # done on an earlier run that couldn't report back
            return True, f"practice cash {'+' if amt > 0 else '-'}${abs(amt):,.2f} (already done, not repeated)"
        cash, _ = broker.account()
        if amt < 0 and -amt > cash:
            return False, f"only ${cash:,.2f} cash to take out"
        broker.add_cash(amt, pay_id)
        st = store.load_state()
        st["deposits"] = st.get("deposits", 0) + amt
        store.save_state(st)
        store.log(f"Practice {'deposit' if amt > 0 else 'withdrawal'} of ${abs(amt):,.2f} from the app."
                  + (" It gets invested at the next check." if amt > 0 else ""))
        return True, f"practice cash {'+' if amt > 0 else '-'}${abs(amt):,.2f}"
    if action in ("pause", "resume"):
        prof["paused"] = action == "pause"
    else:                                                     # mode
        if value not in ("suggest", "approve", "auto"):
            return False, "mode must be suggest, approve or auto"
        if prof.get("mode") == "shadow" and value != "suggest":
            return False, "read-only portfolio: suggest only"
        prof["control"] = value
        prof["approval"] = value == "approve"
    PD.save_profile(name, prof)
    return True, "paused" if action == "pause" else "resumed" if action == "resume" else f"control = {value}"


def run(log=print, every=30, start_bot=None):
    """Background loop for run_all.py."""
    c = Cloud()
    if not c.ready:
        log("cloud: not connected (needs supabase_url in site.json and set_supabase_key.bat)")
        return
    try:
        sync_clients(c, start_bot, log)
    except Exception as e:
        log(f"cloud: client sync error ({e})")
    log("cloud: connected. " + c.push_snapshot())
    last_push = last_sync = time.time()
    while True:
        try:
            c.heartbeat()
            c.poll(log)
            if time.time() - last_sync > 300:
                if sync_clients(c, start_bot, log):
                    c.push_snapshot()
                last_sync = time.time()
            if time.time() - last_push > 1800:
                c.push_snapshot()
                last_push = time.time()
        except Exception as e:                               # never let the cloud link hurt the bot
            log(f"cloud: error ({e})")
        time.sleep(every)


# ---------------------------------------------------------------- moving the bots' files to and from the database
SAFE_PATH = re.compile(r"^(logs/portfolio/[A-Za-z0-9_]+/[A-Za-z0-9_.-]+|logs/portfolio/[A-Za-z0-9_.-]+"
                       r"|portfolio_bot/profiles/[A-Za-z0-9_-]+\.json)$")
LOCAL_ONLY = {"bot.lock", "heartbeat.txt", "plan.json.tmp", "state.json.tmp"}
SHARED = ("market_history.csv", "fee_cache.json", "admin_audit.csv", "report_cards.md")
LOG_KEEP = 400                                               # lines of bot.log kept in the cloud


def safe_path(rel):
    return bool(SAFE_PATH.match(rel)) and ".." not in rel and not rel.endswith(".tmp")


def account_of(path):
    """Which portfolio a saved file belongs to (its profile, or anything in its log folder)."""
    parts = path.split("/")
    if path.startswith("logs/portfolio/") and len(parts) > 3:
        return parts[2]
    return parts[-1][:-5] if path.startswith("portfolio_bot/profiles/") and path.endswith(".json") else path


def local_files(names, root=None):
    """The files that make up these portfolios' memory, as {relative path: text}."""
    root = root or ROOT
    out = {}

    def add(rel):
        full = os.path.join(root, *rel.split("/"))
        if not safe_path(rel) or not os.path.isfile(full) or os.path.getsize(full) > 3_000_000:
            return
        try:
            text = open(full, encoding="utf-8").read()
        except UnicodeDecodeError:
            return
        if rel.endswith("/bot.log"):
            text = "\n".join(text.splitlines()[-LOG_KEEP:]) + "\n"
        out[rel] = text
    for n in names:
        add(f"portfolio_bot/profiles/{n}.json")
        d = os.path.join(root, "logs", "portfolio", n)
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                if f not in LOCAL_ONLY:
                    add(f"logs/portfolio/{n}/{f}")
    for f in SHARED:
        add(f"logs/portfolio/{f}")
    return out


def write_files(files, root=None):
    root = root or ROOT
    n = 0
    for rel, text in files.items():
        if not safe_path(rel):
            continue
        full = os.path.join(root, *rel.split("/"))
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        n += 1
    return n


def fingerprint(files):
    return {k: hashlib.sha256(v.encode()).hexdigest() for k, v in files.items()}


def changed(before, files):
    fp = fingerprint(files)
    return {k: files[k] for k in files if before.get(k) != fp[k]}
