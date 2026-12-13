"""Moves the portfolio bots (practice portfolio + every client) from this PC to the cloud.

    py -m portfolio_bot.move_to_cloud        (or double-click move_to_cloud.bat)

Close the Portfolio window first. It uploads the bots' files to the app database and switches the app to
"runs in the cloud". From then on GitHub runs them and this PC can be off. To undo: move_to_pc.bat."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from portfolio_bot import cloud_sync as CS  # noqa: E402
from portfolio_bot import extras as X  # noqa: E402


def main():
    c = CS.Cloud()
    if not c.ready:
        sys.exit("Not connected to the app database yet -- run set_supabase_key.bat first.")
    names = sorted(set(c.profiles) | set(CS.client_profiles()))
    for n in names:                                       # the bots must not be running while we copy
        if not X.instance_lock(os.path.join(CS.ROOT, "logs", "portfolio", n, "bot.lock")):
            sys.exit("The Portfolio window is still running. Close it, then run this again.")
    s = c.settings()
    if not s:
        sys.exit("The app database isn't upgraded yet -- run supabase_cloud_upgrade.sql in Supabase first.")
    if s.get("runner") == "cloud":
        sys.exit("The bots already run in the cloud. Nothing to do.")
    files = CS.local_files(names)
    n = c.put_files(files)
    if not c.set_setting("runner", "cloud"):
        sys.exit("Uploaded the files, but couldn't switch the app to the cloud. Try again.")
    print(f"Done. Uploaded {n} files for {len(names)} portfolio(s): {', '.join(names)}.")
    print("The bots now run in the cloud (GitHub). This PC can be off.")
    print("Don't start the Portfolio window again unless you move them back with move_to_pc.bat.")


if __name__ == "__main__":
    main()
