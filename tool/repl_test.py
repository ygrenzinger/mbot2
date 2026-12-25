"""repl_test.py — experiment with CyberPi raw REPL output channels.

Port of repl_test.swift to Python + bleak.
Usage: uv run repl_test
"""

from __future__ import annotations

import asyncio
import time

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

TESTS = [
    "import time; time.sleep(2)",
    "open('/flash/rp_x.txt','w').write('abc')",
    "print('print-test')",
]


async def _run() -> int:
    found = await scan_for_prefix(DEFAULT_NAME_PREFIX, timeout=30.0)
    if not found:
        print("no device found")
        return 1
    device, name = found
    client = await connect(device)
    print("connected", flush=True)
    t0 = time.monotonic()

    def since() -> float:
        return time.monotonic() - t0

    try:
        write_c, notify_c = find_chars(client)
        if notify_c is None or write_c is None:
            print("missing characteristics")
            return 1

        raw_buf = bytearray()

        async def tx(data) -> None:
            d = data.encode() if isinstance(data, str) else bytes(data)
            await write_char(client, write_c, d)
            print(f"TX {hexd(d)}", flush=True)

        def on_notify(_sender, data):
            v = bytes(data)
            if not v:
                return
            print(f"RX[+{since():.2f}] {hexd(v)}", flush=True)
            raw_buf.extend(v)

        await client.start_notify(notify_c, on_notify)
        print("notify enabled", flush=True)

        async def after(delay: float, coro_fn) -> None:
            await asyncio.sleep(delay)
            try:
                await coro_fn()
            except Exception as e:
                print(f"(error after {delay}s: {e})", flush=True)

        test_idx = 0

        async def next_test() -> None:
            nonlocal test_idx
            while True:
                if test_idx >= len(TESTS):
                    print("=== done ===", flush=True)
                    return
                code = TESTS[test_idx]
                print(f"\n===== TEST {test_idx}: {code} =====", flush=True)
                raw_buf.clear()
                await tx(code + "\n")
                await asyncio.sleep(0.3)
                print(f"sending ctrl-d at +{since():.2f}", flush=True)
                await tx("\x04")
                await asyncio.sleep(1.6)
                print("----- raw bytes -----", flush=True)
                print(hexd(bytes(raw_buf)), flush=True)
                print("----- text -----", flush=True)
                print(bytes(raw_buf).decode("utf-8", errors="replace"), flush=True)
                test_idx += 1

        # Timed entry sequence relative to notify-enabled.
        asyncio.create_task(after(0.4, lambda: tx(ONLINE_MODE_FRAME)))
        asyncio.create_task(after(1.0, lambda: tx(script_frame(REPL_MODE_SCRIPT, idx=1))))
        asyncio.create_task(after(2.0, lambda: tx("\x01")))
        asyncio.create_task(after(3.0, next_test))
        await asyncio.sleep(3.0 + len(TESTS) * 2.0 + 1.0)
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
