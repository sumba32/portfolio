"""Set sw.js's cache version to one more than main's: python bot/bump_sw.py
Only touches the `const C = ... "static-pf-vN"` line (a plain find-and-replace once damaged the cleanup line below it)."""
import re
import subprocess

main = subprocess.run(["git", "show", "origin/main:sw.js"], capture_output=True, text=True, check=True).stdout
n = int(re.search(r'const C = .*?"static-pf-v(\d+)"', main).group(1))
s = open("sw.js").read()
s, k = re.subn(r'(const C = .*?"static-pf-v)\d+(")', rf"\g<1>{n + 1}\2", s, count=1)
assert k == 1, "couldn't find the version line in sw.js"
open("sw.js", "w").write(s)
print(f"sw.js -> pf-v{n + 1}")
