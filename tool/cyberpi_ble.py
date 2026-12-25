"""cyberpi_ble.py — talk to CyberPi / mBot2 over BLE using the Makeblock
"f3/f4" live-mode protocol (the same one mBlock 5 uses).

Port of cyberpi_ble.swift to Python + bleak (works on macOS, Linux, Windows).

Usage: uv run cyberpi_ble [script1] [script2] ...
  e.g. uv run cyberpi_ble "cyberpi.get_battery()" "cyberpi.get_bri()"

Frames:
  f3 [hdr_check] [datalen_lo] [datalen_hi] [type] [mode] [idx_lo] [idx_hi] [data...] [cksum] f4
  mode 1 = run with response, mode 0 = fire and forget
"""

from __future__ import annotations

import asyncio
import sys

from .ble_proto import (
    DEFAULT_NAME_PREFIX,
    F3Parser,
    ONLINE_MODE_FRAME,
    connect,
    disconnect,
    find_chars,
    hexd,
    scan_for_prefix,
    script_frame,
    write_char,
)

DEFAULT_SCRIPTS = [
    "cyberpi.get_battery()",
    "cyberpi.get_bri()",
    "cyberpi.get_loudness('maximum')",
]


def log(s: str) -> None:
    print(s, flush=True)


async def _run(scripts: list[str], prefix: str) -> int:
    log(f"Scanning for '{prefix}*' ...")
    found = await scan_for_prefix(prefix, timeout=60.0)
    if not found:
        log("Connect failed: no matching device found")
        return 1
    device, name = found
    log(f"Found {name}, connecting...")
    try:
        client = await connect(device)
    except Exception as e:
        log(f"Connect failed: {e}")
        return 1

    try:
        log("Connected, discovering services...")
        write_c, notify_c = find_chars(client)
        if notify_c is None or write_c is None:
            log(f"Missing characteristics! write={write_c} notify={notify_c}")
            return 1

        parser = F3Parser()
        current_idx = 0
        pending: asyncio.Event | None = None

        def on_notify(_sender, data):
            raw = bytes(data)
            if not raw:
                return
            log(f"RX raw: {hexd(raw)}")
            for r in parser.feed(raw):
                if r.type == 0x28:
                    log(f"  <- idx={r.idx} {r.raw}")
                    if r.idx == current_idx and pending is not None:
                        pending.set()
                else:
                    log(f"  <- frame type 0x{r.type:02x} (non-script)")

        await client.start_notify(notify_c, on_notify)
        log("Notifications enabled on FFE2")

        # Send online-mode handshake, then start querying.
        await write_char(client, write_c, ONLINE_MODE_FRAME)
        log(f"TX online_mode: {hexd(ONLINE_MODE_FRAME)}")
        await asyncio.sleep(0.5)

        for idx, script in enumerate(scripts, start=1):
            frame = script_frame(script, idx=idx, mode=1)
            log(f"TX [idx={idx}] {script}  ({len(frame)} bytes)")
            pending = asyncio.Event()
            current_idx = idx
            await write_char(client, write_c, frame)
            retries = 0
            while True:
                try:
                    await asyncio.wait_for(pending.wait(), timeout=2.0)
                    break
                except asyncio.TimeoutError:
                    if retries < 2:
                        retries += 1
                        log(f"  timeout, retry {retries} for idx={idx}")
                        await write_char(client, write_c, frame)
                    else:
                        log(f"  timeout, giving up idx={idx}")
                        break

        log("All queries done.")
        await disconnect(client)
        log("Disconnected: none")
        return 0
    finally:
        await disconnect(client)


async def query(
    scripts: list[str],
    prefix: str = DEFAULT_NAME_PREFIX,
    overall_timeout: float = 25.0,
) -> int:
    """Run the given expressions; returns process exit code."""
    try:
        return await asyncio.wait_for(_run(scripts, prefix), timeout=overall_timeout)
    except asyncio.TimeoutError:
        log("!! overall timeout")
        return 1


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    scripts = argv if argv else list(DEFAULT_SCRIPTS)
    try:
        return asyncio.run(query(scripts))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
