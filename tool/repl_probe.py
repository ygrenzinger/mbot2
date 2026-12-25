"""repl_probe.py — debugging tool: exercise CyberPi's BLE REPL step by step.

Port of repl_probe.swift to Python + bleak.
Usage: uv run repl_probe
"""

from __future__ import annotations

import asyncio

from .ble_proto import (
    DEFAULT_NAME_PREFIX,
    ONLINE_MODE_FRAME,
    REPL_MODE_SCRIPT,
    connect,
    disconnect,
    find_chars,
    hexd,
    scan_for_prefix,
    script_frame,
    write_char,
)


async def _run() -> int:
    found = await scan_for_prefix(DEFAULT_NAME_PREFIX, timeout=30.0)
    if not found:
        print("no device found")
        return 1
    device, name = found
    client = await connect(device)
    print(f"connected {name}", flush=True)
    try:
        write_c, notify_c = find_chars(client)
        if notify_c is None or write_c is None:
            print("missing characteristics")
            return 1

        async def tx(data) -> None:
            d = data.encode() if isinstance(data, str) else bytes(data)
            await write_char(client, write_c, d)
            print(f"TX {hexd(d)}  | {d.decode('utf-8', errors='replace')!r}", flush=True)

        def on_notify(_sender, data):
            v = bytes(data)
            if not v:
                return
            print(
                f"RX {hexd(v)}  | {v.decode('utf-8', errors='replace')!r}", flush=True
            )

        await client.start_notify(notify_c, on_notify)
        print("notify enabled", flush=True)

        async def after(delay: float, coro_fn) -> None:
            await asyncio.sleep(delay)
            try:
                await coro_fn()
            except Exception as e:
                print(f"(error at +{delay}: {e})", flush=True)

        async def say(msg: str) -> None:
            print(msg, flush=True)

        steps = [
            (0.4, lambda: tx(ONLINE_MODE_FRAME)),
            (1.0, lambda: tx(script_frame(REPL_MODE_SCRIPT, idx=1))),
            (2.0, lambda: say("--- normal repl test ---")),
            (2.0, lambda: tx("1+1\r\n")),
            (3.0, lambda: say("--- ctrl-c ---")),
            (3.0, lambda: tx("\x03")),
            (3.6, lambda: say("--- ctrl-a ---")),
            (3.6, lambda: tx("\x01")),
            (4.5, lambda: say("--- raw code slow ---")),
            (4.5, lambda: tx("print('abc')\r\n")),
            (5.2, lambda: say("--- ctrl-d ---")),
            (5.2, lambda: tx("\x04")),
            (6.5, lambda: say("--- ctrl-b ---")),
            (6.5, lambda: tx("\x02")),
            (8.0, lambda: say("--- done ---")),
        ]
        tasks = [asyncio.create_task(after(d, fn)) for d, fn in steps]
        await asyncio.sleep(8.1)
        for t in tasks:
            t.cancel()
        return 0
    finally:
        await disconnect(client)
        print("disconnected: none", flush=True)


def main(argv: list[str] | None = None) -> int:
    try:
        return asyncio.run(_run())
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
