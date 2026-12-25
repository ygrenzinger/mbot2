"""repl_run.py — enter the CyberPi BLE raw REPL, execute Python source, and
leave the board in raw REPL mode (globals stay alive for later live-mode
queries). No stdout is captured because the firmware's print() is swallowed.

Port of repl_run.swift to Python + bleak (works on macOS, Linux, Windows).

Usage: uv run repl_run '<python code>' | uv run repl_run - < file.py
"""

from __future__ import annotations

import asyncio
import os
import sys

from .ble_proto import (
    DEFAULT_NAME_PREFIX,
    ONLINE_MODE_FRAME,
    REPL_MODE_SCRIPT,
    connect,
    disconnect,
    extract_repl_reply,
    find_chars,
    hexd,
    repl_reply_complete,
    scan_for_prefix,
    script_frame,
    write_char,
)

CHUNK = 8
CHUNK_DELAY = 0.03


def _eprint(s: str) -> None:
    sys.stderr.write(s + "\n")
    sys.stderr.flush()


class ReplTimeout(RuntimeError):
    pass


class ReplError(RuntimeError):
    pass


async def _run(code: str, prefix: str, debug: bool, state: dict) -> tuple[bytes, bytes]:
    found = await scan_for_prefix(prefix, timeout=60.0)
    if not found:
        raise ReplError("no matching device found")
    device, _name = found
    try:
        client = await connect(device)
    except Exception as e:
        raise ReplError(f"connect failed: {e}") from None
    try:
        write_c, notify_c = find_chars(client)
        if notify_c is None or write_c is None:
            raise ReplError("missing chars")

        buf = bytearray()
        done = asyncio.Event()
        result = {"out": b"", "err": b""}

        async def send(data):
            d = data.encode("utf-8") if isinstance(data, str) else bytes(data)
            if debug:
                _eprint(f"TX {hexd(d)}")
            await write_char(client, write_c, d)

        async def send_slow(data: bytes) -> None:
            for i in range(0, len(data), CHUNK):
                await send(data[i : i + CHUNK])
                if i + CHUNK < len(data):
                    await asyncio.sleep(CHUNK_DELAY)

        async def after_prompt() -> None:
            try:
                await send_slow((code + "\n").encode("utf-8"))
                await asyncio.sleep(0.2)
                await send(b"\x04")
                state["stage"] = 6
            except Exception:
                pass

        def on_notify(_sender, data) -> None:
            v = bytes(data)
            if not v:
                return
            buf.extend(v)
            text = buf.decode("utf-8", errors="replace")
            if debug:
                _eprint(f"RX stage={state['stage']} {text!r}")
            if state["stage"] == 4 and "raw REPL" in text and text.endswith(">"):
                state["stage"] = 5
                buf.clear()
                asyncio.create_task(after_prompt())
            elif state["stage"] == 6:
                raw = bytes(buf)
                if repl_reply_complete(raw):
                    state["stage"] = 9
                    if debug:
                        _eprint(f"REPL reply: {raw!r}")
                    out, err, _ok = extract_repl_reply(raw)
                    if out:
                        result["out"] = out
                    if err:
                        result["err"] = err
                    done.set()

        await client.start_notify(notify_c, on_notify)
        state["stage"] = 4

        async def entry_sequence() -> None:
            await asyncio.sleep(0.4)
            buf.clear()
            await send(ONLINE_MODE_FRAME)
            await asyncio.sleep(0.6)
            await send(script_frame(REPL_MODE_SCRIPT, idx=1))
            await asyncio.sleep(0.9)
            buf.clear()
            await send(b"\r\n")
            await asyncio.sleep(0.5)
            if state["stage"] == 4:
                buf.clear()
                await send(b"\x03\r\n")
            await asyncio.sleep(0.5)
            if state["stage"] == 4:
                buf.clear()
                await send(b"\x01")

        entry_task = asyncio.create_task(entry_sequence())
        try:
            await done.wait()
        finally:
            entry_task.cancel()
        return result["out"], result["err"]
    finally:
        await disconnect(client)


async def run_raw_repl(
    code: str,
    prefix: str = DEFAULT_NAME_PREFIX,
    debug: bool = False,
    timeout: float = 25.0,
) -> tuple[bytes, bytes]:
    """Execute ``code`` in the board's raw REPL; returns (stdout, stderr)."""
    state = {"stage": 0}
    try:
        return await asyncio.wait_for(_run(code, prefix, debug, state), timeout=timeout)
    except asyncio.TimeoutError:
        raise ReplTimeout(f"timeout (stage={state['stage']})") from None


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        sys.stderr.write("usage: repl_run '<python code>' | - < file\n")
        return 2
    if argv == ["-"]:
        code = sys.stdin.read()
    else:
        code = "\n".join(argv)
    debug = os.environ.get("DEBUG_EXEC") is not None
    try:
        out, err = asyncio.run(run_raw_repl(code, debug=debug))
    except ReplTimeout as e:
        _eprint(str(e))
        return 1
    except ReplError as e:
        _eprint(str(e))
        return 1
    except KeyboardInterrupt:
        return 130
    if out:
        sys.stdout.buffer.write(out)
        sys.stdout.buffer.flush()
    if err:
        sys.stderr.buffer.write(err)
        sys.stderr.buffer.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
