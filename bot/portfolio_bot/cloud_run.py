"""Runs every portfolio bot in the cloud (GitHub Actions), so nothing depends on Sam's PC being on.

Each run (every 15 minutes on weekdays, every 3 hours otherwise):
  1. loads the bots' saved files from the database (Supabase table bot_files)
  2. creates practice accounts for newly funded clients and carries out commands sent from the app
  3. runs the once-a-weekday check for each portfolio when it's due, and trades plans that were approved
  4. uploads the numbers for the app, saves the files back, and logs the run (Admin -> System)

Runs never overlap (the workflow allows one at a time). A run that GitHub starts late or skips is caught up
by the next one: a check is "due" until it has happened that day.

    python -m portfolio_bot.cloud_run               a normal run
    python -m portfolio_bot.cloud_run --build-only  only build the read-only site (used when the app is updated)

Needs the environment variable PORTFOLIO_SUPABASE_SECRET (a GitHub Actions secret). It never prints it."""
import argparse
import json
import os
import shutil
import sys
import traceback
from datetime import date, datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from portfolio_bot import cloud_sync as CS  # noqa: E402
from portfolio_bot import push as PUSH  # noqa: E402
from portfolio_bot import run_portfolio as RP  # noqa: E402
from portfolio_bot import build_site as BS  # noqa: E402
from portfolio_bot import extras as X  # noqa: E402
from portfolio_bot import mailer as M  # noqa: E402
from portfolio_bot import brokers as B  # noqa: E402

STOP = os.path.join(HERE, "STOP")
META = "logs/portfolio/cloud_meta.json"


def names():
    cfg = CS._cfg()
    have = set(RP_profiles())
    return [n for n in sorted(set(cfg.get("profiles") or []) | set(CS.client_profiles()) | set(CS.test_profiles())) if n in have]


def RP_profiles():
    d = os.path.join(HERE, "profiles")
    return [f[:-5] for f in os.listdir(d) if f.endswith(".json")] if os.path.isdir(d) else []


def level_of(title):
    t = title.lower()
    if "error" in t or "failed" in t:
        return "error"
    if "needs a look" in t or "missed" in t or "blocked" in t:
        return "warn"
    if "traded" in t or "paycheck sent" in t:
        return "good"
    return "info"


class AlertHook:
    """Bot alerts go to the app (Admin -> Alerts, and the client's own notifications) and, for problems,
    to Sam's phone if PORTFOLIO_NTFY_TOPIC is set as a secret."""

    def __init__(self, cloud):
        self.cloud = cloud
        self.current = None                      # (portfolio id, client uuid or None)
        self.sent = []

    def __call__(self, title, msg):
        pid, client = self.current or ("", None)
        if title.startswith("Portfolio weekly"):
            short = "Weekly summary"
        else:
            short = title.split(": ", 1)[1] if title.startswith("Portfolio ") and ": " in title else title
        short = short[:1].upper() + short[1:]
        body = (msg or "").replace("the portfolio dashboard", "the app").replace("portfolio dashboard", "app")
        lvl = level_of(title)
        try:
            self.cloud.add_alert(pid, lvl, short, body, client)
        except Exception:
            pass
        self.sent.append((pid, lvl, short, body, client))
        if lvl in ("error", "warn"):
            ping_owners(short, f"{pid}: {body}")


def ping_owners(title, body):
    """A phone alert to the owners (the PORTFOLIO_NTFY_TOPIC secret). Returns True if it was sent."""
    topic = os.environ.get("PORTFOLIO_NTFY_TOPIC", "").strip()
    if not topic:
        return False
    try:
        import requests
        r = requests.post(f"https://ntfy.sh/{topic}", data=body[:3000].encode(), headers={"Title": title[:200]}, timeout=10)
        return r.ok
    except Exception:
        return False


def room_left(meta, now, ping=ping_owners):
    """Tell the owners when the bot is nearly full, and every day somebody is left waiting (#434). At most one ping a day."""
    have, out, day = len(CS.client_profiles()), len(CS.LEFT_OUT), now.date().isoformat()
    if not out and have < 0.8 * CS.MAX_CLIENTS:
        meta.pop("room_ping", None)
        return None
    if meta.get("room_ping") == (day if out else "nearly"):
        return None
    meta["room_ping"] = day if out else "nearly"
    title = f"{out} new tester(s) are waiting: the bot is full" if out else f"Nearly full: {have} of {CS.MAX_CLIENTS} practice accounts"
    ping(title, "Pause sign-ups in Admin -> More -> Tools -> Sign-ups, or ask your Claude to make room (MAX_CLIENTS)." if out
         else "New testers still get an account for now. Ask your Claude to make room before it fills up.")
    return title


def data_problems(meta, now, ping=ping_owners):
    """Tell the owners, once a day, when a client's saved data couldn't be read: their bot keeps its old settings (#496)."""
    out, day = len(CS.SKIPPED), now.date().isoformat()
    if not out:
        meta.pop("data_ping", None)
        return None
    title = f"{out} client account(s) have saved data the bot can't read"
    if meta.get("data_ping") != day:
        meta["data_ping"] = day
        ping(title, "New settings, like a pause, aren't reaching their bot. Everyone else is fine. Ask your Claude to look at: "
             + ", ".join(CS.SKIPPED[:5]))
    return title


def app_problems(cloud, ping=ping_owners):
    """New kinds of errors the app hit on someone's phone (#435): one ping for all of them, then marked as told."""
    code, rows = cloud._req("GET", "app_errors?select=id,message,page,device,times&told=is.false&fixed=is.false&order=id&limit=50")
    if code != 200 or not rows:                     # nothing new, or the database doesn't have this yet
        return None
    ids = ",".join(str(int(r["id"])) for r in rows)
    code, _ = cloud._req("PATCH", f"app_errors?id=in.({ids})", {"told": True}, prefer="return=minimal")
    if code not in (200, 204):
        return None                                 # couldn't mark them, so don't ping about them every run
    first = rows[0]
    more = f" And {len(rows) - 1} more." if len(rows) > 1 else ""
    ping("The app hit a new problem", f"On {first.get('page') or 'a page'} ({first.get('device') or 'unknown device'}): "
         f"{str(first.get('message'))[:200]}.{more} See Admin -> Tools -> App problems.")
    return f"{len(rows)} new app problem(s)"


def monthly_security(cloud, meta, now, ping=ping_owners):
    """Once a month (first run after 9 AM on or after the 1st): run the database's security self-check and tell the
    owners what it found. Staff accounts are listed so the owners can confirm them; anything else is a problem."""
    month = now.strftime("%Y-%m")
    if meta.get("security_month") == month or now.hour < 9:
        return None
    rows = cloud.security_check()
    meta["security_month"] = month
    if rows is None:
        body = ("The monthly security check isn't set up in the database yet. Paste bot/supabase_monthly_check.sql "
                "into Supabase -> SQL Editor -> Run.")
        title, level = "Monthly security check: set-up needed", "warn"
    else:
        staff = [r.get("item", "") for r in rows if str(r.get("problem", "")).startswith("STAFF")]
        found = [r for r in rows if not str(r.get("problem", "")).startswith("STAFF")]
        lines = [f"- {r.get('problem', '')}: {r.get('item', '')}. Fix: {r.get('fix', '')}" for r in found[:12]]
        if len(found) > 12:
            lines.append(f"- and {len(found) - 12} more (run bot/security_check.sql to see all)")
        staff_line = "Staff accounts (check you expect each one): " + (", ".join(staff) or "none")
        if found:
            title, level = f"Monthly security check: {len(found)} thing(s) to look at", "warn"
            body = "\n".join(lines + ["", staff_line])
        else:
            title, level = "Monthly security check: all clear", "info"
            body = staff_line + "\nAlso open Supabase -> Advisors -> Security Advisor once this month."
    try:
        cloud.add_alert("security", level, title, body, None)
    except Exception:
        pass
    ping(title, body)
    return title


def reprice_plans(now=None, prices_fn=None):
    """Keep what clients see on today's prices: re-value every account's holdings with fresh prices (every run while
    the market is open, then once after the close, and once more in the evening for mutual funds' daily price).
    Only values change; plans, orders and trades don't. Returns how many accounts were updated."""
    from zoneinfo import ZoneInfo
    now = (now or datetime.now(ZoneInfo("America/Los_Angeles"))).astimezone(ZoneInfo("America/New_York"))
    plans = {}
    for name in names():
        path = os.path.join(ROOT, "logs", "portfolio", name, "plan.json")
        try:
            plan = json.load(open(path))
        except Exception:
            continue
        if plan.get("holdings"):
            plans[name] = (path, plan)
    if not plans:
        return 0
    open_now = B.nyse_open(now)
    close_hm = 13 * 60 if now.date().isoformat() in B.NYSE_EARLY_CLOSE else 16 * 60

    def due(plan):
        at = plan.get("priced_at") or plan.get("made")
        try:
            last = datetime.fromisoformat(str(at))
            last = last.astimezone(ZoneInfo("America/New_York")) if last.tzinfo else last.replace(tzinfo=ZoneInfo("America/Los_Angeles")).astimezone(ZoneInfo("America/New_York"))
        except (TypeError, ValueError):
            return True
        if open_now:
            return (now - last).total_seconds() >= 10 * 60
        sess = B.last_session(now)
        close_at = datetime.combine(sess, datetime.min.time(), ZoneInfo("America/New_York")).replace(hour=close_hm // 60, minute=close_hm % 60)
        funds_at = close_at.replace(hour=20, minute=30)            # mutual funds have posted their daily price by now
        has_fund = any(B.is_mutual_fund(h["symbol"]) for h in plan["holdings"])
        return last < close_at + timedelta(minutes=15) <= now or (has_fund and last < funds_at <= now)

    todo = {n: v for n, v in plans.items() if due(v[1])}
    if not todo:
        return 0
    syms = sorted({h["symbol"] for _, plan in todo.values() for h in plan["holdings"]})
    prices, _ = (prices_fn or B.live_prices)(syms)
    info = dict(B.QUOTE_INFO)
    stamp = now.isoformat(timespec="seconds")
    done = 0
    for name, (path, plan) in todo.items():
        changed = False
        for h in plan["holdings"]:
            px = prices.get(h["symbol"])
            if px and not (info.get(h["symbol"]) or {}).get("problem"):
                h["price"], h["value"] = px, round(float(h.get("shares") or 0) * px, 2)
                changed = True
        if not changed:
            continue
        plan["equity"] = round(float(plan.get("cash") or 0) + sum(float(h.get("value") or 0) for h in plan["holdings"]), 2)
        plan["priced_at"] = stamp
        plan["price_info"] = {h["symbol"]: info[h["symbol"]] for h in plan["holdings"] if h["symbol"] in info}
        json.dump(plan, open(path, "w"), indent=1, default=str)
        done += 1
    return done


def push_failures(meta, now, pushed, ping=None):
    """Phone notifications that failed for a reason on our side (wrong or expired sending key, an outage) used to
    vanish. Now they're in the run log, and the owners get one ping a day while it keeps happening."""
    fails = list(PUSH.FAILS)
    if not fails:
        return None
    common = max(set(fails), key=fails.count)
    note = f"{len(fails)} phone notification(s) failed ({common})"
    day = now.strftime("%Y-%m-%d")
    if meta.get("push_fail_day") != day:
        meta["push_fail_day"] = day
        hint = (" The sending key may not match the app's public key: check the PORTFOLIO_PUSH_PRIVATE_KEY secret."
                if any(c in common for c in ("401", "403")) else "")
        (ping or ping_owners)("Phone notifications are failing",
                              f"{note}. {pushed} went through this run.{hint} See docs/NOTIFICATIONS.md.")
    return note


def email_failures(meta, now, mailer, ping=None):
    """Client emails that failed used to show only in Admin. Now the owners get one ping a day, in plain words (#295)."""
    fails = list(mailer.fails)
    if not fails:
        return None
    common = max(set(fails), key=fails.count)
    low = common.lower()
    why = ("The email service refused the saved password or key: check the PORTFOLIO_SMTP_PASSWORD secret." if any(w in low for w in ("535", "authentication", "api key", "not accepted")) else
           "Today's sending limit is used up. It starts again tomorrow, or move to a bigger plan." if any(w in low for w in ("quota", "limit", "too many", "429", "450")) else
           "The address we send from isn't verified with the email service: check Resend -> Domains." if any(w in low for w in ("not verified", "verify", "domain")) else
           f"The email service said: {common[:160]}")
    note = f"{len(fails)} email(s) failed"
    day = now.strftime("%Y-%m-%d")
    if meta.get("email_fail_day") != day:
        meta["email_fail_day"] = day
        (ping or ping_owners)("Client emails are failing", f"{note}. {why} Each one is listed in Admin -> Oversight -> Emails.")
    return note


def trades_count(store):
    p = store.p("trades.csv")
    if not os.path.exists(p):
        return 0
    with open(p, encoding="utf-8") as f:
        return max(0, sum(1 for _ in f) - 1)


def due(profile, store, now):
    st = store.load_state()
    run_at = profile.get("run_time", "07:00")
    return now.weekday() < 5 and now.strftime("%H:%M") >= run_at and st.get("last_run") != now.date().isoformat()


DEPOSIT_TIME = "11:45"   # #281: weekdays after this (Pacific), one more look for money that came in after the morning check


def deposit_due(profile, store, now):
    """Dollars of new money since this morning's check, if it's time for the afternoon deposits-only check, else 0:
    a weekday after 11:45, the morning check done, no afternoon check yet today, and at least one minimum trade."""
    if now.weekday() >= 5 or now.strftime("%H:%M") < DEPOSIT_TIME:
        return 0.0
    st = store.load_state()
    day = now.date().isoformat()
    if st.get("last_run") != day or st.get("deposit_check") == day or "deposits_at_check" not in st:
        return 0.0
    new = float(st.get("deposits") or 0) - float(st.get("deposits_at_check") or 0)
    return round(new, 2) if new >= float((profile.get("rules") or {}).get("min_trade", 25)) else 0.0


def still_waiting(store):
    try:
        return json.load(open(store.plan_path)).get("status") == "pending approval"
    except (OSError, ValueError, AttributeError):
        return False


def plan_waiting(store, day):
    """A plan from today is waiting for the client's OK: the afternoon check never replaces it (#281)."""
    try:
        doc = json.load(open(store.plan_path))
    except (OSError, ValueError):
        return False
    return doc.get("status") == "pending approval" and doc.get("date") == day


def run_once(cloud, log=print, now=None, force=False):
    """One cloud run. Returns a dict summary (also saved to bot_runs)."""
    now = now or datetime.now()
    settings = cloud.settings()
    if not settings and not force:
        return {"ok": True, "skipped": True, "summary": "skipped: database not upgraded yet (run supabase_cloud_upgrade.sql)"}
    if settings.get("runner", "pc") != "cloud" and not force:
        return {"ok": True, "skipped": True, "summary": "skipped: the bots are set to run on the PC (Admin -> System)"}
    files = cloud.get_files()
    CS.write_files(files, ROOT)
    before = CS.fingerprint(files)
    meta = json.loads(files.get(META) or "{}")

    hook = AlertHook(cloud)
    RP.alert = hook                              # check()/execute() call RP.alert(...)
    paused_all = settings.get("trading_paused") is True
    if paused_all:
        open(STOP, "w").write("all trading paused from the app\n")
    elif os.path.exists(STOP):
        os.remove(STOP)

    lines, checks, trades, errors = [], 0, 0, []
    try:
        made = CS.sync_clients(cloud, None, lambda m: lines.append(m.strip()))
    except Exception as e:
        made = 0
        errors.append(f"client sync: {e}")
    try:
        for note in filter(None, (room_left(meta, now), data_problems(meta, now))):
            lines.append(note)
    except Exception as e:
        errors.append(f"room check: {e}")
    answers = []                                          # account changes: marked done once their files are saved (#255)
    try:
        cloud.poll(lambda m: lines.append(m.strip()), cloud_mode=True, later=answers)
    except Exception as e:
        errors.append(f"commands: {e}")
    settings = cloud.settings() or settings               # a command may have flipped the stop switch
    if settings.get("trading_paused") is True and not os.path.exists(STOP):
        open(STOP, "w").write("all trading paused from the app\n")
    elif settings.get("trading_paused") is not True and os.path.exists(STOP):
        os.remove(STOP)

    ran_any = False
    for name in names():
        try:
            profile = RP.load_profile(name)
            store = RP.Store(profile["name"])
            hook.current = (name, profile.get("client_user"))
            X.write_heartbeat(store.p("heartbeat.txt"), now)
            t0 = trades_count(store)
            ran = False
            if profile.get("robot"):                                      # robot testers live one day of their lives (#232)
                from portfolio_bot import robots as RB
                RB.live(name, store.dir, now.date(), CS.apply_command, lambda m: lines.append(m))
            if profile.get("test") and os.path.exists(store.plan_path):    # pretend clients answer by themselves
                answer = CS.test_client_answer(name, json.load(open(store.plan_path)), now)
                if answer and CS.apply_command(name, answer)[0]:
                    lines.append(f"{name}: {'approved' if answer == 'approve' else 'declined'} (pretend client)")
            if os.path.exists(store.plan_path) and RP.run_approved(profile, store):
                ran = True
            elif due(profile, store, now):
                RP.check(profile, store)
                ran = True
            else:                                                         # new money since the morning check (#281)
                new = deposit_due(profile, store, now)
                if new and B.nyse_open() and not plan_waiting(store, now.date().isoformat()):
                    lines.append(f"{name}: afternoon check for ${new:,.2f} of new money")
                    RP.check(profile, store, invest_only=new)
                    ran = True
            if ran:
                checks += 1
                ran_any = True
                trades += trades_count(store) - t0
        except Exception as e:
            errors.append(f"{name}: {e}")
            hook(f"Portfolio {name}: error", str(e)[:300])
            try:
                RP.Store(name).log(f"ERROR: {e}\n{traceback.format_exc()}")
            except Exception:
                pass
        finally:
            hook.current = None

    mailer = M.Mailer()
    if mailer.ready:
        try:
            emailed = send_emails(cloud, mailer, hook.sent, meta, now)
            if emailed:
                lines.append(f"{emailed} email(s) sent")
            bad = email_failures(meta, now, mailer)
            if bad:
                lines.append(bad)
        except Exception as e:
            errors.append(f"email: {e}")
        finally:
            mailer.close()
    if PUSH.ready():
        try:
            PUSH.FAILS.clear()
            pushed = PUSH.send_all(cloud, hook.sent, meta, now)
            if pushed:
                lines.append(f"{pushed} phone notification(s) sent")
            bad = push_failures(meta, now, pushed)
            if bad:
                lines.append(bad)
        except Exception as e:
            errors.append(f"notifications: {e}")

    try:
        n = reprice_plans()
        if n:
            lines.append(f"fresh prices for {n} account(s)")
    except Exception as e:
        errors.append(f"prices: {e}")
    try:
        from portfolio_bot import report_card as RC
        note = RC.monthly(cloud, meta, now, ping_owners)
        if note:
            lines.append(note)
    except Exception as e:
        errors.append(f"report card: {e}")
    try:
        note = app_problems(cloud)
        if note:
            lines.append(note)
    except Exception as e:
        errors.append(f"app problems: {e}")
    try:
        note = monthly_security(cloud, meta, now)
        if note:
            lines.append(note)
    except Exception as e:
        errors.append(f"security check: {e}")

    hours_since_push = (now - datetime.fromisoformat(meta["pushed"])).total_seconds() / 3600 if meta.get("pushed") else 99
    # while the market is open, refresh what clients see every run (about every 15 min) so values track live prices
    push_every = 0.2 if B.nyse_open() else 3
    if ran_any or made or hours_since_push >= push_every or lines:
        try:
            lines.append(cloud.push_snapshot())
            meta["pushed"] = now.isoformat(timespec="seconds")
        except Exception as e:
            errors.append(f"upload: {e}")
    try:
        cloud.heartbeat()
    except Exception:
        pass
    # publish the read-only site once a day after the morning checks (and whenever trades happened)
    publish = trades > 0 or (ran_any and meta.get("published") != now.date().isoformat())
    if publish:
        meta["published"] = now.date().isoformat()
    meta["last_run"] = now.isoformat(timespec="seconds")
    files_now = CS.local_files(names(), ROOT)
    files_now[META] = json.dumps(meta)
    saved = CS.changed(before, files_now)
    if saved:
        cloud.put_files(saved)                            # if this fails, the commands stay pending and the next run redoes them
    if answers:                                           # only now tell the app they're done (#255)
        try:
            cloud.mark_done(answers)
        except Exception as e:
            errors.append(f"commands: {e}")
    summary = (f"{checks} check(s), {trades} trade(s), {made} new client(s); "
               + "; ".join(l for l in lines if l)[:1500])
    return {"ok": not errors, "checks": checks, "trades": trades, "publish": publish,
            "summary": summary, "error": "\n".join(errors), "saved": len(saved)}


def month_summary(folder, month):
    snaps = X.read_csv(os.path.join(folder, "snapshots.csv"))
    before = [r for r in snaps if r["date"] < month + "-01"]
    inside = [r for r in snaps if r["date"].startswith(month)]
    if not inside:
        return None
    f = lambda v: float(v or 0)
    start, end = (before[-1] if before else inside[0]), inside[-1]
    # deposits since the starting check. In an account's first month that check is its first one, so money added after
    # day one counts as added, not as market gain (#306). The money that opened the account is in the starting value.
    added = f(end["deposits"]) - f(start["deposits"])
    trades = sum(1 for t in X.read_csv(os.path.join(folder, "trades.csv")) if t["time"].startswith(month))
    return {"start": f(start["equity"]), "added": added, "change": f(end["equity"]) - f(start["equity"]) - added,
            "end": f(end["equity"]), "trades": trades}


def send_emails(cloud, mailer, alerts, meta, now):
    """Client emails: alerts from this run (if their settings allow) and last month's statement (once)."""
    people = cloud.contacts()
    sent = 0
    # "Trades are waiting for your OK" that didn't go out last time: try again while that same plan is still waiting (#295)
    fresh = {a[0] for a in alerts if a[2] == "Plan ready"}
    again = [a for a in meta.pop("email_again", []) if a[0] not in fresh and still_waiting(RP.Store(a[0]))]
    for alert in list(alerts) + again:
        pid, lvl, title, body, client = alert
        who = people.get(client or "")
        if not who:
            continue
        e = M.alert_email(title, body, who["name"])
        if e and M.wants(who["settings"], e[3]):
            ok = mailer.send(who["email"], e[0], e[1], e[2])
            _log_email(cloud, mailer, client, who["email"], "alert", e[0], ok)
            sent += ok
            if not ok and title == "Plan ready":
                meta.setdefault("email_again", []).append(list(alert))
    last = (now.replace(day=1) - __import__("datetime").timedelta(days=1)).strftime("%Y-%m")
    label = datetime.strptime(last, "%Y-%m").strftime("%B %Y")
    done = meta.setdefault("statements", {})
    for name in names():
        if done.get(name) == last:
            continue
        try:
            prof = json.load(open(os.path.join(HERE, "profiles", name + ".json")))
        except (OSError, ValueError):
            continue
        who = people.get(prof.get("client_user") or "")
        folder = os.path.join(ROOT, "logs", "portfolio", name)
        summary = month_summary(folder, last) if who else None
        if not summary:
            continue
        page = X.monthly_statement(folder, last, "Ellesmont practice account")
        subject, html_body, text = M.statement_email(label, summary, who["name"])
        ok = mailer.send(who["email"], subject, html_body, text, [(f"Ellesmont-statement-{last}.html", page or "", "html")])
        _log_email(cloud, mailer, prof.get("client_user"), who["email"], "statement", subject, ok)
        if ok:
            done[name] = last
            meta.setdefault("statement_users", {})[name] = prof.get("client_user")
            sent += 1
    return sent


def _log_email(cloud, mailer, client, to, kind, subject, ok):
    try:
        if hasattr(cloud, "log_email"):
            cloud.log_email(client, to, kind, subject, ok, "" if ok else getattr(mailer, "last_error", ""))
    except Exception:
        pass        # the record is nice to have; never let it stop an email run


def build_only(cloud, out):
    files = cloud.get_files()
    CS.write_files(files, ROOT)
    return build_site(out)


def build_site(out):
    """The whole website for GitHub Pages: the client app (repo root) plus the read-only view/ folder."""
    repo = os.path.dirname(ROOT)
    if os.path.exists(out):
        shutil.rmtree(out)
    os.makedirs(out)
    def skip_notes(_directory, names):
        return [name for name in names if name.lower().endswith(".md")]

    for item in os.listdir(repo):
        # notes for people (README, CLAUDE.md, AGENTS.md...) mention secret names: never publish them
        if item in ("bot", ".github", ".git", "_site", "view") or item.startswith(".") or item.lower().endswith(".md"):
            continue
        src = os.path.join(repo, item)
        dest = os.path.join(out, item)
        if os.path.isdir(src):
            shutil.copytree(src, dest, ignore=skip_notes)
        else:
            shutil.copy(src, dest)
    open(os.path.join(out, ".nojekyll"), "w").close()
    cfg = CS._cfg()
    have = set(RP_profiles())
    profs = [p for p in (cfg.get("profiles") or []) if p in have]
    if profs:
        BS.build(os.path.join(out, "view"), profs)
    elif os.path.isdir(os.path.join(repo, "view")):        # no saved files yet: keep the last published view
        shutil.copytree(os.path.join(repo, "view"), os.path.join(out, "view"), ignore=skip_notes)
    for note in BS.harden(out):
        print("hardened:", note)
    print("app version:", BS.stamp_version(out))
    bad = BS.safe_to_publish(out)
    if bad:
        raise SystemExit(f"NOT publishing: safety check failed ({bad})")
    return out


def github_output(**kw):
    path = os.environ.get("GITHUB_OUTPUT")
    if path:
        with open(path, "a") as f:
            for k, v in kw.items():
                f.write(f"{k}={str(v).lower()}\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build-only", action="store_true")
    ap.add_argument("--site", default=os.path.join(os.path.dirname(ROOT), "_site"))
    ap.add_argument("--force", action="store_true", help="run even if the app says the PC is the runner")
    a = ap.parse_args()
    cloud = CS.Cloud()
    if a.build_only:                                      # app update: publish the site (with fresh numbers if connected)
        if cloud.ready:
            try:
                build_only(cloud, a.site)
            except Exception as e:
                print("couldn't load the bots' files, publishing the app with the last numbers:", e)
                build_site(a.site)
        else:
            build_site(a.site)
        print("site built")
        github_output(publish=True)
        return
    if not cloud.ready:                                   # not set up yet: say so, but don't fail (no error emails)
        print("Not connected yet: add the PORTFOLIO_SUPABASE_SECRET secret in GitHub (Settings -> Secrets and variables -> Actions).")
        github_output(publish=False)
        return
    run_id = None
    try:
        run_id = cloud.start_run("cloud")
        r = run_once(cloud, force=a.force)
    except Exception as e:
        cloud.finish_run(run_id, False, error=f"{e}\n{traceback.format_exc()}"[-3500:])
        print("RUN FAILED:", e)
        github_output(publish=False)
        sys.exit(1)
    cloud.finish_run(run_id, r["ok"], r.get("checks", 0), r.get("trades", 0), r["summary"], r.get("error", ""))
    print(r["summary"])
    if r.get("error"):
        print("problems:", r["error"])
    if r.get("publish"):
        build_site(a.site)
    github_output(publish=bool(r.get("publish")))
    # keep the schedule alive: GitHub turns schedules off in repos with no commits for 60 days
    meta_note = os.path.join(os.path.dirname(ROOT), "bot", "keepalive.txt")
    try:
        last = open(meta_note).read().strip() if os.path.exists(meta_note) else ""
        if not last or (date.today() - date.fromisoformat(last)).days >= 30:
            open(meta_note, "w").write(date.today().isoformat() + "\n")
            github_output(keepalive=True)
    except (ValueError, OSError):
        pass


if __name__ == "__main__":
    main()
