#!/usr/bin/env python3
"""Introspect the on-device CyberPi API via f3/f4 live-mode eval."""
import ast, json, os, re, subprocess, sys

BASE = os.path.dirname(os.path.abspath(__file__))

def query(exprs):
    out = subprocess.run([sys.executable, "-m", "tool.cyberpi_ble"] + exprs, cwd=BASE, capture_output=True, text=True, timeout=180)
    text = out.stdout + out.stderr
    res = {}
    for line in text.splitlines():
        m = re.match(r'^  <- idx=(\d+) (\{.*\})$', line)
        if m:
            try:
                res[int(m.group(1))] = ast.literal_eval(m.group(2))["ret"]
            except Exception:
                res[int(m.group(1))] = m.group(2)
    return res

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "dirs":
        names = sys.argv[2:]
        exprs = [f"dir(cyberpi.{n})" if not n.startswith("~") else n[1:] for n in names]
        r = query(exprs)
        for i, n in enumerate(names, 1):
            print(json.dumps({"name": n, "dir": r.get(i)}))
    elif len(sys.argv) > 1:
        r = query(sys.argv[1:])
        for i, e in enumerate(sys.argv[1:], 1):
            print(json.dumps({"expr": e, "ret": r.get(i)}))
