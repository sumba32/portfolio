"""Nothing is paid or traded twice (#245): every payment and order has its own ID number, and doing a run over with the
same IDs changes nothing. Fake prices and a fake Alpaca; uses the throwaway profile from test_runner."""
import copy
import json
import os
import shutil
from datetime import date

import pytest
import requests

from portfolio_bot import brokers as B
from portfolio_bot import cloud_sync as CS
from portfolio_bot import engine as E
from portfolio_bot import run_portfolio as R
from portfolio_bot.test_runner import P, PPATH, PROFILE


@pytest.fixture
def acct(monkeypatch):
    prices = lambda syms: ({s: P[s] for s in syms if s in P}, {s: P[s] for s in syms if s in P})   # noqa: E731
    monkeypatch.setattr(B, "live_prices", prices)
    monkeypatch.setattr(B, "closing_prices", prices)
    monkeypatch.setattr(B, "nyse_open", lambda now=None: True)
    monkeypatch.setattr(B.SimBroker, "credit_dividends", lambda self, today: [])
    monkeypatch.setattr(R, "alert", lambda *a: None)
    store = R.Store("zz_test")
    shutil.rmtree(store.dir, ignore_errors=True)
    os.makedirs(store.dir)
    json.dump(PROFILE, open(PPATH, "w"))
    yield store
    shutil.rmtree(store.dir, ignore_errors=True)
    os.remove(PPATH)


def cash(store):
    return B.SimBroker(store.p("sim_account.json")).account()[0]


def test_a_payment_is_added_once(acct):
    R.check(R.load_profile("zz_test"), acct)
    before = cash(acct)
    assert CS.apply_command("zz_test", "add_cash", "180.00", pay_id="cmd-7")[0]
    ok, msg = CS.apply_command("zz_test", "add_cash", "180.00", pay_id="cmd-7")
    assert ok and "not repeated" in msg
    assert cash(acct) == pytest.approx(before + 180)
    assert acct.load_state()["deposits"] == pytest.approx(10180)
    assert CS.apply_command("zz_test", "add_cash", "180.00", pay_id="cmd-8")[0]      # a new payment of the same size counts
    assert cash(acct) == pytest.approx(before + 360)


def test_a_withdrawal_done_before_is_not_refused_or_repeated(acct):
    CS.apply_command("zz_test", "add_cash", "-9000", pay_id="cmd-1")
    ok, msg = CS.apply_command("zz_test", "add_cash", "-9000", pay_id="cmd-1")       # only $1,000 left, but it's already done
    assert ok and "not repeated" in msg and cash(acct) == pytest.approx(1000)


def test_command_done_but_answer_lost(acct):
    """The bot adds the money, then can't reach the database to mark it done: the next run must not add it again."""
    class Down(CS.Cloud):
        up = False

        def _req(self, method, path, body=None, prefer=None):
            if method == "GET":
                return 200, [{"id": 41, "portfolio_id": "zz_test", "action": "add_cash", "value": "500"}]
            if not self.up:
                raise OSError("connection lost")
            self.saved = body
            return 204, None
    c = Down("http://x", "k")
    with pytest.raises(OSError):
        c.poll(lambda m: None)
    c.up = True
    c.poll(lambda m: None)
    assert cash(acct) == pytest.approx(10500) and c.saved["status"] == "done"


def test_doing_a_check_over_never_trades_twice(acct):
    prof = R.load_profile("zz_test")
    blank = copy.deepcopy(acct.load_state())
    R.check(prof, acct)
    held = B.SimBroker(acct.p("sim_account.json")).account()
    # the same orders again with the books from before (as after a crash): same IDs, so nothing more is bought
    broker = B.SimBroker(acct.p("sim_account.json"))
    broker.acct["cash"] += 10000
    plan = E.Plan(orders=[E.Order(s, "buy", 100.0, "again") for s in held[1]])
    R.execute(prof, acct, broker, blank, plan, P, [], date.today())
    assert broker.account()[1] == held[1]
    assert "NOT sent again" in open(acct.p("bot.log"), encoding="utf-8").read()


def test_a_later_plan_the_same_day_still_trades(acct):
    prof = R.load_profile("zz_test")
    R.check(prof, acct)
    CS.apply_command("zz_test", "add_cash", "2000", pay_id="cmd-2")
    R.check(prof, acct)
    assert cash(acct) < 50


def test_failed_round_keeps_its_ids_and_books_each_order_once(acct):
    prof, state, today = R.load_profile("zz_test"), acct.load_state(), date.today()
    broker = B.SimBroker(acct.p("sim_account.json"))
    plan = E.Plan(orders=[E.Order("VTI", "buy", 1000.0, "x"), E.Order("NOPRICE", "buy", 1000.0, "x")])
    R.execute(prof, acct, broker, state, plan, P, [], today)                         # VTI fills, the second order fails
    shares = broker.account()[1]["VTI"]
    R.execute(prof, acct, broker, state, plan, P, R.lots_from(state), today)
    assert broker.account()[1]["VTI"] == shares
    assert sum(l["qty"] for l in state["lots"]) == pytest.approx(shares)
    assert len(open(acct.p("trades.csv")).read().splitlines()) == 2                  # header + one trade


def test_order_ids_are_different_for_different_orders():
    o = [E.Order("VTI", "buy", 1, ""), E.Order("VTI", "buy", 2, ""), E.Order("VTI", "sell", 1, "")]
    ids = R.order_ids({"name": "client_x"}, 1, date(2026, 12, 16), "plan", o)
    assert len(set(ids)) == 3 and ids == R.order_ids({"name": "client_x"}, 1, date(2026, 12, 16), "plan", o)
    assert not set(ids) & set(R.order_ids({"name": "client_x"}, 2, date(2026, 12, 16), "plan", o))
    assert max(map(len, ids)) <= 128                                                # Alpaca's limit


class FakeAlpaca:
    """Keeps each client_order_id once, like the real one. lose=True: the order arrives but the answer doesn't."""
    def __init__(self):
        self.orders, self.lose, self.refuse = {}, False, False

    def reply(self, code, body):
        r = requests.Response()
        r.status_code, r._content = code, json.dumps(body).encode()
        return r

    def post(self, url, headers=None, json=None, timeout=None):
        if self.refuse:
            return self.reply(422, {"message": "insufficient qty"})
        key = json["client_order_id"]
        if key in self.orders:
            return self.reply(422, {"message": "client_order_id must be unique"})
        self.orders[key] = {"id": "a" + str(len(self.orders)), "status": "filled", "filled_qty": "2", "filled_avg_price": "300"}
        if self.lose:
            raise requests.ConnectionError("lost")
        return self.reply(200, self.orders[key])

    def get(self, url, headers=None, params=None, timeout=None):
        if "by_client_order_id" in url:
            o = self.orders.get(params["client_order_id"])
        else:
            o = next((x for x in self.orders.values() if url.endswith("/" + x["id"])), None)
        return self.reply(200, o) if o else self.reply(404, {})


@pytest.fixture
def alpaca(monkeypatch):
    f = FakeAlpaca()
    monkeypatch.setenv("PORTFOLIO_ALPACA_KEY_ID", "test")
    monkeypatch.setenv("PORTFOLIO_ALPACA_SECRET_KEY", "test")
    monkeypatch.setattr(B.requests, "post", f.post)
    monkeypatch.setattr(B.requests, "get", f.get)
    monkeypatch.setattr(B.time, "sleep", lambda s: None)
    return f


def test_alpaca_same_id_is_one_order(alpaca):
    b = B.AlpacaBroker()
    assert b.place_order("VTI", "buy", 600, 0, 300, order_id="bl-1") == (2.0, 300.0)
    with pytest.raises(B.AlreadySent) as e:
        b.place_order("VTI", "buy", 600, 0, 300, order_id="bl-1")
    assert (e.value.qty, e.value.price) == (2.0, 300.0) and len(alpaca.orders) == 1


def test_alpaca_answer_lost_finds_the_order(alpaca):
    alpaca.lose = True
    assert B.AlpacaBroker().place_order("VTI", "buy", 600, 0, 300, order_id="bl-2") == (2.0, 300.0)
    assert len(alpaca.orders) == 1


def test_alpaca_real_refusal_is_still_an_error(alpaca):
    alpaca.refuse = True
    with pytest.raises(RuntimeError, match="refused"):
        B.AlpacaBroker().place_order("VTI", "sell", 600, 0, 300, order_id="bl-3")


# ---------------------------------------------------------------- saved first, then marked done (#255)
class Pending(CS.Cloud):
    """A database with one pending command. Marking it done is recorded in `sent`; `down` makes that fail."""
    def __init__(self, command):
        super().__init__("http://x", "k")
        self.command, self.sent, self.down = command, [], False

    def _req(self, method, path, body=None, prefer=None):
        if method == "GET":
            return 200, [self.command]
        if self.down:
            raise OSError("connection lost")
        self.sent.append((method, path, body))
        return 204, None


def saved_copy(store):
    return {f: open(store.p(f)).read() for f in os.listdir(store.dir) if os.path.isfile(store.p(f))}


def back_to(store, files):
    """A new runner starts from the files last saved to the database: anything this one did after that is gone."""
    for f in os.listdir(store.dir):
        if os.path.isfile(store.p(f)):
            os.remove(store.p(f))
    for f, body in files.items():
        open(store.p(f), "w").write(body)


def test_a_run_that_stops_before_saving_adds_the_deposit_again_once(acct):
    R.check(R.load_profile("zz_test"), acct)
    before, last_saved = cash(acct), saved_copy(acct)
    c, answers = Pending({"id": 41, "portfolio_id": "zz_test", "action": "add_cash", "value": "500"}), []
    c.poll(lambda m: None, later=answers)
    assert cash(acct) == pytest.approx(before + 500)
    assert c.sent == [] and answers[0][0] == 41, "not marked done before the files with the deposit are saved"
    back_to(acct, last_saved)                           # the run stopped before saving: still pending, so it's done again
    answers = []
    c.poll(lambda m: None, later=answers)
    c.mark_done(answers)
    assert cash(acct) == pytest.approx(before + 500), "added exactly once"
    assert c.sent[-1][2]["status"] == "done" and "commands?id=eq.41" in c.sent[-1][1]


def test_saved_but_not_marked_done_is_not_added_again(acct):
    R.check(R.load_profile("zz_test"), acct)
    before = cash(acct)
    c, answers = Pending({"id": 42, "portfolio_id": "zz_test", "action": "add_cash", "value": "300"}), []
    c.poll(lambda m: None, later=answers)               # carried out and saved...
    c.down = True
    with pytest.raises(OSError):                         # ...but marking it done fails, so it's still pending
        c.mark_done(answers)
    c.down, answers = False, []
    c.poll(lambda m: None, later=answers)
    c.mark_done(answers)
    assert cash(acct) == pytest.approx(before + 300)
    assert c.sent[-1][2]["status"] == "done" and "not repeated" in c.sent[-1][2]["result"]


def test_an_answered_plan_that_wasnt_reported_says_done_again(acct):
    """The client's OK was carried out and saved, the plan traded (the plan file is rewritten), then marking it done
    failed. Doing it again must say done, not "plan is 'done'", which the app would show as a refusal."""
    json.dump(dict(PROFILE, approval=True), open(PPATH, "w"))
    prof = R.load_profile("zz_test")
    assert R.check(prof, acct)["status"] == "pending approval"
    assert CS.apply_command("zz_test", "approve", pay_id="cmd-9") == (True, "approved")
    assert R.run_approved(prof, acct)                    # traded: plan.json is a new plan now
    ok, msg = CS.apply_command("zz_test", "approve", pay_id="cmd-9")
    assert ok and "already done" in msg, msg
    assert not CS.apply_command("zz_test", "approve", pay_id="cmd-10")[0], "a new OK for a plan that's done is still refused"
    assert open(acct.p("decisions.csv")).read().count("approved") == 1, "the answer is written down once"


def test_the_run_saves_files_before_marking_commands_done(monkeypatch):
    from portfolio_bot import cloud_run as CR
    from portfolio_bot import mailer as M
    from portfolio_bot import push as PUSH
    from portfolio_bot import report_card as RC
    calls = []

    class Run:
        fail_save = False
        def settings(self): return {"runner": "cloud"}
        def get_files(self): return {}
        def poll(self, log, cloud_mode=False, later=None):
            calls.append("poll"); later.append((7, {"status": "done", "result": "practice cash +$5.00"}))
        def put_files(self, files):
            calls.append("save")
            if self.fail_save:
                raise RuntimeError("could not save bot files")
        def mark_done(self, answers): calls.append(("done", [a[0] for a in answers]))
        def push_snapshot(self): return "pushed"
        def heartbeat(self): pass

    class NoMail:
        ready = False
        def close(self): pass
    monkeypatch.setattr(R, "alert", R.alert)            # run_once swaps in its own alert hook: put it back afterwards
    monkeypatch.setattr(CS, "sync_clients", lambda *a, **k: 0)
    monkeypatch.setattr(CS, "write_files", lambda files, root: None)
    monkeypatch.setattr(CS, "local_files", lambda names, root: {"logs/portfolio/zz/state.json": '{"deposits": 5}'})
    monkeypatch.setattr(CR, "names", lambda: [])
    monkeypatch.setattr(CR, "reprice_plans", lambda *a, **k: 0)
    monkeypatch.setattr(CR, "monthly_security", lambda *a, **k: None)
    monkeypatch.setattr(CR, "app_problems", lambda *a, **k: None)
    monkeypatch.setattr(RC, "monthly", lambda *a, **k: None)
    monkeypatch.setattr(M, "Mailer", NoMail)
    monkeypatch.setattr(PUSH, "ready", lambda: False)
    monkeypatch.setattr(B, "nyse_open", lambda now=None: False)
    r = CR.run_once(Run())
    assert calls == ["poll", "save", ("done", [7])] and r["ok"], (calls, r)
    calls.clear()
    broken = Run()
    broken.fail_save = True
    with pytest.raises(RuntimeError):
        CR.run_once(broken)
    assert calls == ["poll", "save"], "if the files can't be saved, the command stays pending for the next run"
