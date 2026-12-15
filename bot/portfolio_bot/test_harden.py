"""Publish-time hardening: the built site only runs our own inline scripts, and the read-only view gets a policy."""
import base64, hashlib, os, tempfile

from portfolio_bot import build_site as BS

APP = """<!doctype html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'">
<script>
console.log("one")
</script></head><body><script src="vendor/x.js"></script><script>console.log("two")</script></body></html>"""
VIEW = """<!doctype html><html><head><meta charset="utf-8"><title>v</title></head><body><script>window.STATIC_DATA={};</script></body></html>"""


def h(s):
    return "'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'"


def test_inline_scripts_are_pinned_and_unsafe_inline_is_gone():
    d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, "view"))
    open(os.path.join(d, "index.html"), "w").write(APP); open(os.path.join(d, "view", "index.html"), "w").write(VIEW)
    notes = BS.harden(d)
    app = open(os.path.join(d, "index.html")).read()
    assert "script-src 'self' 'unsafe-inline'" not in app
    assert h('\nconsole.log("one")\n') in app and h('console.log("two")') in app
    assert "style-src 'self' 'unsafe-inline'" in app              # styles untouched
    view = open(os.path.join(d, "view", "index.html")).read()
    assert "Content-Security-Policy" in view and "frame" not in view.split("Content-Security-Policy")[0][-5:]
    assert h("window.STATIC_DATA={};") in view and h(BS.FRAME_GUARD[8:-9]) in view      # data and the frame guard both allowed
    assert len(notes) == 2
    assert BS.harden(d) == []                                      # running it twice changes nothing
