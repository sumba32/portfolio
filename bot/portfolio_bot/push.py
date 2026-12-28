"""Phone notifications (web push), as docs/NOTIFICATIONS.md describes.

Rules: only saving and plan news, no dollar amounts (they show on lock screens), at most one per kind per client per
day, and each client's own on/off settings. The private sending key lives only in the GitHub secret
PORTFOLIO_PUSH_PRIVATE_KEY; without it nothing is sent.
"""
import json
import os
from datetime import datetime

SUBJECT = "mailto:hello@ellesmont.com"   # push services may use this to reach us about problems
TTL = 12 * 3600                                # an old "waiting for your OK" shouldn't arrive days later

# bot alert title -> (client setting, title, body, app screen, tag)
ALERTS = {
    "Plan ready": ("pushApprove", "Trades are waiting for your OK", "Your bot made a plan. Tap to review it.", "#approve", "approve"),
    "Traded": ("pushTraded", "Your bot made trades", "Tap to see what changed and why.", "#activity", "traded"),
}
FIRST_TRADES = ("pushMilestones", "Your practice account is invested", "Your bot placed its first trades on your plan.", "#activity", "milestone")
CHECKIN = ("pushMilestones", "Time for your yearly check-in", "Has anything changed? It takes a minute.", "#home", "milestone")
TEST = (None, "Ellesmont test", "Phone notifications are working.", "#home", "test")
TAX = ("pushTax", "Estimated tax due {d}", "You set money aside for it with Payday Split. Tap to see your total.", "#payday", "tax")

# IRS estimated tax periods (irs.gov "Estimated tax" FAQ, checked Dec 15, 2026): (from month, day), (to month, day),
# due (+years, month, day). A due date on a weekend moves to the next weekday. Same rules as taxDue() in index.html.
PAY_PERIODS = [((1, 1), (3, 31), (0, 4, 15)), ((4, 1), (5, 31), (0, 6, 15)), ((6, 1), (8, 31), (0, 9, 15)),
               ((9, 1), (12, 31), (1, 1, 15))]


def _holidays(yr):
    """The two legal holidays that can move these dates: Martin Luther King Jr. Day (3rd Monday of January) and DC
    Emancipation Day (April 16; Friday the 15th when the 16th is a Saturday, Monday the 17th when it's a Sunday)."""
    from datetime import date, timedelta
    jan1 = date(yr, 1, 1)
    mlk = jan1 + timedelta(days=(0 - jan1.weekday()) % 7 + 14)
    em = date(yr, 4, 16)
    em += timedelta(days={5: -1, 6: 1}.get(em.weekday(), 0))
    return {mlk, em}


def tax_due(on):
    """The next estimated tax payment on or after `on` (a date): (due, period start, period end) as dates.
    A due date on a weekend or one of those holidays moves to the next business day (IRS)."""
    from datetime import date, timedelta
    out = []
    for yr in (on.year - 1, on.year):
        for (fm, fd), (tm, td), (dy, dm, dd) in PAY_PERIODS:
            due = date(yr + dy, dm, dd)
            while due.weekday() >= 5 or due in _holidays(due.year):
                due += timedelta(days=1)
            out.append((due, date(yr, fm, fd), date(yr, tm, td)))
    return next(p for p in out if p[0] >= on)


def tax_set_aside(payday, due, start, end):
    """Dollars this client set aside in Payday Split for one due date. Once they marked it paid, only what they set aside
    after that (#246): the app keeps what was set aside when they tapped "I've paid this one" in paidAmt. A date marked
    paid before the app kept that amount counts as fully paid. Same rule as paySums in index.html."""
    if not isinstance(payday, dict):
        return 0.0
    total = 0.0
    for e in payday.get("log") or []:
        try:
            if start.isoformat() <= str(e.get("d", "")) <= end.isoformat():
                total += max(0.0, float(e.get("tax") or 0))
        except (TypeError, ValueError, AttributeError):
            continue
    if (payday.get("paid") or {}).get(due.isoformat()):
        try:
            covered = float((payday.get("paidAmt") or {}).get(due.isoformat()))
        except (TypeError, ValueError):
            return 0.0
        return max(0.0, round(total - covered, 2))
    return total


def key():
    return os.environ.get("PORTFOLIO_PUSH_PRIVATE_KEY", "").strip()


def _lib():
    try:
        from pywebpush import webpush, WebPushException
        return webpush, WebPushException
    except Exception:
        return None


def ready():
    return bool(key()) and _lib() is not None


def send_one(dev, msg):
    """One device. Returns 'ok', 'gone' (the phone unsubscribed: remove it) or 'error: ...'."""
    lib = _lib()
    if not lib or not key():
        return "error: sending key not set"
    webpush, WPE = lib
    try:
        webpush(subscription_info={"endpoint": dev["endpoint"], "keys": {"p256dh": dev["p256dh"], "auth": dev["auth"]}},
                data=json.dumps(msg), vapid_private_key=key(), vapid_claims={"sub": SUBJECT}, ttl=TTL)
        return "ok"
    except WPE as e:
        code = getattr(getattr(e, "response", None), "status_code", None)
        return "gone" if code in (404, 410) else f"error: {code or str(e)[:80]}"
    except Exception as e:
        return f"error: {str(e)[:80]}"


FAILS = []   # this run's failed sends (not phones that unsubscribed): cloud_run reports them to the owners


def message(kind, **fill):
    _, title, body, url, tag = kind
    if fill:                                   # only our own templates have blanks; owners' words are sent as written
        title, body = title.format(**fill), body.format(**fill)
    return {"title": title, "body": body, "url": url, "tag": tag}


def to_client(cloud, uid, settings, kind, meta=None, today=None, sender=send_one, **fill):
    """Send one kind to every device of one client, if their settings allow and it wasn't sent today. -> devices reached."""
    setting = kind[0]
    devs = [d for d in (settings or {}).get("pushDevices") or [] if d.get("endpoint") and d.get("p256dh") and d.get("auth")]
    if not devs or (setting and (settings or {}).get(setting) is False):
        return 0
    day = (today or datetime.now()).strftime("%Y-%m-%d")
    seen = None
    if meta is not None:
        seen = meta.setdefault("push_sent", {}).setdefault(uid, {})
        if seen.get(kind[4]) == day and kind[4] != "test":
            return 0                                  # at most one per kind per day
    msg, sent, gone = message(kind, **fill), 0, []
    for d in devs:
        r = sender(d, msg)
        if r == "ok":
            sent += 1
        elif r == "gone":
            gone.append(d["endpoint"])
        else:
            FAILS.append(r)                           # anything else is our problem (key, network): the run reports it
    if gone and hasattr(cloud, "drop_push_devices"):
        try:
            cloud.drop_push_devices(uid, gone)
        except Exception:
            pass
    if sent and seen is not None:
        seen[kind[4]] = day
    return sent


def send_all(cloud, alerts, meta, now, sender=send_one):
    """This run's notifications: alerts (trades waiting, trades placed, first trades), statements, yearly check-ins."""
    people = cloud.contacts()
    sent = 0
    first = meta.setdefault("push_first", {})
    for _pid, _lvl, title, _body, client in alerts:
        who = people.get(client or "")
        if not who or title not in ALERTS:
            continue
        if title == "Traded" and not first.get(client):
            n = to_client(cloud, client, who["settings"], FIRST_TRADES, meta, now, sender)
            if n or (who["settings"] or {}).get("pushMilestones") is False:
                first[client] = now.strftime("%Y-%m-%d")
            sent += n
            continue
        sent += to_client(cloud, client, who["settings"], ALERTS[title], meta, now, sender)
    # the monthly statement, once it has been emailed (send_emails marks meta["statements"])
    last = (now.replace(day=1) - __import__("datetime").timedelta(days=1))
    pushed = meta.setdefault("push_statements", {})
    for name, month in (meta.get("statements") or {}).items():
        uid = (meta.get("statement_users") or {}).get(name)
        if month != last.strftime("%Y-%m") or pushed.get(name) == month or not uid or uid not in people:
            continue
        sent += to_client(cloud, uid, people[uid]["settings"], ("pushStatement", "Your {m} statement is ready",
                          "Your account record for {m} is in Documents.", "#documents", "statement"), meta, now, sender, m=last.strftime("%B"))
        pushed[name] = month
    # yearly check-in: once, a year after they made the plan or last checked it (automatic age changes don't count, #505)
    asked = meta.setdefault("push_checkin", {})
    for uid, who in people.items():
        last_check = who.get("checkin") or who.get("plan_made")
        if not last_check or asked.get(uid) == last_check:
            continue
        try:
            days = (now.date() - datetime.fromisoformat(str(last_check)[:10]).date()).days
        except ValueError:
            continue
        if days >= 365:
            sent += to_client(cloud, uid, who["settings"], CHECKIN, meta, now, sender)
            asked[uid] = last_check
    # estimated tax: a week before each due date, to clients who set money aside for it in Payday Split
    due, start, end = tax_due(now.date())
    if (due - now.date()).days <= 7:
        told = meta.setdefault("push_tax", {})
        for uid, who in people.items():
            if told.get(uid) == due.isoformat() or tax_set_aside((who.get("settings") or {}).get("payday"), due, start, end) <= 0:
                continue
            n = to_client(cloud, uid, who["settings"], TAX, meta, now, sender, d=f"{due:%b} {due.day}")
            if n:
                told[uid] = due.isoformat()
            sent += n
    return sent


def send_test(cloud, uid, sender=None):
    sender = sender or send_one
    """Admin -> Send a test notification to my phone. -> plain-words result for the command log."""
    if not key():
        return False, "the sending key isn't set: add the PORTFOLIO_PUSH_PRIVATE_KEY secret in GitHub"
    if not _lib():
        return False, "the pywebpush package is missing on the bot"
    who = cloud.contacts().get(uid or "")
    devs = (who or {}).get("settings", {}).get("pushDevices") or []
    if not devs:
        return False, "no phone connected: turn on notifications in Settings on your phone first"
    msg, results, gone = message(TEST), [], []
    for d in devs:
        r = sender(d, msg)
        name = d.get("device") or "a device"
        if r == "ok":
            results.append(f"{name}: sent")
        elif r == "gone":
            gone.append(d["endpoint"])
            results.append(f"{name}: no longer connected (removed; turn notifications on again on that device)")
        else:
            FAILS.append(r)
            results.append(f"{name}: failed ({r.replace('error: ', '')})")
    if gone and hasattr(cloud, "drop_push_devices"):
        try:
            cloud.drop_push_devices(uid, gone)
        except Exception:
            pass
    ok = any(r.endswith(": sent") for r in results)
    return ok, "; ".join(results)


def check_news(title, body):
    """Owners' message to every client: short, and nothing that would read as money or advice on a lock screen."""
    import re
    title, body = (title or "").strip(), (body or "").strip()
    if not title or not body:
        return "a title and a message are both needed"
    if len(title) > 40 or len(body) > 140:
        return "too long (title up to 40 characters, message up to 140)"
    if re.search(r"[$€£]|\d\s*%", title + body):
        return "no dollar amounts or percentages: notifications show on lock screens"
    return ""


def send_news(cloud, title, body, sender=send_one):
    """Admin -> Message every client. Only clients who have notifications on and haven't switched news off."""
    if not key() or not _lib():
        return False, "phone notifications aren't set up (sending key missing)"
    bad = check_news(title, body)
    if bad:
        return False, bad
    kind = ("pushNews", title.strip(), body.strip(), "#home", "news")
    people, reached, clients = cloud.contacts(), 0, 0
    for uid, who in people.items():
        n = to_client(cloud, uid, who.get("settings") or {}, kind, sender=sender)
        reached += n
        clients += 1 if n else 0
    return True, f"sent to {clients} client(s) on {reached} device(s)"
