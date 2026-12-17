"""Robot testers (#232): 20 pretend clients with everyday money lives, so the bot gets tested every day without people.

They're test clients (named test_robot_*), so they stay staff-only, use practice money, get no emails or notifications,
and "Remove all test clients" removes them too. Each day each robot lives one day of its life, ONCE:
  - gets paid the way its job pays (weekly app work, daily tips, a salary, seasonal work, lumpy invoices, or nothing)
    and invests its share of that pay, like Payday Split's "invest" slice
  - sometimes needs money back (a car repair, a slow month); a retiree takes a monthly paycheck
  - some get nervous after a drop and pause the bot for a few days, then resume
  - answers "Ask me first" with its own habits (see HABITS; same rules as the 10 test clients)
Everything a robot does goes in its robot.csv, so the monthly report card (report_card.py) can grade the bot.
Same day + same robot = same choices (seeded), so a rerun of a bot run never doubles a payday."""
import hashlib
import json
import os
from datetime import date, datetime

PREFIX = "test_robot_"

# (key, label, practice $ to start, US %, World %, Bonds %, control, life, pay, invest share of pay)
#   life: gig = paid every Monday, amount swings; tips = paid most weekdays; salary = 1st and 15th, same amount;
#         seasonal = big months Apr-Sep, small the rest; invoices = 1-3 lumpy payments a month; retiree = no pay,
#         takes `pay` out on the 1st; none = never adds money
ROBOTS = [
    ("rideshare_driver", "Rideshare driver", 2000, 60, 30, 10, "approve", "gig", 900, 0.10),
    ("delivery_parttime", "Delivery, part-time", 500, 60, 30, 10, "auto", "gig", 350, 0.05),
    ("server_tips", "Restaurant server (tips)", 1500, 57, 28, 15, "approve", "tips", 140, 0.10),
    ("bartender", "Bartender (tips)", 3000, 54, 26, 20, "auto", "tips", 180, 0.15),
    ("electrician_apprentice", "Electrician apprentice", 4000, 60, 30, 10, "auto", "salary", 1700, 0.08),
    ("nurse_shifts", "Nurse, extra shifts", 25000, 50, 25, 25, "approve", "salary", 2600, 0.12),
    ("landscaper", "Landscaper (busy summers)", 8000, 47, 23, 30, "approve", "seasonal", 3500, 0.15),
    ("roofer", "Roofer (seasonal)", 12000, 54, 26, 20, "suggest", "seasonal", 4500, 0.10),
    ("freelance_designer", "Freelance designer", 15000, 57, 28, 15, "approve", "invoices", 2800, 0.15),
    ("contractor_1099", "Contractor (1099)", 40000, 50, 25, 25, "auto", "invoices", 6000, 0.10),
    ("barber", "Barber (cash and tips)", 6000, 54, 26, 20, "approve", "tips", 220, 0.10),
    ("musician", "Musician (lumpy gigs)", 1000, 40, 20, 40, "approve", "invoices", 1200, 0.05),
    ("teacher_summer", "Teacher (no summer pay)", 30000, 50, 25, 25, "auto", "salary", 2300, 0.10),
    ("nervous_newbie", "Nervous first-timer", 1000, 27, 13, 60, "approve", "salary", 1500, 0.05),
    ("panic_seller", "Gets nervous in drops", 50000, 47, 23, 30, "approve", "salary", 3000, 0.10),
    ("big_saver", "Big saver", 120000, 60, 30, 10, "auto", "salary", 5000, 0.30),
    ("retiree_paycheck", "Retiree taking $2,000 a month", 400000, 40, 20, 40, "approve", "retiree", 2000, 0.0),
    ("windfall", "Inherited money, adds nothing", 250000, 40, 20, 40, "suggest", "none", 0, 0.0),
    ("tiny_account", "Starting with $50", 50, 60, 30, 10, "auto", "gig", 120, 0.10),
    ("never_answers", "Busy, rarely answers", 20000, 54, 26, 20, "approve", "salary", 2000, 0.10),
]

# "Ask me first" habits: (chance to approve, chance to decline); the rest never answer that day
HABITS = {
    "rideshare_driver": (0.80, 0.10), "server_tips": (0.85, 0.05), "nurse_shifts": (0.90, 0.05),
    "landscaper": (0.75, 0.10), "freelance_designer": (0.85, 0.10), "barber": (0.80, 0.10),
    "musician": (0.60, 0.20), "nervous_newbie": (0.50, 0.35), "panic_seller": (0.55, 0.30),
    "retiree_paycheck": (0.85, 0.10), "never_answers": (0.20, 0.05),
}
NERVOUS = {"panic_seller": 0.6, "nervous_newbie": 0.3, "musician": 0.15}   # chance to pause after a 7%+ drop
EMERGENCY_CHANCE = 0.04                                                      # a surprise bill on any given payday


def is_robot(name):
    return str(name).startswith(PREFIX)


def _roll(name, day, what):
    """A number 0..1 that's the same for the same robot, day and question."""
    h = hashlib.sha256(f"{name}|{day}|{what}".encode()).hexdigest()[:8]
    return int(h, 16) / 0xFFFFFFFF


def _key(name):
    return name[len(PREFIX):]


def spec(name):
    return next((r for r in ROBOTS if r[0] == _key(name)), None)


def pay_today(name, day):
    """What this robot gets paid today (0 if nothing). Weekends count for tips and gigs like real life."""
    r = spec(name)
    if not r:
        return 0.0
    life, pay = r[7], r[8]
    x = _roll(name, day.isoformat(), "pay")
    if life == "gig":
        return round(pay * (0.4 + 1.2 * x), 2) if day.weekday() == 0 else 0.0
    if life == "tips":
        return round(pay * (0.3 + 1.4 * x), 2) if _roll(name, day.isoformat(), "works") < 0.7 else 0.0
    if life == "salary":
        if _key(name) == "teacher_summer" and day.month in (7, 8):
            return 0.0
        return float(pay) if day.day in (1, 15) else 0.0
    if life == "seasonal":
        busy = 4 <= day.month <= 9
        return round(pay * (busy and (0.7 + 0.6 * x) or (0.1 + 0.2 * x)), 2) if day.day in (5, 20) else 0.0
    if life == "invoices":
        return round(pay * (0.3 + 1.2 * x), 2) if _roll(name, day.isoformat(), "invoice") < 2 / 30 else 0.0
    return 0.0


def plan_today(name, day, drop=0.0):
    """Everything this robot wants to do today, as a list of (action, value, why). drop = how far its account is
    below its own high (0.10 = 10%), for the nervous ones."""
    r = spec(name)
    if not r:
        return []
    key, life, pay, share = r[0], r[7], r[8], r[9]
    out = []
    got = pay_today(name, day)
    if got and share:
        out.append(("add_cash", round(got * share, 2), f"paid ${got:,.2f}, invests {share:.0%}"))
    if got and _roll(name, day.isoformat(), "emergency") < EMERGENCY_CHANCE:
        out.append(("add_cash", -round(min(1500.0, max(200.0, got)), 2), "surprise bill: needs money back"))
    if life == "retiree" and day.day == 1:
        out.append(("add_cash", -float(pay), "monthly retirement paycheck"))
    if key in NERVOUS and drop >= 0.07 and _roll(name, day.isoformat(), "nervous") < NERVOUS[key]:
        out.append(("pause", None, f"nervous: account is {drop:.0%} below its high"))
    return out


def drop_from_high(store_dir):
    """How far the account is below its highest value so far, from snapshots.csv (0 if not enough history)."""
    import csv
    p = os.path.join(store_dir, "snapshots.csv")
    try:
        vals = [float(r["equity"]) for r in csv.DictReader(open(p, encoding="utf-8")) if r.get("equity")]
    except (OSError, ValueError, KeyError):
        return 0.0
    if len(vals) < 2 or max(vals) <= 0:
        return 0.0
    return max(0.0, 1 - vals[-1] / max(vals))


def live(name, store_dir, today, apply, log=lambda m: None):
    """Live one day of this robot's life, once. apply(name, action, value) -> (ok, message), the same function the
    app's commands use. Writes robot.csv. Returns how many things it did."""
    if not is_robot(name):
        return 0
    mark = os.path.join(store_dir, "robot.json")
    try:
        seen = json.load(open(mark)).get("day")
    except (OSError, ValueError):
        seen = None
    day = today.isoformat()
    if seen == day:
        return 0
    os.makedirs(store_dir, exist_ok=True)
    resume_on = None
    try:
        resume_on = json.load(open(mark)).get("resume_on")
    except (OSError, ValueError):
        pass
    acts = plan_today(name, today, drop_from_high(store_dir))
    if resume_on and day >= resume_on:
        acts.insert(0, ("resume", None, "calmer now: resumes the bot"))
        resume_on = None
    done = 0
    path = os.path.join(store_dir, "robot.csv")
    new = not os.path.exists(path)
    with open(path, "a", encoding="utf-8", newline="") as f:
        if new:
            f.write("date,action,amount,why,ok,result\n")
        for action, value, why in acts:
            ok, msg = apply(name, action, value)
            if action == "pause" and ok:
                resume_on = date.fromordinal(today.toordinal() + 5).isoformat()
            amt = "" if value is None else f"{value:.2f}"
            clean = lambda s: str(s).replace(",", ";").replace("\n", " ")
            f.write(f"{day},{action},{amt},{clean(why)},{'yes' if ok else 'no'},{clean(msg)}\n")
            log(f"{name}: {why} -> {msg}")
            done += 1
    json.dump({"day": day, "resume_on": resume_on}, open(mark, "w"))
    return done


def make(profiles_dir, template_path, save, have):
    """Create the robots that don't exist yet. save(name, profile) writes a profile. Returns how many were made."""
    made = 0
    for key, label, cash, us, world, bonds, ctl, life, pay, share in ROBOTS:
        name = PREFIX + key
        if name in have:
            continue
        p = json.load(open(template_path))
        for k in ("glide", "_help_glide", "accounts", "_tuned", "_help"):
            p.pop(k, None)
        p.update({"name": name, "enabled": True, "mode": "sim", "test": True, "robot": True,
                  "client_label": "Robot: " + label, "sim_start_cash": float(cash), "created": date.today().isoformat(),
                  "control": ctl, "approval": ctl == "approve", "paused": False, "account_type": "taxable"})
        for c, t in (("US stocks", us), ("World stocks", world), ("Bonds", bonds)):
            p["classes"][c]["target"] = t
        p["transition"] = dict(p.get("transition") or {}, enabled=False)
        p["paycheck"] = dict(p.get("paycheck") or {}, enabled=False, amount=0)
        save(name, p)
        made += 1
    return made


def names(all_names):
    return [n for n in all_names if is_robot(n)]


def now_la():
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("America/Los_Angeles"))
