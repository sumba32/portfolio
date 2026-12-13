"""Everything for the portfolio in ONE window: the dashboard (and Ops terminal) plus a bot for each profile.

    py -m portfolio_bot.run_all --profile dad_practice [--profile other] [--phone]

After each check the bot republishes the read-only client app (see site.json). Close the window to stop it all."""
import argparse
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from portfolio_bot import portfolio_dashboard as PD  # noqa: E402
from portfolio_bot import run_portfolio as RP  # noqa: E402
from portfolio_bot import build_site as BS  # noqa: E402
from portfolio_bot import cloud_sync as CS  # noqa: E402


def publish_after(profile, store):
    try:
        store.log("   " + BS.publish())
    except Exception as e:                                   # never let the app upload hurt the bot
        store.log(f"   client app: publish error ({e})")
    try:
        c = CS.Cloud()
        if c.ready:
            store.log("   " + c.push_snapshot())
    except Exception as e:
        store.log(f"   cloud: upload error ({e})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", action="append", required=True)
    ap.add_argument("--phone", action="store_true", help="also allow your phone through Tailscale")
    a = ap.parse_args()
    try:
        c = CS.Cloud()
        if c.ready and c.settings().get("runner") == "cloud":
            print("The portfolio bots run in the cloud now (GitHub), so this PC doesn't need to.")
            print("Check on them in the app: Admin -> System. To bring them back here: move_to_pc.bat")
            time.sleep(30)
            return
    except Exception:
        pass                                             # no internet: run here as before
    PD.PHONE = a.phone
    srv = PD.ThreadingHTTPServer(("0.0.0.0" if a.phone else "127.0.0.1", PD.PORT), PD.H)
    threading.Thread(target=srv.serve_forever, daemon=True, name="dashboard").start()
    print(f"Dashboard: http://localhost:{PD.PORT}    Ops terminal: http://localhost:{PD.PORT}/admin")
    if a.phone:
        print(f"Phone (Tailscale): http://{os.environ.get('COMPUTERNAME', 'your-pc').lower()}:{PD.PORT}/admin")
    for name in a.profile:
        threading.Thread(target=RP.serve, args=(name, publish_after), daemon=True, name="bot-" + name).start()
        time.sleep(1)
    running = set(a.profile)

    def start_bot(name):
        if name in running:
            return
        running.add(name)
        threading.Thread(target=RP.serve, args=(name, publish_after), daemon=True, name="bot-" + name).start()

    for name in CS.client_profiles():                         # client practice accounts made earlier
        start_bot(name)
    store = RP.Store(a.profile[0])
    threading.Thread(target=CS.run, kwargs={"log": store.log, "start_bot": start_bot}, daemon=True, name="cloud").start()
    def first_publish():
        time.sleep(20)
        print(BS.publish())
    threading.Thread(target=first_publish, daemon=True).start()
    print("Running. Close this window to stop the portfolio bot and its dashboard.")
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
