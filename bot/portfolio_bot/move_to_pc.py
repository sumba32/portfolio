"""Moves the portfolio bots back from the cloud to this PC (the opposite of move_to_cloud).

    py -m portfolio_bot.move_to_pc           (or double-click move_to_pc.bat)

It downloads the newest files from the app database (keeping a copy of this PC's old ones), switches the
app to "runs on the PC", and then you start the Portfolio window again (start_portfolio.bat)."""
import os
import shutil
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from portfolio_bot import cloud_sync as CS  # noqa: E402


def main():
    c = CS.Cloud()
    if not c.ready:
        sys.exit("Not connected to the app database yet -- run set_supabase_key.bat first.")
    if c.settings().get("runner") != "cloud":
        sys.exit("The bots already run on this PC. Nothing to do.")
    if not c.set_setting("runner", "pc"):                 # stop the cloud first, so it can't change files mid-copy
        sys.exit("Couldn't switch the app back to the PC. Try again.")
    files = c.get_files()
    keep = os.path.join(CS.ROOT, "logs", "portfolio", "_before_move_back_" + datetime.now().strftime("%Y%m%d_%H%M%S"))
    for rel in files:
        old = os.path.join(CS.ROOT, *rel.split("/"))
        if os.path.exists(old):
            dst = os.path.join(keep, *rel.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy2(old, dst)
    n = CS.write_files(files)
    print(f"Done. Downloaded {n} files. Your PC's old copies are in {keep}.")
    print("Now start the Portfolio window: start_portfolio.bat")


if __name__ == "__main__":
    main()
