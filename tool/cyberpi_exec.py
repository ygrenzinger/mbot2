"""cyberpi_exec.py — run Python code on CyberPi / mBot2 over BLE using the
MicroPython raw REPL exposed by the Makeblock BLE UART (FFE1/FFE2/FFE3).

Port of cyberpi_exec.swift to Python + bleak (works on macOS, Linux, Windows).

Usage:
  uv run cyberpi_exec 'print("hello from cyberpi")'
  uv run cyberpi_exec - < script.py        (read code from stdin)

Prints the raw REPL stdout/err, then exits.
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


class ExecTimeout(RuntimeError):
    pass


class ExecError(RuntimeError):
    pass


async def _run(code: str, prefix: str, debug: bool, state: dict) -> tuple[bytes, bytes]:
    found = await scan_for_prefix(prefix, timeout=60.0)
    if not found:
        raise ExecError("no matching device found")
    device, name = found
    try:
        client = await connect(device)
    except Exception as e:
        raise ExecError(f"connect failed: {e}") from None
    if debug:
        _eprint(f"[connected {name}]")
    try:
        write_c, notify_c = find_chars(client)
        if notify_c is None or write_c is None:
            raise ExecError("missing characteristics")

        buf = bytearray()
        done = asyncio.Event()
        result = {"out": b"", "err": b"", "raw": b""}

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
                await asyncio.sleep(0.3)
                await send(b"\x04")
                state["stage"] = 6
            except Exception:
                pass

        def finish(raw: bytes) -> None:
            state["stage"] = 7
            out, err, ok = extract_repl_reply(raw)
            if ok:
                result["out"] = out
                result["err"] = err
            else:
                result["out"] = raw
            done.set()

        def on_notify(_sender, data) -> None:
            v = bytes(data)
            if not v:
                return
            buf.extend(v)
            text = buf.decode("utf-8", errors="replace")
            if debug:
                _eprint(f"RX stage={state['stage']} {text!r}")
            stage = state["stage"]
            if stage == 4:
                if "raw REPL" in text and text.endswith(">"):
                    state["stage"] = 5
                    buf.clear()
                    asyncio.create_task(after_prompt())
            elif stage == 5:
                if text.endswith(">"):
                    buf.clear()
                    asyncio.create_task(after_prompt())
            elif stage == 6:
                raw = bytes(buf)
                if repl_reply_complete(raw):
                    finish(raw)

        await client.start_notify(notify_c, on_notify)
        if debug:
            _eprint("[notify enabled]")
        state["stage"] = 4

        async def entry_sequence() -> None:
            await asyncio.sleep(0.4)
            buf.clear()
            await send(ONLINE_MODE_FRAME)
            await asyncio.sleep(0.6)
            await send(script_frame(REPL_MODE_SCRIPT, idx=1))
            await asyncio.sleep(0.8)
            print("[repl mode requested]", flush=True)
            buf.clear()
            await send("\r\n")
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

        state["buf"] = bytes(buf)
        # Leave raw REPL (Ctrl-B), like the Swift tool.
        try:
            await send(b"\x02")
        except Exception:
            pass
        await asyncio.sleep(0.2)
        return result["out"], result["err"]
    finally:
        if debug:
            _eprint("[disconnected]")
        await disconnect(client)


async def run_exec(
    code: str,
    prefix: str = DEFAULT_NAME_PREFIX,
    debug: bool = False,
    timeout: float = 30.0,
) -> tuple[bytes, bytes]:
    """Run ``code`` on the board and return (stdout, stderr) from the raw REPL."""
    state: dict = {"stage": 0, "buf": b""}
    try:
        return await asyncio.wait_for(_run(code, prefix, debug, state), timeout=timeout)
    except asyncio.TimeoutError:
        msg = f"timeout (stage={state['stage']})"
        if debug:
            msg += f"\nbuf={state.get('buf', b'')!r}"
        raise ExecTimeout(msg) from None


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        sys.stderr.write("usage: cyberpi_exec '<python code>' | - < file\n")
        return 2
    if argv == ["-"]:
        code = sys.stdin.read()
    else:
        code = "\n".join(argv)
    debug = os.environ.get("DEBUG_EXEC") is not None
    try:
        out, err = asyncio.run(run_exec(code, debug=debug))
    except ExecTimeout as e:
        _eprint(str(e))
        return 1
    except ExecError as e:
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
