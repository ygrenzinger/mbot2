"""Read-only Phase 1 experiment. Raw REPL can affect startup mode."""

import argparse
import ast
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

FIELDS = {
    "firmware": "cyberpi.get_firmware_version()",
    "shield": "cyberpi.get_shield()",
    "battery": "cyberpi.get_battery()",
    "extra_battery": "cyberpi.get_extra_battery()",
    "mode": "cyberpi.makeblock.get_mp_mode()",
    **{
        k: f"cyberpi.config.current_config['{k}']"
        for k in ("run_file_name", "run_script_type", "run_script_idx")
    },
}
SLOTS = {f"main{i}.py" for i in range(1, 9)}
INVENTORY = """import uos
data = repr([(n, uos.stat('/flash/'+n)[6]) for n in uos.listdir('/flash')
             if not (uos.stat('/flash/'+n)[0] & 0x4000)]).encode()"""


def run(module, *args):
    result = subprocess.run(
        [sys.executable, "-m", "tool." + module, *args],
        check=False,
        capture_output=True,
        text=True,
        timeout=95,
    )
    if result.returncode:
        raise RuntimeError(f"{module} failed, check BLE connection")
    return result.stdout


def live(expressions):
    output = run("cyberpi_ble", *expressions)
    replies = re.findall(r"^  <- idx=(\d+) (.+)$", output, re.MULTILINE)
    if [int(i) for i, _ in replies] != list(range(1, len(expressions) + 1)):
        raise RuntimeError("Missing or unexpected BLE reply")
    values = []
    for i, raw in replies:
        reply = ast.literal_eval(raw)
        if "ret" not in reply:
            raise RuntimeError(f"Device rejected query {i}")
        values.append(reply["ret"])
    return values


def read_raw(code):
    # A failed raw script can silently leave globals from the preceding read.
    token = secrets.token_hex(8)
    run(
        "repl_run",
        f"""import binascii
{code}
_phase_hex = binascii.hexlify(data).decode()
_phase_token = '{token}'""",
    )
    received, size = live(["_phase_token", "len(_phase_hex)"])
    if received != token or type(size) is not int or size < 0 or size % 2:
        raise RuntimeError("Stale or invalid raw result")
    chunks = []
    for start in range(0, size, 6400):
        expressions = [
            f"_phase_hex[{i}:{i + 800}]"
            for i in range(start, min(start + 6400, size), 800)
        ]
        current, *parts = live(["_phase_token", *expressions])
        if current != token or any(
            len(p) != min(800, size - start - 800 * i) for i, p in enumerate(parts)
        ):
            raise RuntimeError("Stale or incomplete slice")
        chunks.extend(parts)
    return bytes.fromhex("".join(chunks))


def inventory():
    entries = ast.literal_eval(read_raw(INVENTORY).decode())
    files = dict(entries)
    if len(files) != len(entries) or any(
        not name
        or name in (".", "..")
        or "/" in name
        or "\\" in name
        or type(size) is not int
        or size < 0
        for name, size in files.items()
    ):
        raise ValueError("Invalid flash inventory")
    return files


def capture():
    before = inventory()
    files = {}
    for name in sorted(SLOTS | before.keys()):
        if before.get(name) == 0:
            files[name] = b""
            continue
        if name not in before:
            files[name] = None
            continue
        data = read_raw(f"""f = open({"/flash/" + name!r}, 'rb')
try:
    data = f.read()
finally:
    f.close()""")
        if len(data) != before[name]:
            raise RuntimeError("File size mismatch")
        files[name] = data
    return files


def verified_capture():
    previous = None
    for attempt in range(3):
        print(
            f"Reading flash, pass {attempt + 1} of at most 3",
            file=sys.stderr,
            flush=True,
        )
        try:
            files = capture()
        except (
            RuntimeError,
            ValueError,
            SyntaxError,
            KeyError,
            subprocess.TimeoutExpired,
        ):
            if attempt == 2:
                raise
            print("Incomplete pass, restarting verification", file=sys.stderr)
            previous = None
            continue
        if previous == files:
            return files
        if previous is not None:
            print("Snapshots differ, repeating read", file=sys.stderr)
        previous = files
    raise RuntimeError("Could not obtain two consistent snapshots")


def save(folder, baseline, files):
    folder.mkdir(mode=0o700, parents=True)
    records = {}
    for name, data in files.items():
        remote = "/flash/" + name
        if data is None:
            records[remote] = None
            continue
        digest = hashlib.sha256(data).hexdigest()
        path = folder / digest
        if not path.exists():
            path.write_bytes(data)
        if path.read_bytes() != data:
            raise RuntimeError("Backup verification failed")
        records[remote] = {"size": len(data), "sha256": digest}
    manifest = {"baseline": baseline, "files": records}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def compare(old, new):
    for key in ("name", "address", "firmware", "shield"):
        if old["baseline"][key] != new["baseline"][key]:
            raise ValueError("Device or firmware changed")
    for section in ("baseline", "files"):
        a, b = old[section], new[section]
        for key in sorted(a.keys() | b.keys()):
            if a.get(key) != b.get(key):
                print(key, a.get(key), "->", b.get(key))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True)
    parser.add_argument("--address", required=True)
    parser.add_argument(
        "--snapshot", action="store_true", help="enter raw REPL after live checks"
    )
    parser.add_argument("--compare", type=Path)
    args = parser.parse_args()
    if not args.name.startswith("Makeblock_") or not args.address.strip():
        parser.error("Provide the full advertised name and identifier")
    if args.compare and not args.snapshot:
        parser.error("--compare requires --snapshot")
    os.environ.update(MBOT_BLE_NAME=args.name, MBOT_BLE_ADDRESS=args.address)
    baseline = dict(
        zip(FIELDS, live(list(FIELDS.values())), strict=True),
        name=args.name,
        address=args.address,
    )
    print(json.dumps(baseline, indent=2), flush=True)
    if args.snapshot:
        folder = (
            Path.home()
            / ".mbot2-backups"
            / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        )
        snapshot = save(folder, baseline, verified_capture())
        print(folder)
        if args.compare:
            compare(json.loads((args.compare / "manifest.json").read_text()), snapshot)


if __name__ == "__main__":
    main()
