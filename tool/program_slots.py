"""Device-bound backup validation and fail-closed deployment planning."""

import hashlib
import json
import re
import secrets
import subprocess
from pathlib import Path

from . import upload_snapshot as snapshot

FIRMWARE = "44.01.016"
MAX_SOURCE = 64 * 1024  # Local planning limit, not a device capacity claim.


def source(path: Path):
    if path.suffix != ".py" or not re.fullmatch(
        r"[A-Za-z_][A-Za-z0-9_]{0,31}", path.stem
    ):
        raise ValueError(
            "Use a simple Python identifier of up to 32 ASCII characters and .py"
        )
    with path.open("rb") as file:
        data = file.read(MAX_SOURCE + 1)
    if not data or len(data) > MAX_SOURCE or b"\0" in data:
        raise ValueError("Expected 1–65536 source bytes without NUL")
    data.decode("utf8")
    return data


def slot_path(slot):
    if type(slot) is not int or not 1 <= slot <= 8:
        raise ValueError("Invalid slot")
    return f"/flash/main{slot}.py"


def check_replacement(current, overwrite):
    if current and not overwrite:
        raise ValueError("Occupied destination requires --overwrite")


def load_backup(folder, device, destination):
    manifest = json.loads((folder / "manifest.json").read_text())
    for key in ("name", "address", "firmware", "shield"):
        if manifest["baseline"][key] != device[key]:
            raise ValueError(f"Backup {key} mismatch")
    files = manifest["files"]
    required = {slot_path(i) for i in range(1, 9)} | {destination}
    if not required.issubset(files):
        raise ValueError("Incomplete backup")
    result = {}
    for path, record in files.items():
        if not re.fullmatch(r"/flash/[^/\\]+", path):
            raise ValueError("Invalid backup path")
        if record is None:
            result[path] = None
            continue
        digest = record["sha256"]
        if not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError("Invalid digest")
        blob = (folder / digest).read_bytes()
        if len(blob) != record["size"] or hashlib.sha256(blob).hexdigest() != digest:
            raise ValueError("Damaged backup")
        result[path] = blob
    return result[destination]


def backup(folder, device):
    files = snapshot.verified_capture()
    snapshot.save(folder, device, files)
    load_backup(folder, device, slot_path(1))
    return files


CHUNK_SIZE = 768


def replace(slot, original, payload, *, overwrite=False, advance=None):
    """Stage in shared RAM so an interrupted chunk cannot truncate the slot."""
    path = slot_path(slot)
    token = secrets.token_hex(12)
    read = f"""with open({path!r}, 'rb') as f:
    data = f.read()"""
    # Keep the exact pre-write bytes on the device for a final comparison.
    current = snapshot.read_raw(
        read
        + f"""
_mbot_before = data
_mbot_stage = bytearray()
_mbot_id = '{token}'"""
    )
    if original is None:
        # Without a backup, the staging read is also the occupancy check.
        check_replacement(current, overwrite)
        original = current
    elif current != original:
        raise RuntimeError("Slot changed since backup. No write attempted")
    if original == payload:
        return
    for offset in range(0, len(payload), CHUNK_SIZE):
        chunk = payload[offset : offset + CHUNK_SIZE]
        snapshot.run(
            "repl_run",
            f"""import binascii
if _mbot_id == '{token}' and len(_mbot_stage) == {offset}:
    _mbot_stage.extend(binascii.unhexlify('{chunk.hex()}'))""",
        )
        if advance is not None:
            advance(len(chunk))
    staged = snapshot.read_raw(f"""if _mbot_id != '{token}':
    raise ValueError()
data = _mbot_stage""")
    if staged != payload:
        raise RuntimeError("Staging mismatch. No write attempted")

    compile_token = secrets.token_hex(12)
    snapshot.run(
        "repl_run",
        f"""_mbot_compile_token = None
try:
    compile(_mbot_stage.decode(), '<upload>', 'exec')
    _mbot_compile_token = '{compile_token}'
except Exception:
    _mbot_compile_token = 'failed'""",
    )
    if snapshot.live(["_mbot_compile_token"])[0] != compile_token:
        raise ValueError(
            "Device rejected program source (unsupported syntax or resource limit). "
            "No write attempted"
        )

    # Raw REPL exceptions are silent. Consume the token before opening for
    # writing, close explicitly, and always inspect via a new connection.
    commit = (
        read
        + f"""
if _mbot_id == '{token}' and data == _mbot_before and len(_mbot_stage) == {len(payload)}:
    _mbot_id = None
    with open({path!r}, 'wb') as f:
        f.write(_mbot_stage)
    del _mbot_stage, _mbot_before"""
    )
    try:
        snapshot.run("repl_run", commit)
    except (
        RuntimeError,
        OSError,
        subprocess.TimeoutExpired,
        KeyboardInterrupt,
    ) as error:
        print(
            f"Write interrupted ({error}). Checking slot without retrying.", flush=True
        )
        result = inspect_result(read, original, payload)
        raise RuntimeError(f"Transfer interrupted. Read-back {result}") from error
    result = inspect_result(read, original, payload)
    if result != "matches target":
        raise RuntimeError(
            f"Transfer failed. Read-back {result}. Inspect the slot before retrying"
        )


def inspect_result(read, original, payload):
    try:
        actual = snapshot.read_raw(read)
    except (
        RuntimeError,
        ValueError,
        OSError,
        subprocess.TimeoutExpired,
        SyntaxError,
        KeyError,
    ) as error:
        raise RuntimeError(
            "Slot state uncertain. Inspect before retrying or restoring"
        ) from error
    if actual == payload:
        return "matches target"
    if actual == original:
        return "matches original"
    return "matches neither target nor original"
