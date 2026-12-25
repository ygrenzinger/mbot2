# Python tools (uv) — cross-platform BLE client

The tools in `tool/` implement the Makeblock `f3/f4` protocol on top of
[`bleak`](https://bleak.readthedocs.io), which supports macOS (CoreBluetooth),
Windows (WinRT) and Linux (BlueZ/D-Bus).

## Setup

Requires [uv](https://docs.astral.sh/uv/). From the repo root:

```bash
uv sync          # creates .venv, installs bleak + console scripts
```

`uv run <tool>` uses that environment automatically (re-syncing if needed).

## Usage

| Command | Purpose |
|---|---|
| `uv run ble_scan [seconds]` | Unfiltered BLE scan |
| `uv run ble_probe [prefix] [seconds]` | Dump GATT services/characteristics |
| `uv run cyberpi_ble "<expr>" ...` | Live-mode `f3/f4` queries |
| `uv run repl_run '<code>'` / `- < file.py` | Raw REPL runner (shared globals) |
| `uv run cyberpi_exec '<code>'` | Raw REPL runner (exits with Ctrl-B) |
| `uv run repl_probe` / `uv run repl_test` | Diagnostics |

The helpers `introspect.py` and `retrieve.py` invoke the Python modules
(`python -m tool.cyberpi_ble`, `python -m tool.repl_run`), so run them via
`uv run python introspect.py ...` and `uv run python retrieve.py`.

Programmatic use:

```python
import asyncio
from tool.cyberpi_ble import query
from tool.repl_run import run_raw_repl
from tool.cyberpi_exec import run_exec

asyncio.run(query(["cyberpi.get_battery()"]))
out, err = asyncio.run(run_raw_repl("X = 1 + 1"))
```

## Layout

| Module | Contents |
|---|---|
| `tool/ble_proto.py` | Shared protocol (`script_frame`, `F3Parser`, constants) and bleak transport helpers (scan by name prefix with no service filter, connect, char lookup, MTU-chunked write, raw-REPL reply parsing) |
| `tool/cyberpi_ble.py` | Live-mode query tool |
| `tool/repl_run.py` | Raw REPL entry + execute, leaves board in raw REPL |
| `tool/cyberpi_exec.py` | Raw REPL entry + execute, sends Ctrl-B at the end |
| `tool/ble_scan.py`, `tool/ble_probe.py` | Scan / GATT probe |
| `tool/repl_probe.py`, `tool/repl_test.py` | Diagnostics |

## Protocol notes

- **Scanning** uses no service UUID filter (the device advertisement has
  `services=[]`); devices are matched by advertised name prefix `Makeblock`.
- **Writes** are chunked to `max_write_without_response_size` (or
  `MTU - 3`), because Windows/Linux stacks enforce the 23-byte default MTU
  unless negotiated, unlike macOS. The firmware accepts streamed chunks on the
  BLE UART.
- **Timing** in `repl_run` / `cyberpi_exec` uses `CHUNK = 8` bytes,
  `CHUNK_DELAY = 0.03` s and an entry sequence of 0.4/0.6/0.9/0.5 s. These
  were tuned on macOS; notification latency differs per OS stack, so if the
  REPL entry sequence misses the prompt on Windows/Linux, adjust the delays in
  `entry_sequence()`.
- **Output lines** are `<- idx=N {"ret":...}` (or `{"err":"..."}`) for
  live-mode queries; `retrieve.py` / `introspect.py` parse that format.

## Platform notes

- **Linux**: user needs Bluetooth access (e.g. membership in the `bluetooth`
  group / D-Bus policy). **Windows**: Windows 10+ with a BLE-capable adapter.
  **Only one BLE central at a time** — close mBlock 5 / phone apps first.
