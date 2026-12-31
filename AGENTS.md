# AGENTS.md — Connecting to and controlling the mBot2 / CyberPi over Bluetooth

This file is the operational guide for agents working in this repository
(`/Users/ygrenzinger/work/code/mbot2`). The mBot2 is reachable **only over BLE**
on this setup (USB did not enumerate). Use the Python CLI tools in this repo
(managed with `uv`, BLE via `bleak`); they work on macOS, Linux and Windows.

For the full hardware/API/protocol reference, see [`SPEC.md`](./SPEC.md).
Recovered files from the robot are in [`retrieved/`](./retrieved).

---

## 1. Quick start

```bash
cd /Users/ygrenzinger/work/code/mbot2

# 1. Scan (no service filter; match name prefix Makeblock)
uv run ble_scan 8

# 2. Inspect GATT services/characteristics (optional)
uv run ble_probe Makeblock 8

# 3. Query live values (safe, read-only)
uv run cyberpi_ble "cyberpi.get_firmware_version()" \
               "cyberpi.get_name()" \
               "cyberpi.get_shield()" \
               "cyberpi.get_battery()" \
               "cyberpi.get_extra_battery()" \
               "cyberpi.led.get_bri()"

# 4. Execute Python in the raw MicroPython REPL
uv run repl_run "X = 1 + 1"

# 5. Read the result through live mode (raw REPL and live mode share globals)
uv run cyberpi_ble "X"
```

If a command cannot find or talk to the robot, see
[Common failures](#9-common-failures-and-fixes).

---

## 2. Device facts (this unit)

| Item | Value |
|---|---|
| BLE advertised name | `Makeblock_LEECE334309BA6` (prefix `Makeblock`) |
| macOS peripheral id | `A878D949-1B39-21F6-6439-0F6D2D891648` |
| GATT service | `0000ffe1-0000-1000-8000-00805f9b34fb` |
| Notify characteristic | `0000ffe2-0000-1000-8000-00805f9b34fb` |
| Write characteristic | `0000ffe3-0000-1000-8000-00805f9b34fb` |
| Firmware version (API) | `44.01.016` |
| MicroPython banner | `44.01.008-16-g7e26a976-dirty on 2025-11-14; ESP32 module with ESP32` |
| Device name / shield | `cyberpi` / `mbot2` |
| Battery readings observed | CyberPi 60 %, shield extra battery 0 % |
| LED brightness default | 30 |
| Active run file config | `run_file_name: main1.py`, `run_script_type: 1` |

**Connection rules**

- **Only one BLE central at a time.** Quit mBlock 5, the phone app, Thonny, or
  any other BLE tool before running these commands.
- The scan must use **no service filter** — the advertisement has
  `services=[]`; match by name prefix `Makeblock`.
- Connect → discover services → enable notifications on `FFE2` → write to
  `FFE3` (Write Without Response is supported and used).
- Notifications split frames arbitrarily; always reassemble by frame header and
  length, never by assuming one notification = one frame.
- BLE timing after a reboot/reset: wait ~5–10 seconds before reconnecting.
  `cyberpi_ble` has 2 s per-query timeout, 2 retries per query, and a 30 s
  overall timeout.

---

## 3. Tools

| Tool | Purpose / usage |
|---|---|
| `uv run ble_scan [seconds]` | Unfiltered BLE scan; prints `name | id=... | rssi=... | mfg=... | services=...` for each device. Default 10 s. Look for `Makeblock_*`. |
| `uv run ble_probe [namePrefix] [seconds]` | Connect to a device matching prefix (default `Makeblock`), print its GATT services/characteristics, and disconnect. |
| `uv run cyberpi_ble "<expr>" ["<expr>" ...]` | Connect, send the online-mode handshake, then evaluate each Python expression as a `type=0x28, mode=1` script frame and print `  <- idx=N {"ret":...}`. Logs TX/RX lines are noisy; filter with `grep '^  <- idx'`. Default queries if no args: battery, LED brightness, loudness. |
| `uv run repl_run '<code>'` or `uv run repl_run - < file.py` | Enter raw MicroPython REPL over BLE, execute `<code>`, print any raw REPL stdout/stderr (currently always empty), and **leave the device in raw REPL**. Supports multi-line input via stdin heredoc. `DEBUG_EXEC=1` prints raw TX/RX. |
| `uv run cyberpi_exec '<code>'` | Older raw-REPL runner. Sends Ctrl-B at the end (leaves raw REPL, triggers the MicroPython banner). Use `uv run repl_run` for normal work; use `cyberpi_exec` only if you need to exit raw REPL. |
| `uv run repl_test`, `uv run repl_probe` | Low-level raw REPL timing/diagnostic experiments. |
| `uv run python retrieve.py` | Fetch all target files from the robot via raw REPL hex + live-mode slices into `retrieved/`. Pass remote paths as arguments to fetch only some (e.g. `uv run python retrieve.py /flash/boot.py`). |
| `uv run python introspect.py` | Convenience wrapper for live-mode queries: `uv run python introspect.py "expr" ...` or `uv run python introspect.py dirs <attr> ...`. Uses `ast.literal_eval` to tolerate Python-literal firmware responses. |
| `retrieved/` | Local copies of `/flash` and `/original` text files. |
| `usb_watch.py` / `usb_watch.log` | Earlier USB enumeration attempt (no USB device appeared). Ignore for BLE work. |

**Setup:** the tools are Python modules in `tool/` (BLE via `bleak`). Run
`uv sync` once in the repo root; `uv run <tool>` then uses the project venv.
See [`docs/python-tools.md`](./docs/python-tools.md).

**Output parsing:** `cyberpi_ble` logs several lines per query (`TX [...]`,
`RX raw: ...`, `  <- idx=N <payload>`, `Disconnected: none`, `All queries done.`).
The response payload is after `  <- idx=N `. It is a Python-literal-ish object,
not strict JSON (`{"ret":...}` / `{"err":"..."}`; lists/dicts use single
quotes). Use a tolerant parser (`ast.literal_eval`) or regex for simple values.

Example filter:

```bash
uv run cyberpi_ble "cyberpi.get_battery()" 2>&1 | grep '^  <- idx'
# ->   <- idx=1 {"ret":60}
```

---

## 4. Protocol essentials (why the tools work)

All communication uses Makeblock `f3/f4` frames:

```
f3 [hdrcheck] [len_lo] [len_hi] [type] [mode] [idx_lo] [idx_hi] [data...] [cksum] f4
hdrcheck = ((datalen >> 8) + (datalen & 0xff) + 0xf3) & 0xff
datalen  = len(data) + 4                     (for script frames)
cksum    = (type + mode + idx_lo + idx_hi + sum(data)) & 0xff
```

- **Online handshake** (send after enabling notifications, wait ~0.5 s):
  `f3 f6 03 00 0d 00 01 0e f4`
- **Script frame**: `type=0x28`, `mode=1` (run with response) or `0` (no
  response), `data = [len_lo, len_hi] + utf8(python)`, `idx` = sequence number.
- **Response**: type `0x28`, mode `1`, echoed `idx`, payload
  `{"ret": <python repr>}` or `{"err":"<ExceptionName>"}`.

`uv run cyberpi_ble` does this for you. If you write a new client, mirror
`tool/ble_proto.py` (`F3Parser`, `script_frame`, online frame) rather than
improvising.

---

## 5. Using live mode (`uv run cyberpi_ble`)

Live mode evaluates Python expressions in the firmware's global namespace.

**Safe / useful queries**

```bash
uv run cyberpi_ble \
  "cyberpi.get_firmware_version()" \
  "cyberpi.get_battery()" \
  "cyberpi.get_extra_battery()" \
  "cyberpi.get_loudness('maximum')" \
  "cyberpi.get_bri()" \
  "cyberpi.led.get_bri()" \
  "cyberpi.timer.get()" \
  "cyberpi.get_acc('z')" \
  "cyberpi.get_roll()" \
  "cyberpi.controller.is_press('a')" \
  "cyberpi.joystick.get_x()"
```

**Assignments and shared globals**

```bash
uv run cyberpi_ble "FOO = 123" "FOO + 1"
```

**Introspection**

```bash
uv run cyberpi_ble "dir(cyberpi)" "dir(cyberpi.mbot2)" "dir(event)"
```

**Rules and pitfalls (verified on this firmware)**

1. **Do not do filesystem work in live mode.** `uos.getcwd()`,
   `uos.listdir('/')`, `uos.listdir('/flash')`, and `open(...)` caused BLE
   timeouts/disconnects. Do filesystem operations in raw REPL (`uv run repl_run`)
   and expose results as globals.
2. **`os` is not in the globals** — use `uos`.
3. **Long responses / special characters break the response:** strings
   containing raw newlines or quotes are not escaped by the firmware, and
   `cyberpi_ble`'s parser drops buffers > 4096 bytes. For anything
   non-trivial, hex-encode on the device and query `RH[off:off+800]` slices.
4. **Blocking scripts in mode 1 can time out.** `cyberpi_ble` retries a timed
   out script twice (identical frame), so non-idempotent blocking calls may run
   more than once. Use raw REPL for multi-step/blocking code.
5. Exceptions come back as `{"err":"AttributeError"}` / `{"err":"NameError"}`
   etc. with no traceback.
6. Motion commands can be issued from live mode too, but be careful (see
   [Safety](#10-safety)).

---

## 6. Using raw REPL (`uv run repl_run`)

The firmware exposes a MicroPython raw REPL over BLE after a specific entry
sequence (implemented in `tool/repl_run.py`): online frame → script frame
`global_objects.communication_o.enable_protocol(global_objects.communication_o.REPL_PROTOCOL_GROUP_ID)`
→ `\r\n` → Ctrl-C → Ctrl-A → wait for
`raw REPL; CTRL-B to exit\r\n>` → send code (8 bytes / 30 ms) → Ctrl-D.

### Basic use

```bash
uv run repl_run "import time; time.sleep(0.5)"
```

Multi-line code (recommended for anything complex):

```bash
uv run repl_run - <<'EOF'
import cyberpi, time
cyberpi.console.clear()
cyberpi.console.set_font(16)
cyberpi.console.println("Hello from raw REPL")
cyberpi.led.on(0, 255, 0, "all")
EOF
```

### Critical quirks

- **stdout/stderr are empty**: `print()`, `sys.stdout.write`,
  `sys.stderr.write`, exceptions — all produce nothing (`OK\x04\x04>`). Code
  still executes. Store results in globals and read them via live mode:
  ```bash
  uv run repl_run "RES = 6 * 7"
  uv run cyberpi_ble "RES"        # -> {"ret":42}
  ```
- **Shared globals**: raw REPL and live-mode evaluation use the same globals
  namespace. Verified `X=1` via `repl_run` then `uv run cyberpi_ble "X"` → 1.
- **Close files**: writes need an explicit `f.close()` (an unclosed
  `open(...).write(...)` read back as empty). Example:
  ```bash
  HEX=$(python3 -c 'print("import cyberpi\ncyberpi.led.on(0,255,0,\"all\")\n".encode().hex())')
  uv run repl_run "import binascii; f=open('/flash/__tmp.py','wb'); f.write(binascii.unhexlify('$HEX')); f.close()"
  ```
- **`repl_run` leaves the device in raw REPL.** That is fine: `cyberpi_ble`
  still works afterwards (it re-sends the online handshake, and the firmware
  continues to parse f3/f4 frames). Do not send Ctrl-B unless you want to exit
  raw REPL.
- **Use `uv run cyberpi_exec "pass"`** if you need to send Ctrl-B and return to the
  friendly REPL (prints the MicroPython banner).
- **After raw REPL use, the device may stay in REPL mode**:
  `cyberpi.makeblock.get_mp_mode()` returns `1`
  (`MP_MODE_REPEL_FRIENDLY`), and on this unit `machine.reset()` /
  `cyberpi.restart()` did **not** auto-run `/flash/main1.py`; they came back
  to friendly REPL. `cyberpi_ble` and `repl_run` still work. A cold power
  cycle (or reconnecting with mBlock) restores normal boot-script mode.
- **Entering raw REPL can occasionally fail at stage 4** (timing race). Retry;
  use `DEBUG_EXEC=1 uv run repl_run ...` to see raw RX/TX. After a full reset, wait
  ~10 s before reconnecting.
- Multi-line code via `uv run repl_run - <<'EOF' ... EOF` works reliably.

### Reading files over BLE (hex transfer)

```bash
uv run repl_run "import binascii; RH=binascii.hexlify(open('/flash/main1.py','rb').read()).decode(); RHLEN=len(RH)"
uv run cyberpi_ble "RHLEN" "RH[0:800]" "RH[800:1600]"
```

Hex survives the firmware's unescaped response format. Reassemble slices in
order and `bytes.fromhex(...)`. `retrieve.py` automates this (including
missing-chunk retries) for all files in its target list.

### Reading/writing and listing files

```python
# list
import uos
FLIST = str([str(x) for x in uos.listdir('/flash')])
```
then `uv run cyberpi_ble "FLIST"`.

```python
# delete / truncate
import uos
try:
    uos.remove('/flash/__tmp.py')
except Exception:
    pass
f = open('/flash/main1.py', 'wb')
f.close()
```

Always restore any user slot (`/flash/main1.py`–`main8.py`) you modify; they
were all empty (0 bytes) on this robot.

---

## 7. Filesystem & programs on this robot

```
/flash/boot.py        comment only (75 B)
/flash/_config.py     mBot2 calibration dict (117 B)
/flash/main1..8.py    user program slots (all 0 B originally)
/flash/factory1..8.py wrappers importing frozen factory.fac_mainN
/original/main1..8.py built-in mBlock5 demo programs (retrieved)
/music/*.mp3          built-in audio clips
/lib                  empty
```

Recovered copies are in `retrieved/flash/` and `retrieved/original/` (see
SPEC.md §14 for the demo list). **No user programs existed on the robot** —
all `/flash/main*.py` were empty.

### `programs/` compatibility requirement

Every Python program under `programs/` must be compatible with CyberPi
MicroPython (firmware 44.01.016 / MicroPython 44.01.008), not CPython.

- Only import modules available on the device: `cyberpi`, `mbot2`, `event`,
  `time`, `math`, `random`, `sys`, `uos`, `machine`, `binascii`, `ujson`,
  `threading`.
- Do not rely on CPython-only builtins or behaviour. Known example: the
  two-argument form `next(iterator, default)` crashes on this firmware
  (compiled without `MICROPY_PY_BUILTINS_NEXT2`); use an explicit loop instead.
- Prefer simple MicroPython-compatible syntax and verify APIs against
  `SPEC.md` and `retrieved/original/main*.py`.
- Host unit tests run under CPython with mocks and do not prove device
  compatibility. Uploads are checked twice before the slot is written:
  an offline static check (imports and known unsupported constructs, also
  run by `--dry-run`) and an on-device `compile()` check after staging the
  source in RAM. A failed check leaves the slot untouched.

### Running new code

- For new program uploads, use `uv run mbot upload programs/NAME.py --slot N`.
  Add `--backup` only if requested. Keep read-back verification enabled.
- **Immediate/ad-hoc:** `uv run repl_run` is the verified method. It runs in the
  firmware global namespace and talks to the same `cyberpi`/`mbot2`/`event`
  modules as uploaded programs.
- **Persistent program:** write the source to the active run file (check
  `cyberpi.config.current_config['run_file_name']`; currently `main1.py`) with
  `open(..., 'wb')`, `write(...)`, **`close()`**, then power-cycle/restart.
  mBlock uploads to `/flash/main.py` (firmware < 44.01.006) or
  `/flash/_xx_<project>.py` (>= 44.01.006).
- Caution: on this unit, after raw REPL sessions, soft reset/restart did not
  auto-start `/flash/main1.py`; a cold power cycle or mBlock reconnect is
  needed to return to normal standalone boot. Don't rely on `cyberpi.restart()`
  to launch a program.
- Generated mBlock programs import `event, cyberpi, time, random` (and
  `mbot2` for shield blocks) and use `@event.*` decorators. See
  `retrieved/original/main*.py` for working examples and SPEC.md §12 for
  templates.

---

## 8. Typical agent workflows

### A. Inspect robot state

```bash
cd /Users/ygrenzinger/work/code/mbot2
uv run ble_scan 6
uv run cyberpi_ble "cyberpi.get_firmware_version()" "cyberpi.get_name()" \
               "cyberpi.get_shield()" "cyberpi.get_battery()" \
               "cyberpi.get_extra_battery()" "cyberpi.led.get_bri()"
```

### B. Run a quick experiment with a result

```bash
uv run repl_run "import cyberpi; R = cyberpi.get_loudness('maximum')"
uv run cyberpi_ble "R"
```

### C. Read a file from the robot

```bash
uv run repl_run "import binascii; RH=binascii.hexlify(open('/flash/main1.py','rb').read()).decode(); RHLEN=len(RH)"
uv run cyberpi_ble "RHLEN" "RH[0:800]"
python3 - <<'PY'
# combine the hex slices you received, then:
# data = bytes.fromhex(hexstr)
PY
```

Or simply run `uv run python retrieve.py` to refresh `retrieved/`.

### D. Recover after an error/disconnect

Re-run `uv run cyberpi_ble ...` or `uv run repl_run ...`; each tool connects fresh. Wait
a few seconds if the device just reset. If a script left motors running:

```bash
uv run cyberpi_ble "cyberpi.mbot2.EM_stop('all')" "cyberpi.mbot2.motor_stop('all')"
```

If that does not respond, use raw REPL:

```bash
uv run repl_run "import mbot2; mbot2.EM_stop('all'); mbot2.motor_stop('all')"
```

---

## 9. Common failures and fixes

| Symptom | Fix |
|---|---|
| `Scanning for 'Makeblock' ...` then timeout | Robot off / out of range; another central connected; Bluetooth off. Run `uv run ble_scan 8` and check RSSI. |
| `Connect failed` / `Missing characteristics` | Ensure advertised name starts with `Makeblock`; the service is `FFE1` with `FFE2` notify and `FFE3` write. Retry after a few seconds. |
| `cyberpi_ble`: `timeout, retry N for idx=1` / `!! overall timeout` | Another BLE central holds the connection; device is booting after reset (wait 10 s); or previous scripts left firmware busy. Close mBlock/phone app, retry. |
| `cyberpi_ble` returns `{"err":"..."}` | Check spelling/attribute via `dir(cyberpi.*)`; ensure firmware supports it; check variable was set in shared globals. |
| Live query hangs/disconnects | Avoid `uos.*`/`open()` in live mode; avoid >4 KB payloads; hex-encode and slice. |
| `repl_run`: `timeout (stage=4)` | Timing race or busy board. Retry; wait after reset; set `DEBUG_EXEC=1` for details. |
| `repl_run`: timeout at stage 6 | Code is still running or raised an exception (exceptions are silent). A blocking/sleep loop can exceed the 25 s stage timeout; use `time.sleep` sparingly; reset/retry. |
| `repl_run` succeeds but no output | Expected: stdout/stderr are swallowed. Store results in globals and query with `cyberpi_ble`. |
| File appears empty after write | Close the file: `f=open(...); f.write(...); f.close()`. |
| Device no longer runs its stored program after raw REPL work | `get_mp_mode()` is 1 (friendly REPL). Power-cycle the robot or reconnect with mBlock. Live tools still work. |
| `machine.reset()` / `cyberpi.restart()` disconnect and next connect fails | Wait 5–10 s for reboot/re-advertise, then retry. |
| Confusing `get_bri()` values | `cyberpi.get_bri()` / `get_brightness()` = ambient light sensor (~0 in the dark); `cyberpi.led.get_bri()` = LED ring brightness (default 30). |

---

## 10. Safety

- **Motors move the robot.** Before any `mbot2.forward/backward/turn/straight/
  EM_*`/`motor_*`/`servo_*` command, make sure the robot is on the floor with
  clearance or lifted off the ground. Use small values and stop afterwards.
- **Stop commands:**
  ```bash
  uv run cyberpi_ble "cyberpi.mbot2.EM_stop('all')" "cyberpi.mbot2.motor_stop('all')"
  uv run repl_run "import mbot2; mbot2.EM_stop('all'); mbot2.motor_stop('all')"
  ```
- Do not leave the robot unattended while running movement scripts.
- Do not overwrite `/flash/boot.py`, `/flash/_config.py`, `/flash/factory*.py`,
  or `/original/*` without a backup; breaking boot files can make the robot
  unreachable. User slots are `/flash/main1.py`–`main8.py`; restore them after
  testing (currently empty).
- Keep note of battery: `cyberpi.get_battery()` (CyberPi) and
  `cyberpi.get_extra_battery()` (shield). Low battery can cause resets/disconnects.
- Only one BLE central at a time; disconnect other apps before using these
  tools.

---

## 11. Current device/workspace state (end of retrieval/probing session)

- Files retrieved to `retrieved/` with `retrieve.py`; no user programs found.
- Temporary test files created during probing (`/flash/__probe*.txt`,
  `/flash/main.py`, test content in `/flash/main1.py`) were removed; and
  `/flash/main1.py` was restored to 0 bytes. `/flash` listing matches the
  original.
- `cyberpi.makeblock.get_mp_mode()` currently reports `1` (friendly REPL) after
  raw-REPL use; a cold power cycle is recommended before using the robot
  standalone. Both `uv run cyberpi_ble` and `uv run repl_run` still work as documented.
- Config `run_file_name` remains `main1.py`; `repl_enable` is `0`.
