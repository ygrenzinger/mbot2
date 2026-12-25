"""ble_probe.py — connect to a device matching a name prefix and dump its GATT
services/characteristics (port of ble_probe.swift).

Usage: uv run ble_probe [namePrefix] [seconds]
"""

from __future__ import annotations

import asyncio
import sys

from .ble_proto import (
    DEFAULT_NAME_PREFIX,
    connect,
    disconnect,
    scan_for_prefix,
)


async def probe(prefix: str, seconds: float) -> int:
    print(f"Scanning for BLE devices named '{prefix}*'...", flush=True)
    found = await scan_for_prefix(prefix, timeout=seconds)
    if not found:
        print(f"Done. (no device matching '{prefix}*' found)")
        return 1
    device, name = found
    print(f"Found {name}, connecting...", flush=True)
    try:
        client = await connect(device)
    except Exception as e:
        print(f"Failed to connect: {e}")
        return 1

    print(f"Connected to {name} id={device.address}", flush=True)
    try:
        for service in client.services or []:
            print(f"Service {service.uuid}", flush=True)
            for c in getattr(service, "characteristics", []) or []:
                props = getattr(c, "properties", None) or []
                props_s = ",".join(str(p) for p in props)
                print(f"  Char {c.uuid} props={props_s}", flush=True)
                if "read" in {str(p).lower() for p in props}:
                    try:
                        val = bytes(await client.read_gatt_char(c))
                        ascii_ = val.decode("utf-8", errors="replace").replace("\n", "\\n")
                        print(f"  Value {c.uuid}: hex={val.hex()} ascii={ascii_}", flush=True)
                    except Exception as e:
                        print(f"  read error {c.uuid}: {e}", flush=True)
                if {"notify", "indicate"} & {str(p).lower() for p in props}:
                    def on_notify(_sender, data, _uuid=c.uuid):
                        d = bytes(data)
                        ascii_ = d.decode("utf-8", errors="replace").replace("\n", "\\n")
                        print(f"  Value {_uuid}: hex={d.hex()} ascii={ascii_}", flush=True)

                    try:
                        await client.start_notify(c, on_notify)
                    except Exception as e:
                        print(f"  notify error {c.uuid}: {e}", flush=True)
        await asyncio.sleep(min(seconds, 10.0))
    finally:
        await disconnect(client)
    print("Disconnected: none")
    print("Done.")
    return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    prefix = argv[0] if len(argv) > 0 else DEFAULT_NAME_PREFIX
    try:
        secs = float(argv[1]) if len(argv) > 1 else 10.0
    except ValueError:
        secs = 10.0
    try:
        return asyncio.run(probe(prefix, secs))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
