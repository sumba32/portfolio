"""Emails to clients, sent from our own domain through Resend, or from the business Gmail (free: about 500 a day).

Needs two GitHub secrets, and works out which service to use from them:
- Resend: PORTFOLIO_SMTP_USER = the address to send from (like hello@ellesmont.com, on a domain verified in Resend) and
  PORTFOLIO_SMTP_PASSWORD = a Resend API key (starts with "re_"). Free: 100 a day, 3,000 a month.
- Gmail: the Gmail address and its 16-character app password.
Without them nothing is sent and the bots work as before.

Sends: trades waiting for approval, trade confirmations, the Monday summary (each one only if the client left that
setting on), and the monthly statement (always: clients should get a record of their account)."""
import html
import os
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr, make_msgid, formatdate

BRAND = "Ellesmont"
APP_URL = "https://sumba32.github.io/portfolio/"
FOOT = ("Practice account: pretend money with real prices. Nothing real is bought or sold. "
        "Ellesmont is not yet registered as an investment adviser. "
        "Unsure about this email? Open Ellesmont yourself and look for ‘Is this really us?’ in Help.")


class Mailer:
    def __init__(self, user=None, password=None, host=None, port=465, smtp=None):
        self.user = (user or os.environ.get("PORTFOLIO_SMTP_USER") or "").strip()
        self.password = (password or os.environ.get("PORTFOLIO_SMTP_PASSWORD") or "").replace(" ", "").strip()
        resend = self.password.startswith("re_")
        self.host, self.port = host or ("smtp.resend.com" if resend else "smtp.gmail.com"), port
        self.login = "resend" if resend else self.user      # Resend's user name is this word for everyone
        self.fails = []                                     # why emails failed this run, for the owners' ping (#295)
        self._smtp_factory = smtp
        self._conn = None
        self.sent = 0
        self.last_error = ""

    @property
    def ready(self):
        return bool(self.user and self.password)

    def _open(self):
        if self._conn is None:
            if self._smtp_factory:
                self._conn = self._smtp_factory()
            else:
                self._conn = smtplib.SMTP_SSL(self.host, self.port, context=ssl.create_default_context(), timeout=30)
                self._conn.login(self.login, self.password)
        return self._conn

    def send(self, to, subject, body_html, body_text, attachments=()):
        if not self.ready or not to or "@" not in to:
            return False
        m = EmailMessage()
        m["From"] = formataddr((BRAND, self.user))
        m["To"] = to
        m["Subject"] = subject
        m["Reply-To"] = self.user
        m["Date"] = formatdate(localtime=True)
        # a Message-ID from the real sending domain; a made-up domain is a spam signal
        m["Message-ID"] = make_msgid(domain=self.user.split("@")[-1])
        m.set_content(body_text)
        m.add_alternative(body_html, subtype="html")
        for fname, content, sub in attachments:
            m.add_attachment(content.encode("utf-8"), maintype="text", subtype=sub, filename=fname)
        try:
            self._open().send_message(m)
            self.sent += 1
            self.last_error = ""
            return True
        except Exception as ex:
            self.last_error = str(ex)[:300]      # kept for Admin -> Emails (never includes the password)
            self.fails.append(self.last_error)
            self.close()
            return False

    def close(self):
        if self._conn is not None:
            try:
                self._conn.quit()
            except Exception:
                pass
            self._conn = None


def wrap(title, inner_html, button=None):
    """The branded email around any message (responsive, with a dark fallback)."""
    btn = (f'<tr><td style="padding:6px 28px 22px"><a href="{html.escape(button[1])}" style="display:inline-block;background:#f0c36b;'
           f'color:#0a1838;text-decoration:none;font-weight:600;padding:12px 20px;border-radius:10px">{html.escape(button[0])}</a></td></tr>') if button else ""
    return f"""<!doctype html><html lang="en"><head><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark"><style>
@media(max-width:480px){{.letter>tbody>tr>td{{padding-left:16px!important;padding-right:16px!important}}.letter a{{display:block!important;text-align:center}}}}
@media(prefers-color-scheme:light){{.sea{{background:#f6f8fd!important}}.letter{{background:white!important;border-color:#dbe3f3!important}}.letter td{{color:#0a1838!important}}.letter .brand{{color:#174fb0!important}}.letter .gain{{color:#0f6b42!important}}.letter .loss{{color:#ad3434!important}}.letter .foot{{color:#4d5b7a!important}}}}
</style></head><body style="margin:0;background:#050b1c;font-family:Segoe UI,Helvetica,Arial,sans-serif">
<table role="presentation" class="sea" width="100%" cellpadding="0" cellspacing="0" style="background:#050b1c;padding:28px 12px"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" class="letter" style="table-layout:fixed;overflow-wrap:anywhere;word-break:break-word;max-width:560px;background:#0c1630;border:1px solid #22315a;border-radius:14px">
<tr><td class="brand" style="border-top:5px solid #f0c36b;border-radius:14px 14px 0 0;padding:24px 28px 6px;color:#f0c36b;font-size:17px;font-weight:600">{BRAND}</td></tr>
<tr><td style="padding:8px 28px 4px;color:#f8f4e8;font-size:24px;line-height:1.22;font-weight:600">{html.escape(title)}</td></tr>
<tr><td style="padding:6px 28px 14px;color:#d5dcf0;font-size:16px;line-height:1.55">{inner_html}</td></tr>
{btn}<tr><td class="foot" style="border-top:1px solid #3a4c80;padding:18px 28px 24px;color:#aebbd8;font-size:13px;line-height:1.5">{FOOT}<br>Change which emails you get in the app: Settings.</td></tr>
</table></td></tr></table></body></html>"""


def lines_html(text):
    return "<br>".join(html.escape(l) for l in (text or "").splitlines() if l.strip())


ALERT_EMAILS = {   # alert title -> (setting, subject, intro, button); the weekly email is opt-in (setting weeklyEmail)
    "Plan ready": ("tradeAlerts", "Trades are waiting for your OK", "Your bot made a plan and is waiting for you to approve it.", "Review the trades"),
    "Traded": ("tradeAlerts", "Your bot made trades", "Your bot just placed these trades in your practice account:", "See your account"),
    "Weekly summary": ("weeklyEmail", "Your weekly summary", "Here's how your practice account did this week:", "Open Ellesmont"),
}


def alert_email(title, body, name=""):
    """(subject, html, text, setting) for a bot alert worth emailing, or None."""
    spec = ALERT_EMAILS.get(title)
    if not spec:
        return None
    setting, subject, intro, button = spec
    hi = f"Hi {html.escape(name.split()[0])}," if name.strip() else "Hi,"
    link = APP_URL + ("#approve" if title == "Plan ready" else "#home")
    inner = f"{hi}<br><br>{html.escape(intro)}<br><br>{lines_html(body)}"
    text = f"{hi}\n\n{intro}\n\n{body}\n\n{button}: {link}\n\n{FOOT}"
    return subject, wrap(subject, inner, (button, link)), text, setting


def wants(settings, setting):
    """Trade emails are on unless turned off; the weekly email is off unless turned on."""
    return settings.get(setting) is True if setting == "weeklyEmail" else settings.get(setting, True) is not False


def statement_email(month_label, summary, name=""):
    """summary: dict with start, added, change, end (dollars) and trades (count). The full statement goes as an attachment."""
    hi = f"Hi {html.escape(name.split()[0])}," if name.strip() else "Hi,"
    subject = f"Your {month_label} statement"
    money = lambda x: ("−$" if x < 0 else "$") + f"{abs(x):,.2f}"
    cells = [("Starting value", summary["start"]), ("Added or taken out", summary["added"]),
             ("Market gain or loss", summary["change"]), ("Ending value", summary["end"])]
    table = "".join(f'<tr><td style="padding:6px 0;color:#aebbd8">{a}</td><td class="{"gain" if a.startswith("Market") and b >= 0 else "loss" if a.startswith("Market") else ""}" style="padding:6px 0;text-align:right;font-family:Consolas,monospace;'
                    f'color:{"#3DDC97" if a.startswith("Market") and b >= 0 else "#ffa095" if a.startswith("Market") else "#f8f4e8"}">{money(b)}</td></tr>' for a, b in cells)
    inner = (f"{hi}<br><br>Here's your practice account for {html.escape(month_label)}:"
             f'<table role="presentation" width="100%" style="margin:12px 0;border-collapse:collapse">{table}</table>'
             f"{summary.get('trades', 0)} trade(s) this month. The full statement, with every trade, is attached: open it to view, print or save as PDF.")
    text = (f"{hi}\n\nYour practice account for {month_label}:\n" + "\n".join(f"{a}: {money(b)}" for a, b in cells)
            + f"\n{summary.get('trades', 0)} trade(s). Full statement attached.\n\n{FOOT}")
    return subject, wrap(subject, inner, ("Open Ellesmont", APP_URL + "#documents")), text
