"""ble_scan.py — unfiltered BLE scan (port of ble_scan.swift).

Usage: uv run ble_scan [seconds]
Prints: name | id=... | rssi=... | mfg=... | services=... for each device.
Look for Makeblock_*.
"""

from __future__ import annotations

import asyncio
import sys
import time

from bleak import BleakScanner

from .ble_proto import advertisement_name


def _mfg_hex(adv) -> str:
    mfg = getattr(adv, "manufacturer_data", None) or {}
    if not mfg:
        return "-"
    parts = []
    for company_id, data in mfg.items():
        try:
            cid = int(company_id).to_bytes(2, "little").hex()
        except Exception:
            cid = ""
        parts.append(cid + bytes(data).hex())
    return "".join(parts)


async def scan(seconds: float) -> int:
    deadline = time.monotonic() + seconds
    seen: dict[str, str] = {}

    def on_detect(device, adv):
        name = advertisement_name(device, adv) or "(no name)"
        dev_id = str(device.address)
        if dev_id in seen:
            return
        services = list(getattr(adv, "service_uuids", None) or [])
        rssi = getattr(adv, "rssi", None)
        rssi_s = "" if rssi is None else str(rssi)
        line = (
            f"{name} | id={dev_id} | rssi={rssi_s} | mfg={_mfg_hex(adv)} | services={services}"
        )
        seen[dev_id] = line
        left = time.monotonic() - deadline  # negative, like Swift's timeIntervalSince(deadline)
        print(f"[{left:5.1f}s left] {line}", flush=True)

    print("Bluetooth powered on, scanning...", flush=True)
    scanner = BleakScanner(detection_callback=on_detect)
    await scanner.start()
    try:
        await asyncio.sleep(seconds)
    finally:
        try:
            await scanner.stop()
        except Exception:
            pass
    print(f"Scan done, {len(seen)} device(s) seen.")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        secs = float(argv[0]) if argv else 10.0
    except ValueError:
        secs = 10.0
    try:
        return asyncio.run(scan(secs))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
