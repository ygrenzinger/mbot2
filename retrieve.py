#!/usr/bin/env python3
"""Retrieve files from the CyberPi / mBot2 over BLE.

Method: enter MicroPython raw REPL via the f3/f4 protocol, hex-encode a file
into a global (RH), then query slices of RH over f3/f4 live-mode eval.
"""
import os, re, subprocess, sys

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "retrieved")
CHUNK = 800

def run(cmd, timeout=90):
    r = subprocess.run(cmd, cwd=BASE, capture_output=True, text=True, timeout=timeout)
    return r.stdout + r.stderr

def repl_setup(remote):
    code = (
        "import binascii\n"
        f"RH = binascii.hexlify(open({remote!r}, 'rb').read()).decode()\n"
        "RHLEN = len(RH)\n"
    )
    out = run([sys.executable, "-m", "tool.repl_run", code])
    if "timeout" in out or "disconnected" in out:
        raise RuntimeError(f"repl_run failed: {out[-400:]}")

def query(exprs):
    out = run([sys.executable, "-m", "tool.cyberpi_ble"] + exprs, timeout=180)
    res = {}
    for line in out.splitlines():
        m = re.match(r'^  <- idx=(\d+) \{"ret":"?([0-9a-f]*)"?\}$', line)
        if m:
            res[int(m.group(1))] = m.group(2)
    return res, out

def fetch(remote, local):
    for attempt in range(4):
        repl_setup(remote)
        res, out = query(["RHLEN"])
        if 1 not in res:
            print(f"  retry setup for {remote}")
            continue
        hexlen = int(res[1])
        if hexlen == 0:
            data = b""
            break
        nchunks = (hexlen + CHUNK - 1) // CHUNK
        exprs = [f"RH[{i*CHUNK}:{(i+1)*CHUNK}]" for i in range(nchunks)]
        res, out = query(exprs)
        missing = [i for i in range(nchunks) if i + 1 not in res]
        if missing:
            print(f"  {remote}: {len(missing)} chunks missing, retrying those")
            res2, _ = query([exprs[i] for i in missing])
            for n, i in enumerate(missing):
                if n + 1 in res2:
                    res[i + 1] = res2[n + 1]
        hexstr = "".join(res.get(i + 1, "") for i in range(nchunks))
        if len(hexstr) != hexlen:
            print(f"  {remote}: got {len(hexstr)}/{hexlen} hex chars, retrying")
            continue
        data = bytes.fromhex(hexstr)
        break
    else:
        raise RuntimeError(f"failed to fetch {remote}")
    path = os.path.join(OUT, local)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    print(f"  saved {remote} -> retrieved/{local} ({len(data)} bytes, {hexlen//2} expected)")

def main():
    targets = []
    for i in range(1, 9):
        targets.append((f"/flash/factory{i}.py", f"flash/factory{i}.py"))
    for i in range(1, 9):
        targets.append((f"/original/main{i}.py", f"original/main{i}.py"))
    targets.append(("/flash/boot.py", "flash/boot.py"))
    targets.append(("/flash/_config.py", "flash/_config.py"))
    for i in range(1, 9):
        targets.append((f"/flash/main{i}.py", f"flash/main{i}.py"))
    only = sys.argv[1:]
    for remote, local in targets:
        if only and remote not in only:
            continue
        print(f"fetch {remote}")
        try:
            fetch(remote, local)
        except Exception as e:
            print(f"  ERROR {remote}: {e}")

if __name__ == "__main__":
    main()
