"""Where the money lives. Three kinds, all with the same 5 methods:

  SimBroker     -- a pretend account saved in a file, priced with real closing prices (no keys needed).
  AlpacaBroker  -- an Alpaca PAPER account. Uses its OWN keys (PORTFOLIO_ALPACA_KEY_ID /
                   PORTFOLIO_ALPACA_SECRET_KEY), separate from the day-trading bot's account.
                   Real-money Alpaca is deliberately NOT supported here.
  ShadowBroker  -- read-only: holdings typed into a CSV (e.g. Dad's brokerage export). It can only
                   suggest; place_order always refuses.
"""
import csv
import json
import os
import time
from datetime import date, datetime

import requests

PAPER_URL = "https://paper-api.alpaca.markets"
DATA_URL = "https://data.alpaca.markets"


def closing_prices(symbols):
    """Latest daily closes from Yahoo (sim + shadow modes). Returns ({sym: price}, {sym: previous close}).
    If Yahoo misses some (it sometimes blocks cloud servers), it tries once more, then Alpaca's free data feed
    when Alpaca keys are available. Anything still missing is left out, and the bot won't trade that day."""
    syms = sorted(set(symbols))
    out, prev = {}, {}
    for attempt in range(2):
        try:
            _yahoo_closes([s for s in syms if s not in out], out, prev)
        except Exception:
            pass
        if all(s in out for s in syms):
            return out, prev
        time.sleep(3)
    _alpaca_fill([s for s in syms if s not in out], out, prev, live=False)
    return out, prev


# threads=False: with threads on, yfinance's little price cache sometimes says "database is locked" and drops a symbol.
def _yahoo_closes(syms, out, prev):
    if not syms:
        return
    import yfinance as yf
    d = yf.download(syms, period="10d", auto_adjust=False, progress=False, threads=False)["Close"]
    if hasattr(d, "columns"):
        d = d.dropna(how="all")
    for s in syms:
        try:
            col = (d[s] if len(syms) > 1 else d).dropna()
        except KeyError:
            continue
        if len(col):
            out[s] = float(col.iloc[-1])
        if len(col) > 1:
            prev[s] = float(col.iloc[-2])


def _alpaca_fill(syms, out, prev, live):
    """Backup prices from Alpaca's free market data (IEX feed). Needs PORTFOLIO_ALPACA_KEY_ID/SECRET_KEY."""
    kid, sec = os.environ.get("PORTFOLIO_ALPACA_KEY_ID"), os.environ.get("PORTFOLIO_ALPACA_SECRET_KEY")
    syms = [s for s in syms if not (len(s) == 5 and s.endswith("X"))]   # no mutual funds there
    if not (kid and sec and syms):
        return
    try:
        r = requests.get(DATA_URL + "/v2/stocks/snapshots", params={"symbols": ",".join(syms), "feed": "iex"},
                         headers={"APCA-API-KEY-ID": kid, "APCA-API-SECRET-KEY": sec}, timeout=20)
        r.raise_for_status()
        for s, snap in (r.json() or {}).items():
            day, pday, trade = snap.get("dailyBar") or {}, snap.get("prevDailyBar") or {}, snap.get("latestTrade") or {}
            px = (trade.get("p") if live else None) or day.get("c") or trade.get("p")
            if px:
                out[s] = float(px)
            if pday.get("c"):
                prev.setdefault(s, float(pday["c"]))
    except Exception:
        pass


# ---- real US market hours, so practice trades only when Dad's real broker could fill them
NYSE_HOLIDAYS = {  # full-day closures (NYSE published schedule)
    "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03",
    "2026-09-07", "2026-11-26", "2026-12-25",
    "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05",
    "2027-09-06", "2027-11-25", "2027-12-24",
}
NYSE_EARLY_CLOSE = {"2026-11-27", "2026-12-24", "2027-11-26"}   # 1:00 pm New York


def nyse_open(now=None):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    ny = (now or datetime.now(ZoneInfo("America/New_York"))).astimezone(ZoneInfo("America/New_York"))
    day = ny.date().isoformat()
    if ny.weekday() >= 5 or day in NYSE_HOLIDAYS:
        return False
    hm = ny.hour * 60 + ny.minute
    close = 13 * 60 if day in NYSE_EARLY_CLOSE else 16 * 60
    return 9 * 60 + 30 <= hm < close


def live_prices(symbols):
    """Prices as of right now: last 1-minute trade while the market is open, else the last close.
    Returns ({sym: price}, {sym: previous close}) like closing_prices."""
    if not nyse_open():
        return closing_prices(symbols)
    import yfinance as yf
    from datetime import datetime
    from zoneinfo import ZoneInfo
    today = datetime.now(ZoneInfo("America/New_York")).date()
    syms = sorted(set(symbols))
    out, prev = {}, {}
    try:
        daily = yf.download(syms, period="10d", auto_adjust=False, progress=False, threads=False)["Close"]
        for s in syms:
            try:
                col = (daily[s] if len(syms) > 1 else daily).dropna()
            except KeyError:
                continue
            col = col[[ts.date() < today for ts in col.index]]      # yesterday's close = the jump-check base
            if len(col):
                prev[s] = out[s] = float(col.iloc[-1])
    except Exception:
        pass
    intraday = [s for s in syms if not (len(s) == 5 and s.endswith("X"))]   # mutual funds price once a day only
    try:
        d = yf.download(intraday, period="1d", interval="1m", auto_adjust=False, progress=False, threads=False)["Close"] if intraday else None
        for s in (intraday if d is not None else []):
            col = (d[s] if len(intraday) > 1 else d).dropna()
            if len(col):
                out[s] = float(col.iloc[-1])
    except Exception:
        pass                                    # fall back to yesterday's close; the price-jump check still guards
    missing = [s for s in syms if s not in out]
    if missing:
        _alpaca_fill(missing, out, prev, live=True)
    return out, prev


class SimBroker:
    kind = "sim"

    def __init__(self, path, start_cash=10_000.0, slippage_pct=0.05):
        self.path = path
        self.slip = slippage_pct / 100            # real orders pay the bid/ask spread; sim charges this much
        if os.path.exists(path):
            self.acct = json.load(open(path))
        else:
            self.acct = {"cash": start_cash, "positions": {}}
            self._save()

    def _save(self):
        json.dump(self.acct, open(self.path, "w"), indent=1)

    def market_open(self):
        return nyse_open()   # like a real broker: market orders only fill during regular hours

    def prices(self, symbols):
        return live_prices(symbols)

    def account(self):
        return self.acct["cash"], {s: q for s, q in self.acct["positions"].items() if q > 1e-9}

    def add_cash(self, dollars):
        self.acct["cash"] += dollars
        self._save()

    def place_order(self, symbol, side, dollars, qty, price):
        """Fills instantly at `price` worsened by the spread. Returns (filled_qty, fill_price)."""
        price = price * (1 + self.slip) if side == "buy" else price * (1 - self.slip)
        if side == "buy":
            if qty:                                    # whole-share order
                q = min(qty, int(self.acct["cash"] // price))
                dollars = q * price
            else:
                dollars = min(dollars, self.acct["cash"])
                q = dollars / price
            self.acct["cash"] -= dollars
            self.acct["positions"][symbol] = self.acct["positions"].get(symbol, 0) + q
        else:
            have = self.acct["positions"].get(symbol, 0)
            q = min(qty if qty else dollars / price, have)
            self.acct["positions"][symbol] = have - q
            self.acct["cash"] += q * price
        self._save()
        return q, price


    def credit_dividends(self, today):
        """Real accounts get dividends as cash; the sim adds them from Yahoo's dividend history."""
        import yfinance as yf
        since = self.acct.get("div_checked")
        self.acct["div_checked"] = today.isoformat()
        if not since:
            self._save(); return []
        paid = []
        for s, q in self.acct["positions"].items():
            if q <= 1e-9:
                continue
            try:
                dv = yf.Ticker(s).dividends
            except Exception:
                continue
            for ts, amt in dv.items():
                d = ts.date().isoformat()
                if since < d <= today.isoformat():
                    self.acct["cash"] += q * float(amt)
                    paid.append((s, d, round(q * float(amt), 2)))
        self._save()
        return paid


def dividends_between(positions, since, today):
    """Cash dividends each holding paid after `since` up to `today` (Yahoo history). [(sym, date, $)]"""
    import yfinance as yf
    paid = []
    for s, q in positions.items():
        if q <= 1e-9:
            continue
        try:
            dv = yf.Ticker(s).dividends
        except Exception:
            continue
        for ts, amt in dv.items():
            d = ts.date().isoformat()
            if since < d <= today.isoformat():
                paid.append((s, d, round(q * float(amt), 2)))
    return paid


class AlpacaBroker:
    """A real broker's order engine (Alpaca PAPER): real market orders, real-time fills, real market clock,
    real rejections -- the same code path a live broker API would use. Alpaca paper does NOT pay dividends,
    so the bot keeps a ledger of the dividends a real account would have received and counts them in the value."""
    kind = "alpaca_paper"

    def __init__(self, ledger_path=None):
        self.ledger_path = ledger_path
        self.ledger = json.load(open(ledger_path)) if ledger_path and os.path.exists(ledger_path) else {}
        key = os.environ.get("PORTFOLIO_ALPACA_KEY_ID")
        sec = os.environ.get("PORTFOLIO_ALPACA_SECRET_KEY")
        if not key or not sec:
            raise RuntimeError("Portfolio paper keys not set. Run set_portfolio_keys.bat first "
                               "(use a SEPARATE Alpaca paper account from the day-trading bot).")
        self.h = {"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": sec}

    def _get(self, url, **params):
        r = requests.get(url, headers=self.h, params=params, timeout=20)
        r.raise_for_status()
        return r.json()

    def market_open(self):
        return bool(self._get(PAPER_URL + "/v2/clock").get("is_open"))

    def prices(self, symbols):
        syms = ",".join(sorted(set(symbols)))
        j = self._get(DATA_URL + "/v2/stocks/snapshots", symbols=syms, feed="iex")
        out, prev = {}, {}
        for s, snap in (j or {}).items():
            t = (snap or {}).get("latestTrade") or {}
            if t.get("p"):
                out[s] = float(t["p"])
            pd_ = (snap or {}).get("prevDailyBar") or {}
            if pd_.get("c"):
                prev[s] = float(pd_["c"])
        return out, prev

    def account(self):
        a = self._get(PAPER_URL + "/v2/account")
        pos = {p["symbol"]: float(p["qty"]) for p in self._get(PAPER_URL + "/v2/positions")}
        return float(a["cash"]), pos

    def avg_costs(self):
        return {p["symbol"]: float(p["avg_entry_price"]) for p in self._get(PAPER_URL + "/v2/positions")}

    def credit_dividends(self, today):
        since = self.ledger.get("div_checked")
        self.ledger["div_checked"] = today.isoformat()
        paid = []
        if since:
            _, pos = self.account()
            paid = dividends_between(pos, since, today)
            self.ledger["unpaid_dividends"] = round(self.ledger.get("unpaid_dividends", 0.0) + sum(p[2] for p in paid), 2)
        if self.ledger_path:
            json.dump(self.ledger, open(self.ledger_path, "w"), indent=1)
        return paid

    def extra_cash(self):
        """Dividends a real account would hold as cash that Alpaca paper never paid (counted in value, not spendable)."""
        return float(self.ledger.get("unpaid_dividends", 0.0))

    def place_order(self, symbol, side, dollars, qty, price):
        body = {"symbol": symbol, "side": side, "type": "market", "time_in_force": "day"}
        if qty:
            body["qty"] = f"{qty:.6f}".rstrip("0").rstrip(".")
        else:
            body["notional"] = f"{dollars:.2f}"
        r = requests.post(PAPER_URL + "/v2/orders", headers=self.h, json=body, timeout=20)
        if r.status_code >= 300:
            raise RuntimeError(f"Alpaca refused {side} {symbol}: {r.text[:200]}")
        oid = r.json()["id"]
        for _ in range(30):                        # wait up to ~60s for the fill
            time.sleep(2)
            o = self._get(PAPER_URL + f"/v2/orders/{oid}")
            if o["status"] == "filled":
                return float(o["filled_qty"]), float(o["filled_avg_price"])
            if o["status"] in ("canceled", "rejected", "expired"):
                raise RuntimeError(f"{side} {symbol} was {o['status']}")
        fq = float(o.get("filled_qty") or 0)
        if fq > 0:
            return fq, float(o["filled_avg_price"])
        raise RuntimeError(f"{side} {symbol} not filled after 60s (left open: {o['status']})")


class ShadowBroker:
    """Holdings CSV columns: symbol,shares,cost_per_share,bought (YYYY-MM-DD).  A row 'CASH,<dollars>' sets cash."""
    kind = "shadow"

    def __init__(self, csv_path):
        if not os.path.exists(csv_path):
            raise RuntimeError(f"Holdings file not found: {csv_path}")
        self.cash, self.pos, self.lot_rows = 0.0, {}, []
        with open(csv_path, newline="", encoding="utf-8-sig") as f:
            for row in csv.reader(f):
                if not row or row[0].strip().lower() in ("symbol", "") or row[0].startswith("#"):
                    continue
                sym = row[0].strip().upper()
                if sym == "CASH":
                    self.cash += float(row[1]); continue
                q = float(row[1])
                self.pos[sym] = self.pos.get(sym, 0) + q
                cost = float(row[2]) if len(row) > 2 and row[2].strip() else 0.0
                bought = datetime.strptime(row[3].strip(), "%Y-%m-%d").date() if len(row) > 3 and row[3].strip() else date(2000, 1, 1)
                self.lot_rows.append((sym, q, cost, bought))

    def market_open(self):
        return True

    def prices(self, symbols):
        return closing_prices(symbols)

    def account(self):
        return self.cash, dict(self.pos)

    def place_order(self, *a, **k):
        raise RuntimeError("Shadow mode never trades -- it only suggests.")
