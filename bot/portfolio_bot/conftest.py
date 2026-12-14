"""Lets the tests run on a fresh copy of the repo (a new computer, another AI, or the automatic checks):
the bot's profiles folder is private, so it isn't in git, and some tests write into it."""
import os

os.makedirs(os.path.join(os.path.dirname(os.path.abspath(__file__)), "profiles"), exist_ok=True)
