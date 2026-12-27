# Makeblock mBot2 / CyberPi — Programming & BLE Control Specification

For implementation-focused documentation, start with [docs/README.md](docs/README.md).
This document remains the detailed research reference.

This document describes the Makeblock **mBot2** robot (a **CyberPi** board with the
**mBot2 shield** attached), its on-device Python API, its filesystem, and the
Bluetooth Low Energy (BLE) protocols that can be used to control it from a
computer.

It is based on:

- live probing of the physical robot over BLE,
- reading the files stored on the robot (`/flash`, `/original`),
- the `makeblock` PyPI driver source (v0.1.8, generated from the device API),
- the mBlock 5 `cyberpi` (v1.1.38) and `mbot2` (v0.0.13) extension bundles.

Everything marked **verified** below was observed on the physical unit. Where a
behaviour could not be tested, it is explicitly marked **from vendor source**.

---

## Table of contents

1. [Device summary](#1-device-summary)
2. [Hardware and capabilities](#2-hardware-and-capabilities)
3. [BLE transport](#3-ble-transport)
4. [Wire protocols](#4-wire-protocols)
   - [4.1 `f3/f4` frames](#41-f3f4-frames)
   - [4.2 Live-mode evaluation](#42-live-mode-evaluation)
   - [4.3 Raw MicroPython REPL over BLE](#43-raw-micropython-repl-over-ble)
   - [4.4 mBlock MEOS upload protocol](#44-mblock-meos-upload-protocol)
5. [Filesystem and startup](#5-filesystem-and-startup)
6. [Python API: core `cyberpi` module](#6-python-api-core-cyberpi-module)
7. [Python API: display, LEDs, audio](#7-python-api-display-leds-audio)
8. [Python API: sensors, controller, events](#8-python-api-sensors-controller-events)
9. [Python API: mBot2 shield (`mbot2`)](#9-python-api-mbot2-shield-mbot2)
10. [Python API: networking and cloud](#10-python-api-networking-and-cloud)
11. [Python API: extension sensors and devices](#11-python-api-extension-sensors-and-devices)
12. [Program templates](#12-program-templates)
13. [Diagnostics and troubleshooting](#13-diagnostics-and-troubleshooting)
14. [Recovered programs and device inventory](#14-recovered-programs-and-device-inventory)
15. [References](#15-references)

---

## 1. Device summary

| Property | Value (this unit) |
|---|---|
| Product | Makeblock mBot2 (CyberPi + mBot2 shield) |
| BLE advertised name | `Makeblock_LEECE334309BA6` (matches `Makeblock_*`; observed MAC suffix `LEECE334309BA6`) |
| BLE peripheral id (macOS) | `A878D949-1B39-21F6-6439-0F6D2D891648` |
| BLE GATT service | `0000ffe1-0000-1000-8000-00805f9b34fb` |
| BLE notify characteristic | `0000ffe2-0000-1000-8000-00805f9b34fb` |
| BLE write characteristic | `0000ffe3-0000-1000-8000-00805f9b34fb` |
| Firmware | MicroPython banner: `MicroPython 44.01.008-16-g7e26a976-dirty on 2025-11-14; ESP32 module with ESP32` |
| `cyberpi.get_firmware_version()` | `44.01.016` |
| `cyberpi.get_name()` | `cyberpi` |
| `cyberpi.get_shield()` | `mbot2` |
| `cyberpi.get_ble()` | `Makeblock_LEECE334309BA6` |
| `cyberpi.get_mac_address()` | `ECE334309BA4` (Wi-Fi base MAC; BLE name suffix differs in last byte) |
| `cyberpi.get_language()` | `french` (no Chinese/English binaries on this unit) |
| Board config | `board_name: cyberpi`, `gui_mode: 1`, `wifi_launch: 1`, `repl_enable: 0` |
| Active user slot config | `run_file_name: main1.py`, `run_script_type: 1` |
| USB | Not enumerated on the test host; use BLE |

**Important:** only one BLE central may use the robot at a time. Close the
mBlock app, phone app, Thonny, or any other BLE client before connecting.

---

## 2. Hardware and capabilities

### CyberPi (main board)

| Subsystem | Details |
|---|---|
| MCU | ESP32 |
| Display | 128 × 128 colour screen, coordinate origin top-left, x/y in `0..127`; centre `(64, 64)` (seen in built-in sprites/games). `cyberpi.screen.render()` flushes sprite/background changes. |
| RGB LEDs | 5 addressable LEDs, `cyberpi.led.led_num == 5`; addressed `1..5` or `"all"`; brightness `0..100` (default 30). |
| Buttons | `A`, `B` (`cyberpi.controller.is_press('a'/'b')`, `get_count`, `reset_count`). |
| Joystick | 5-way: `up`, `down`, `left`, `right`, `middle` (centre press; `center` is accepted as an alias by `event.is_press`). `cyberpi.joystick.get_x()/get_y()`, `is_up/down/left/right()`; joystick directions are also read through `cyberpi.controller.is_press('up')` etc. |
| Motion sensor | 6-axis accelerometer + gyroscope: tilt/face/stand/shake/wave/clockwise/anticlockwise/freefall detection, `get_acc(axis)` (m/s²), `get_gyro(axis)` (°/s), `get_roll()`, `get_pitch()`, `get_yaw()` (degrees), `get_rotation(axis)` (integrated angle, °), `reset_rotation(axis)`, `reset_yaw()`, `get_shakeval()`, `get_wave_angle()`, `get_wave_speed()`. |
| Light sensor | `cyberpi.get_bri()`, `cyberpi.get_brightness()`, `cyberpi.light_sensor.get()` (0–100). Note: `cyberpi.led.get_bri()` is the LED brightness, not the light sensor. |
| Microphone | `cyberpi.get_loudness('maximum'|'average')` (0–100); audio recording. |
| Speaker | MP3/audio playback, recording playback, tones, notes, drum sounds, volume 0–100, tempo percent. Built-in `/music/*.mp3` clips. |
| Timer | `cyberpi.timer.get()` (float seconds), `cyberpi.timer.reset()`. |
| Wireless | Wi-Fi (station mode), BLE UART (used here), Wi-Fi broadcast/mesh/upload/cloud broadcasts, MQTT client. |
| Storage | Flash filesystem: `/flash`, `/original`, `/music`, empty `/lib`. |
| Other | `cyberpi.sprite()` graphics objects, canvas/screen, `cyberpi.sketch` turtle drawing, charts and tables, LED matrix and extension modules (see §11). |

### mBot2 shield

| Subsystem | Details |
|---|---|
| Encoder motors (drive wheels) | `EM1` = left wheel, `EM2` = right wheel, `ALL`/`all` = both. Closed-loop speed (RPM), power (%), turn-by-angle, angle readout/reset, autolock. |
| DC motors | `M1`, `M2`, `all` (usually for attachments). Power −100…100 %. |
| Servos | `S1`–`S4` (or `all`), angles 0–180°. Servo power is controlled via `servo_set/add/get/release`; `servo_drive(a1,a2,a3,a4)` sets all four. |
| LED strips | Ports `S1`, `S2` (or `all`), addressable LEDs (mBlock face panel defaults to 15 LEDs, block menus accept indices 1–36). `led_on`, `led_show`, `led_move`, `led_off`, `led_add_bri`, `led_set_bri`, `led_get_bri`. |
| Extension pins | `S1`, `S2` (and `all` for some helpers): `read_digital`, `write_digital`, `read_analog` (volts 0–5.0), `set_pwm(duty %, frequency Hz)`. |
| Battery | `cyberpi.get_battery()` (CyberPi battery %) and `cyberpi.get_extra_battery()` (shield battery %); both observed 0–100 ints. Charging / USB are separate hardware; the test unit was USB-less. |
| Calibration | `/flash/_config.py`: `{'mbot2_calibration_mark': '0000', 'mbot2_gyro_z_offset': 0, 'mbot2_use_cali_para': 0, 'mbot2_calibration_gain': 1.8}`. mBlock blocks expose `mbot2.set_auto()` (calibrate) and `mbot2.reset()` (reset parameters). |

### Python modules available on the device

```python
import cyberpi     # main board API
import mbot2       # mBot2 shield API; same object as cyberpi.mbot2
import event       # event decorators; same module as cyberpi.event
import time, math, random, sys, uos, machine, binascii, ujson, threading
```

Verified:
- `__import__('cyberpi')` → `<module 'cyberpi'>`
- `__import__('mbot2')` → `<module 'mbot2'>`
- `__import__('event')` → `<module 'event'>`
- `__import__('event') is cyberpi.event` → `True`
- `__import__('mbot2').forward is cyberpi.mbot2.forward` → `True`

Typical uploaded programs start with:

```python
import time, event, cyberpi
# and optionally: import mbot2
```

`cyberpi` is already imported by the firmware's `main` namespace in live-mode
evaluation, but uploaded programs and raw-REPL code must import what they use.
`os` is **not** in the global namespace; use `uos`. `open` is available.

---

## 3. BLE transport

The BLE interface is a Nordic-style UART bridge:

| Role | UUID |
|---|---|
| Service | `0000ffe1-0000-1000-8000-00805f9b34fb` |
| Notify (device → host) | `0000ffe2-0000-1000-8000-00805f9b34fb` |
| Write (host → device) | `0000ffe3-0000-1000-8000-00805f9b34fb` |

Discovery notes:

- The advertisement does **not** include the FFE1 service UUID
  (`services=[]` in scan output). Scan with **no service filter** and match the
  advertised name prefix `Makeblock` (or the full name / macOS peripheral id).
- Observed advertising name: `Makeblock_LEECE334309BA6`; RSSI varies (−45 to
  −76 dBm).
- Connect, discover services/characteristics, enable notifications on `FFE2`,
  then write to `FFE3`. The characteristic supports Write Without Response;
  the tools use `.withoutResponse` when available.
- Notifications arrive in arbitrary chunks; frames are often split across
  multiple notifications. Always reassemble by scanning for `0xF3` headers and
  using the length bytes rather than assuming one frame per notification.
- A response frame can exceed 4096 bytes (e.g. long lists or strings). The
  minimal `cyberpi_ble` parser caps frames at 4096; avoid returning data that
  large in one response (use hex chunks).

---

## 4. Wire protocols

### 4.1 `f3/f4` frames

Both live-mode evaluation and raw-REPL control use Makeblock/Halocode `f3/f4`
frames.

```
byte   0     1        2        3        4      5      6       7      ...    n-2    n-1
      f3  hdrcheck  len_lo  len_hi   type   mode   idx_lo  idx_hi  data...  cksum   f4
```

Definitions:

- `datalen` = number of bytes after the length field and before the checksum
  field = `len(data) + 4` for `type=0x28` script frames (`type`, `mode`,
  `idx_lo`, `idx_hi`, plus data).
- `hdrcheck = ((datalen >> 8) + (datalen & 0xff) + 0xf3) & 0xff`
- `len_lo = datalen & 0xff`, `len_hi = (datalen >> 8) & 0xff`
- `type = 0x28` (`TYPE_SCRIPT`), `0x0d` (`TYPE_ONLINE`), `0x29`
  (`TYPE_SUBSCRIBE`), `0x04`/`0x08` etc. for other services.
- `mode` (for script frames): `0` = run without response, `1` = run with
  response (JSON/Python-literal result frame), `3` = immediate response
  (used for `cyberpi.audio.stop` in mBlock), `2` = reset.
- `idx` = 16-bit sequence number, little-endian; echoed in the response.
- `cksum = (type + mode + idx_lo + idx_hi + sum(data)) & 0xff`
- Frame total length = `datalen + 6` bytes.

#### Online-mode handshake

After notifications are enabled, send the fixed online-mode frame:

```
f3 f6 03 00 0d 00 01 0e f4
```

Explanation: header `f3`, `hdrcheck f6 = (3 + 0xf3) & 0xff`, length `03 00`,
type `0d` (online), two index/mode bytes `00 01`, checksum `0e = 0d + 00 + 01`,
footer `f4`. In mBlock this is the "change to debug/online mode" command
(`0x0d 0x00 0x01`). The device's script engine accepts script frames after this
handshake. `cyberpi_ble` waits 0.5 s after sending it.

#### Script frame (`type=0x28`)

Python source (or an expression) is sent as UTF-8:

```
data  = [len(script) & 0xff, (len(script) >> 8) & 0xff] + utf8(script)
datalen = len(data) + 4
frame = [f3, hdr, len_lo, len_hi, 0x28, mode, idx_lo, idx_hi] + data + [cksum, f4]
```

Example: script `1+1` (3 bytes), `data = 03 00 31 2b 31`, `datalen = 9`,
`hdr = fc`, `frame = f3 fc 09 00 28 01 01 00 03 00 31 2b 31 ba f4` for
`mode=1`, `idx=1`. These bytes match `tool/ble_proto.py`; the exact vector has
not been freshly verified against hardware in this documentation revision.

Response frame from the device:

```
f3 [hdr] [len_lo] [len_hi] 28 [mode] [idx_lo] [idx_hi]
   [data_len_lo] [data_len_hi] <payload> [cksum] f4
```

For `mode=1`, the payload is a Python-literal object:

- normal return: `{"ret": <value>}` — e.g. `{"ret":60}`, `{"ret":"cyberpi"}`,
  `{"ret":['__class__', '__name__', ...]}` (list elements use single quotes),
  `{"ret":{0: 0, ...}}` (dict repr), booleans/floats as Python literals;
- exception during evaluation: `{"err":"AttributeError"}` (exception type name).

The payload is **not strict JSON**: strings inside lists/dicts use single quotes,
and newlines/quotes inside string values are not escaped. Parse it with a
Python-literal parser or treat string results carefully. For arbitrary data,
hex-encode on the device (see §4.3).

`cyberpi_ble` implements this live protocol; see §13 and `AGENTS.md` for usage.

### 4.2 Live-mode evaluation

Live mode is simply a `type=0x28, mode=1` script frame after the online
handshake. The firmware evaluates the Python code in its **global namespace**
and returns the value of the expression as described above.

Verified examples:

```
./cyberpi_ble "1+1"                          -> {"ret":2}
./cyberpi_ble "cyberpi.get_firmware_version()" -> {"ret":"44.01.016"}
./cyberpi_ble "cyberpi.get_battery()"        -> {"ret":60}
./cyberpi_ble "cyberpi.get_name()"           -> {"ret":"cyberpi"}
./cyberpi_ble "cyberpi.get_shield()"         -> {"ret":"mbot2"}
```

Rules and limitations (verified):

- The firmware does **not** provide `os` in globals; use `uos`.
- Live-mode calls that touch the filesystem directly (`uos.getcwd()`,
  `uos.listdir('/')`, `uos.listdir('/flash')`, `open(...)`) caused a BLE
  timeout/disconnect on this unit. Do filesystem work in raw REPL instead and
  expose results through globals.
- Any expression raising an exception returns `{"err":"<ExceptionName>"}`.
- Assignments are allowed (`X=1`) and persist in the global namespace.
- Blocking commands (e.g. `cyberpi.mbot2.straight(...)`? motion commands are
  handled by the script engine; a pure `time.sleep(5)` expression will exceed
  the 2 s client timeout) should be sent with care; the client retries an
  identical script on timeout, so avoid non-idempotent blocking scripts in
  mode 1.
- Long results can exceed the 4096-byte parser limit; strings with newlines or
  quotes corrupt the response framing. Use hex encoding and slice reads.
- mBlock uses script frames for both "live" blocks and programming; the
  `hidden`/online command table maps block opcodes to Python snippets.

### 4.3 Raw MicroPython REPL over BLE

The firmware can expose its MicroPython REPL on the same BLE UART. The working
sequence (implemented in `tool/repl_run.py`) is:

1. Connect and enable notifications on `FFE2`.
2. Wait ~0.4 s, send the online frame `f3 f6 03 00 0d 00 01 0e f4`.
3. Wait ~0.6 s, send a script frame (mode 1) with:
   ```python
   global_objects.communication_o.enable_protocol(global_objects.communication_o.REPL_PROTOCOL_GROUP_ID)
   ```
   (This is `HalocodePackData.repl_mode()` in the PyPI driver.)
4. Wait ~0.9 s, send `\r\n`; wait ~0.5 s; send Ctrl-C (`0x03`) + `\r\n`;
   wait ~0.5 s; send Ctrl-A (`0x01`).
5. Wait for the raw REPL prompt `raw REPL; CTRL-B to exit\r\n>`.
6. Send Python source terminated by `\n` in small chunks (8 bytes every 30 ms
   works reliably), wait ~0.2 s, then send Ctrl-D (`0x04`) to execute.
7. The raw REPL replies `OK <stdout> \x04 <stderr> \x04 >`.

Verified quirks of this firmware:

- **stdout and stderr are always empty** (`OK\x04\x04>`), even for `print()`,
  `sys.stdout.write`, `sys.stderr.write`, and raised exceptions. Code still
  executes. Timing was verified with `time.sleep(2)`.
- **Shared global namespace**: raw REPL and live-mode evaluation share the same
  globals. Verified: `./repl_run "ZZ=12345"` followed by
  `./cyberpi_ble "ZZ"` returns `{"ret":12345}`. This is the primary way to
  read results produced in raw REPL.
- Raw REPL can do filesystem operations reliably (`open`, `uos.listdir`,
  `uos.remove`, etc.); wrap writes with an explicit `close()` (see below).
- **File writes must be closed/flushed**: `open(path,'wb').write(data)` without
  `close()` appeared empty when read back immediately; `f = open(...);
  f.write(...); f.close()` persisted correctly (verified with
  `/flash/main1.py` readback and cleanup).
- **Ctrl-B** leaves raw REPL and produces the MicroPython banner/friendly-REPL
  prompt (`MicroPython 44.01.008-16-g7e26a976-dirty on 2025-11-14; ESP32 module
  with ESP32`).
- After a raw REPL session the firmware reports `cyberpi.makeblock.get_mp_mode()
  == 1` (`MP_MODE_REPEL_FRIENDLY`). `machine.reset()` and
  `cyberpi.restart()` from this state did not automatically start the user
  script on this unit (they returned to a friendly REPL; `get_mp_mode()`
  remained 1). A cold power cycle or reconnecting via mBlock is the reliable
  way to restore normal boot behaviour. The `cyberpi_ble` live tool still works
  while the device is in friendly REPL mode.
- Multi-line code is accepted by raw REPL when sent as a single block ending in
  Ctrl-D (`./repl_run - <<'EOF' ... EOF`).

#### Hex transfer pattern (binary-safe)

To read a file:

```python
# in raw REPL
import binascii
RH = binascii.hexlify(open('/flash/main1.py', 'rb').read()).decode()
RHLEN = len(RH)
```

Then over live mode (globals shared):

```bash
./cyberpi_ble "RHLEN" "RH[0:800]" "RH[800:1600]" ...
```

Hex characters survive the firmware's unescaped response formatting. Use
800-char slices (400 source bytes) to stay below the 4 KB parser limit. This is
exactly what `retrieve.py` does.

To write a file safely (hex input avoids quoting problems):

```python
import binascii
f = open('/flash/main1.py', 'wb')
f.write(binascii.unhexlify('<hex-encoded source or data>'))
f.close()
```

List the filesystem in raw REPL:

```python
import uos
FLIST = str([str(x) for x in uos.listdir('/flash')])
```

Then read `FLIST` via live mode.

### 4.4 mBlock MEOS upload protocol

mBlock 5 uploads files through the MEOS framing layer (from
`common/meoser.js`; **from vendor source**, not needed when using raw REPL):

- Frame wrapper: `f3 [hdrcheck] [len_lo] [len_hi] <content...> [cksum] f4`,
  with `hdrcheck = (0xf3 + len_lo + len_hi) & 0xff`,
  `cksum = sum(content) & 0xff`.
- File protocol id `1`, constant bytes `[0, 94]`, command id:
  - `HEAD = 1`: `[1,0,94,1,len_lo,len_hi, 0, size_le(4), xor_checksum(4), path_bytes]`
  - `BODY = 2`: `[1,0,94,2,len_lo,len_hi, offset_le(4), chunk_bytes]`,
    chunks of 80 bytes.
  - `DELETE = 3`: `[1,0,94,3,len_lo,len_hi, path_bytes]`
  - response cmd `240`, byte 9 is status: `0` success, `1` upload error,
    `240` file checksum error.
- File size is 4-byte little-endian; the checksum is a 4-byte XOR over every
  4-byte group of the file padded with zeros to a multiple of 4.
- `.py` upload content is UTF-8 encoded from the JavaScript string before
  chunking.

mBlock upload path rules (from the CyberPi extension `src/index.js`):

- firmware `< 44.01.006`: uploads to `/flash/main.py`
- firmware `>= 44.01.006`: uploads to `/flash/_xx_<projectName or main>.py`
  (UTF-8 bytes of the path; project name from the mBlock project)
- The CyberPi extension's REPL/debug helpers write config flags with
  `config.write_config("repl_enable", True/False)` and send raw online frames.

The upload path integration in mBlock does not appear to call a separate
"run file" command in the extension bundle; the firmware's `run_file_name` /
`run_script_type` config determines the boot script. For direct BLE deployment,
raw REPL execution is simpler and fully verified.

---

## 5. Filesystem and startup

### Directory layout (verified via raw REPL)

```
/
├── lib/                  (empty)
├── flash/
│   ├── boot.py           comment only:
│   │                     # This file is executed on every boot (including wake-boot from deepsleep)
│   ├── _config.py        mBot2 calibration dictionary (117 bytes)
│   ├── main1.py … main8.py    user program slots (all 0 bytes on this unit)
│   └── factory1.py … factory8.py  wrappers (118 bytes each) importing frozen factory modules
├── original/
│   └── main1.py … main8.py    built-in mBlock5 demo programs (CRLF line endings)
└── music/
    └── *.mp3             built-in audio clips (not retrieved; 70+ files)
```

### `/flash` files

- `boot.py` (75 bytes with CRLF):
  ```python
  # This file is executed on every boot (including wake-boot from deepsleep)
  ```
- `_config.py` (117 bytes):
  ```python
  {'mbot2_calibration_mark': '0000', 'mbot2_gyro_z_offset': 0, 'mbot2_use_cali_para': 0, 'mbot2_calibration_gain': 1.8}
  ```
- `factoryN.py` (N=1…8), each identical apart from the module name:
  ```python
  import sys
  if 'factory.fac_main1' in sys.modules:
      del sys.modules['factory.fac_main1']
  import factory.fac_main1
  ```
- `main1.py` … `main8.py`: user script slots, currently all empty (0 bytes).

### `/original` built-in programs

Retrieved copies are in `retrieved/original/` (raw sizes include CRLF):

| File | Size | Lines | Title / content |
|---|---:|---:|---|
| `main1.py` | 2535 B | 74 | **Magic recorder** / 神奇录音机 — record/play audio with joystick/A/B; `@event.is_press` handlers. |
| `main2.py` | 2045 B | 55 | **The Voice Show** / 光影音量柱 — loudness bar chart + LED brightness; uses `cyberpi.broadcast('消息1')` and `@event.receive('消息1')`. |
| `main3.py` | 2127 B | 81 | **Kaleidoscopes** / 万花尺 — `cyberpi.sketch` turtle drawing (triangles/pentagons etc.). |
| `main4.py` | 2728 B | 60 | **Trigonometric function line** / 流光溢彩 — sinusoidal RGB LED animation loop. |
| `main5.py` | 6775 B | 78 | **Find Green** — roll/pitch-controlled sprite game using `player.is_touch(score)` and `cyberpi.audio.play('score')`. |
| `main6.py` | 5699 B | 166 | Math quiz game — sprites, joystick up/down, `cyberpi.broadcast('get_score')` / `'wrong'`. |
| `main7.py` | 16589 B | 177 | Aircraft shooting game — `draw_pixels` sprites, `cyberpi.screen.render()`, joystick controls, collision checks, `cyberpi.controller.get_count('a')` fire button. |
| `main8.py` | 12675 B | 143 | **Shake it / Send gifts** — `cyberpi.wifi_broadcast.start()`, `@cyberpi.event.wifi_broadcast('giftShaken')`, sprite screens; `cyberpi.broadcast_and_wait('giftShaken')`. |

`main1..8.py` in `/original` are the built-in demo sources; `/flash/factoryN.py`
wrappers import frozen `factory.fac_mainN` equivalents. The `fact_script1..8`
display names in config are: `Voice-reactive Lights`, `Magical Record`,
`Rainbow Lights`, `Kaleidoscopes`, `Happy Counting`, `mBot2_line follow`,
`mBot2_obstacle avoidance`, `mBot2_joystick control`.

### Startup config

`cyberpi.config.current_config` (live dict, verified before cleanup):

```python
{
 'board_name': 'cyberpi', 'config_ver': 2, 'gui_mode': 1,
 'repl_enable': 0, 'restart_after_writing': None,
 'run_script_type': 1, 'run_script_idx': 2, 'run_file_name': 'main1.py',
 'wifi_launch': 1, 'espnow_channel': 6,
 'user_script1': 'Program1', ... 'user_script8': 'Program8',
 'fact_script1': 'Voice-reactive Lights', 'fact_script2': 'Magical Record',
 'fact_script3': 'Rainbow Lights', 'fact_script4': 'Kaleidoscopes',
 'fact_script5': 'Happy Counting', 'fact_script6': 'mBot2_line follow',
 'fact_script7': 'mBot2_obstacle avoidance', 'fact_script8': 'mBot2_joystick control',
}
```

Related constants/values:

- `cyberpi.config.CONFIG_FILE_PATH == '_config.py'` (the calibration file is
  `/flash/_config.py`; the runtime config is managed separately)
- `cyberpi.config.USER_SCRIPT == 'user_script'`,
  `cyberpi.config.FACTORY_SCRIPT == 'fact_script'`
- `cyberpi.config.ORIGINAL_CONFIG` mirrors the dict above (with
  `run_script_idx: 1` factory default).
- `cyberpi.config.get_restart_flag()` (read-only check) returned 1.
- `repl_enable` is 0 normally; mBlock's debug helper can set it to 1.

### Program lifecycle / deployment

- mBlock 5 generated programs import `event, cyberpi, time, random, math`
  (and `mbot2` if using shield blocks), register callbacks with `@event.*`
  decorators, and use `while True:` loops in the main/start handler or for
  continuous work.
- `@event.start` callbacks execute immediately when the decorator statement is
  reached; mBlock puts it after imports and variable setup.
- `cyberpi.broadcast()` / `@event.receive()` is an in-process event bus; it is
  separate from `wifi_broadcast` / `mesh_broadcast` / `cloud_broadcast`.
- For ad-hoc execution over BLE, use `repl_run` (raw REPL). It runs code in the
  firmware's global namespace and shares globals with `cyberpi_ble` live
  queries.
- To persist a program: write the source to the appropriate `/flash` file with
  `open(..., 'wb')`, `write`, **`close()`**, and restart the board. Use
  `cyberpi.config.current_config['run_file_name']` as the authoritative active
  slot (currently `main1.py`). The newer mBlock upload paths are
  `/flash/_xx_<project>.py`; older firmware uses `/flash/main.py`.
  On this test unit, after raw-REPL use, soft resets left the firmware in REPL
  mode (`get_mp_mode() == 1`) and did not auto-run `/flash/main1.py`; power
  cycle the robot or reconnect with mBlock if you need normal boot-script
  execution. Do not rely on `cyberpi.restart()` alone.

---

## 6. Python API: core `cyberpi` module

Notation: `opt` = optional; ranges are the documented UI ranges unless noted.
This section lists functions that are present in the generated on-device API
(`api_cyberpi_api.py` maps them to firmware calls) and/or verified by `dir()`.

### System and device info

| Function | Returns / notes |
|---|---|
| `cyberpi.get_firmware_version()` | `"44.01.016"` (this unit) |
| `cyberpi.get_name()` | `"cyberpi"` |
| `cyberpi.set_name(name)` | set device/BLE name |
| `cyberpi.get_mac_address()` | `"ECE334309BA4"` (this unit) |
| `cyberpi.get_ble()` | BLE name, `"Makeblock_LEECE334309BA6"` |
| `cyberpi.get_battery()` | CyberPi battery %, int (`60` observed) |
| `cyberpi.get_extra_battery()` | mBot2 shield battery %, int (`0` observed, no shield battery attached/reading) |
| `cyberpi.get_shield()` | `"mbot2"` (string identifying attached shield) |
| `cyberpi.get_language()` | language code (`"french"` observed; strings such as `"chinese"`, `"english"` checked by built-ins) |
| `cyberpi.get_brightness()` / `cyberpi.get_bri()` | ambient light sensor 0–100 (observed `0` in dim room) |
| `cyberpi.get_loudness(mode="maximum")` | microphone level 0–100; `mode` `"maximum"` (default) or `"average"` |
| `cyberpi.restart()` | restart firmware (see §4.3/§5 for REPL side effects) |
| `cyberpi.is_makex_mode(mode)` | `mode` `"auto"` (returns 0) or `"manual"` (returns 1) on this unit |
| `cyberpi.get_screen()` | returns Screen object (internal; use `cyberpi.screen`) |
| `cyberpi.stop_all()`, `cyberpi.stop_script()` | stop running scripts (firmware globals; `stop_script` is a `stop_thread` class) |

### Motion / attitude sensors (built into CyberPi)

| Function | Returns / notes |
|---|---|
| `cyberpi.is_tiltback()`, `is_tiltforward()`, `is_tiltleft()`, `is_tiltright()` | bool |
| `cyberpi.is_faceup()`, `is_facedown()` | bool |
| `cyberpi.is_stand()`, `is_handstand()` | bool (`is_handstand` present in vendor API list; `is_stand` in both) |
| `cyberpi.is_shake()` | bool |
| `cyberpi.is_waveup()`, `is_wavedown()`, `is_waveleft()`, `is_waveright()` | bool |
| `cyberpi.is_freefall()` | bool |
| `cyberpi.is_clockwise()`, `is_anticlockwise()` | bool |
| `cyberpi.get_shakeval()` | shake strength 0–100 |
| `cyberpi.get_wave_angle()` | wave direction (°) |
| `cyberpi.get_wave_speed()` | wave speed |
| `cyberpi.get_roll()`, `get_pitch()`, `get_yaw()` | degrees; e.g. roll=1, pitch=−1, yaw=0 when flat |
| `cyberpi.reset_yaw()` | zero yaw |
| `cyberpi.get_acc(axis)` | axis `'x'|'y'|'z'`, m/s²; observed `(0.1, 0.2, −9.5)` flat |
| `cyberpi.get_gyro(axis)` | angular velocity °/s; observed `(−1, 1, 0)` at rest |
| `cyberpi.get_rotation(axis)` | integrated rotation angle ° around axis `'x'|'y'|'z'` |
| `cyberpi.reset_rotation(axis="all")` | reset integrated angle; axis `'all'|'x'|'y'|'z'` |

Block helpers: tilt-up = `-cyberpi.get_pitch()`, tilt-down = `cyberpi.get_pitch()`,
tilt-left = `-cyberpi.get_roll()`, tilt-right = `cyberpi.get_roll()`,
clockwise = `-cyberpi.get_yaw()`, counterclockwise = `cyberpi.get_yaw()`.

### Controller (buttons + joystick press)

| Function | Notes |
|---|---|
| `cyberpi.controller.is_press(name)` | `name` ∈ `'a'`, `'b'`, `'up'`, `'down'`, `'left'`, `'right'`, `'middle'`; also `'any_direction'`, `'any_button'`, `'any'` (event module). Returns bool. |
| `cyberpi.controller.get_count(name)` | press counter since reset; names `'a'`, `'b'`, `'up'`, `'down'`, `'left'`, `'right'`, `'middle'` |
| `cyberpi.controller.reset_count(name)` | reset counter; also `'any_direction'`, `'any_button'` |

`controller_id_table` observed: `{'up':0, 'down':1, 'right':2, 'left':3, 'middle':4, 'a':1, 'b':0}`.

### Joystick

| Function | Notes |
|---|---|
| `cyberpi.joystick.get_x()`, `get_y()` | analog axes (observed 0 at rest) |
| `cyberpi.joystick.is_up()`, `is_down()`, `is_left()`, `is_right()` | bool |

### Timer and broadcast

| Function | Notes |
|---|---|
| `cyberpi.timer.get()` | seconds (float; e.g. `703.563`) |
| `cyberpi.timer.reset()` | reset to 0 |
| `cyberpi.broadcast(message)` | fire local broadcast; handlers use `@event.receive(message)` |
| `cyberpi.broadcast_and_wait(message)` | broadcast and wait for handlers |

---

## 7. Python API: display, LEDs, audio

### Console (text terminal)

| Function | Notes |
|---|---|
| `cyberpi.console.clear()` | clear screen (mBlock "clear display" block maps to this) |
| `cyberpi.console.print(text)` | print without newline |
| `cyberpi.console.println(text)` | print with newline |
| `cyberpi.console.set_font(size)` | `12`, `16`, `24`, `32` (pixels) |
| other methods present on device | `update`, `show`, `hide`, `set_data`, `add_data`, `style_config`, `set_text_max_len` (mostly internal) |

### Display / graphics

| Function | Notes |
|---|---|
| `cyberpi.display.clear()` | clear labels/display overlay (`console.clear()` clears the screen) |
| `cyberpi.display.off()` | turn display off |
| `cyberpi.display.set_brush(r=0, g=0, b=0)` | set drawing/label RGB colour |
| `cyberpi.display.set_title_color(r=0, g=0, b=0)` | title colour for chart pages |
| `cyberpi.display.rotate_to(angle)` | `-90`, `0`, `90`, `180` |
| `cyberpi.display.show_label(message, size, pos_or_x, y=0, index=None, new_flag=False)` | two call forms: `show_label(msg, size, "center")` with position string, or `show_label(msg, size, x, y)`; `index=` selects label slot |
| `cyberpi.display.label(message, size, x=0, y=0, new_flag=False)` | lower-level label draw |
| `cyberpi.display.show_label(..., "pos")` positions | `center`, `top_mid`, `bottom_mid`, `mid_left`, `mid_right`, `top_left`, `top_right`, `bottom_left`, `bottom_right` |
| `cyberpi.chart.set_name(name)` | chart title |
| `cyberpi.chart.clear()` | clear chart data |
| `cyberpi.linechart.add(value)` | add point to line chart |
| `cyberpi.linechart.set_step(step)` | horizontal spacing in pixels (default block value 5) |
| `cyberpi.barchart.add(value)` | add bar value |
| `cyberpi.table.add(row, col, text)` | row 1–5, column 1–3 (block menu shows rows 1–4/5, cols 1–3) |
| `cyberpi.background.fill(r, g, b)` | fill sprite/background canvas (128×128) |
| `cyberpi.screen.render()` | flush pending sprite/background drawing to the screen |
| `cyberpi.screen` | Screen object; observed attributes/methods: `fill`, `set_pixel`, `get_background_pixel`, `render`, `set_background_color`, `clean`, `get_color`, `max_x/min_x/...` (initially 0 before first use) |

### Sprites (`cyberpi.sprite()`)

`cyberpi.sprite()` creates a sprite object. Methods observed on the device and
used in the built-in demos:

- geometry/state: `show()`, `hide()`, `delete()`, `move_to(x, y)`,
  `move_x(dx)`, `move_y(dy)`, `set_position(x, y)`, `get_x()`, `get_y()`,
  `move_random()`, `set_rotation(angle)`, `rotate(angle)`, `get_rotation()`,
  `get_width()`, `get_height()`, `get_size()`, `set_size(size)`,
  `get_scale()`, `set_scale(...)`, `get_scale_x()`, `get_scale_y()`,
  `bring_to_front()`, `send_to_back()`, `set_z(...)`/`z_up()`/`z_down()`;
- appearance: `set_brush(r, g, b)`, `draw_text(text)`, `draw_pixels(list)`,
  `set_pixel(...)`, `draw_line`, `draw_circle`, `draw_rectangle`,
  `draw_triangle`, `draw_ellipse`, `draw_polyline`, `draw_path`,
  `draw_qrcode`, `set_align(align)`, `get_align()`, `set_fill(...)`,
  `set_antialiased(...)`, `set_texture(...)`, `get_texture()`,
  `set_stroke(...)`, `get_color()`;
- interaction: `is_touch(other_sprite)`, `set_x/set_y`, `set_size`, etc.

Notes: `set_align("center")`, `set_align("mid_left")`, `set_align("top_left")`;
sprite size is a percentage (built-in games use `set_size(150)`, `800`, etc.);
pixel list values are 24-bit RGB (e.g. `0x111111`, `0xffffff`, `0x2d600`).
After modifying sprites call `cyberpi.screen.render()`.

### Sketch (turtle drawing)

`cyberpi.sketch` has: `clear()`, `start()`, `end()`, `move_to(x, y)`,
`move(distance)`, `cw(angle)`, `ccw(angle)`, `set_angle(deg)`,
`set_speed(speed)`, `set_color(r, g, b)`, `set_size(size)`, `get_x()`,
`get_y()`, `pen_down()`, `pen_up()`, `circle(...)`, `heading()`,
`set_heading(...)`, `rotate/forward/backward`, etc. (see built-in
`original/main3.py`).

### RGB LED ring (CyberPi, 5 LEDs)

| Function | Notes |
|---|---|
| `cyberpi.led.on(r=0, g=0, b=0, id="all")` | `id` = `"all"` or `1..5`; RGB 0–255 |
| `cyberpi.led.off(id="all")` | turn off one/all |
| `cyberpi.led.show(color_string, offset=0)` | 5 space-separated colour names, e.g. `"red green blue yellow white"`. Names (from block mapping): `black`, `red`, `orange`, `yellow`, `green`, `cyan`, `blue`, `purple`, `white`; single-letter aliases `r,g,b,y,p,c,w,o,k` are present internally |
| `cyberpi.led.move(step=1)` | rotate pattern by `step` LEDs |
| `cyberpi.led.play(name)` | play LED animation until done: `rainbow`, `spoondrift`, `meteor_blue`, `meteor_green`, `flash_red`, `flash_orange`, `firefly` |
| `cyberpi.led.set_bri(brightness)` | 0–100 (default 30) |
| `cyberpi.led.add_bri(delta)` | adjust brightness by `delta` |
| `cyberpi.led.get_bri()` | current LED brightness (`30` observed) |
| `cyberpi.led.clear()` | clear pattern (present on device) |
| `cyberpi.led.led_num` | `5` |

Block-level colour conversion: the face-panel digit map is
`0=black, 1=red, 2=orange, 3=yellow, 4=green, 5=cyan, 6=blue, 7=purple, 8=white`.

### Audio

| Function | Notes |
|---|---|
| `cyberpi.audio.play(name)` | play clip asynchronously; `name` e.g. `'hi'`, `'score'`, `'prompt-tone'`, `'start'` (block passes names without extension; older hidden blocks pass `'hi.mp3'`). Returns immediately. |
| `cyberpi.audio.play_until(name)` | play and block until finished |
| `cyberpi.audio.play_tone(freq, t=None)` | tone at `freq` Hz for `t` seconds (if omitted continuous until stopped) |
| `cyberpi.audio.play_drum(type, beat)` | `type` ∈ `'snare'`, `'bass-drum'`, `'side-stick'`, `'crash-cymbal'`, `'open-hi-hat'`, `'closed-hi-hat'`, `'tambourine'`, `'hand-clap'`, `'claves'`; `beat` length |
| `cyberpi.audio.play_music(note, beat, type="piano")` | note MIDI value 0–132 (clamped by block), `beat` beats; default type `"piano"` (block calls with two args) |
| `cyberpi.audio.play_note(note, beat)` | alias-style note player |
| `cyberpi.audio.record()` | start recording from microphone |
| `cyberpi.audio.stop_record()` | stop recording |
| `cyberpi.audio.play_record()` | play recorded clip (async) |
| `cyberpi.audio.play_record_until()` | play recorded clip, blocking |
| `cyberpi.audio.set_vol(val)` | volume 0–100 (built-ins use 30/50) |
| `cyberpi.audio.add_vol(val)` | adjust volume |
| `cyberpi.audio.get_vol()` | current volume |
| `cyberpi.audio.set_tempo(pct)` | tempo percent (built-ins use 100) |
| `cyberpi.audio.add_tempo(pct)` | adjust tempo |
| `cyberpi.audio.get_tempo()` | current tempo |
| `cyberpi.audio.stop()` | stop audio |

Built-in audio clip names (mBlock dropdown list; `/music` contains the MP3s):
`hi, bye, yeah, wow, laugh, hum, sad, sigh, annoyed, angry, surprised, yummy,
curious, embarrassed, ready, sprint, sleepy, meow, start, switch, beeps,
buzzing, explosion, jump, laser, level-up, low-energy, prompt-tone, right,
wrong, ring, score, wake, warning, metal-clash, shot, glass-clink, inflator,
running-water, clockwork, click, current, wood-hit, iron, drop, bubble, wave,
magic, spitfire, heartbeat, load`.

---

## 8. Python API: sensors, controller, events

### Event module (`import event` / `cyberpi.event`)

Event handlers are registered by decorators. Each handler runs in its own
firmware thread (from vendor `event_manager.py`: `threading.Thread` per event).
Use `global` inside handlers to modify module-level state.

| Decorator | Trigger |
|---|---|
| `@event.start` | system launch; **runs immediately when the decorator is evaluated** |
| `@event.is_press(name)` | button/joystick press; `name` ∈ `'a'`, `'b'`, `'up'`, `'down'`, `'left'`, `'right'`, `'middle'` (`'center'` normalised), `'any_direction'`, `'any_button'`, `'any'`. Fires once on false→true transition. |
| `@event.is_shake` | shake |
| `@event.is_tiltleft`, `is_tiltright`, `is_tiltforward`, `is_tiltback` | tilt attitude |
| `@event.is_faceup`, `is_facedown` | screen up/down |
| `@event.is_stand` | upright |
| `@event.is_clockwise`, `is_anticlockwise` | rotation gesture |
| `@event.is_freefall` | free fall |
| `@event.is_waveup`, `is_wavedown`, `is_waveleft`, `is_waveright` | wave gestures |
| `@event.greater_than(threshold, source)` | source ∈ `'light_sensor'`, `'microphone'`, `'shake_val'`, `'timer'`; fires once when value rises above threshold |
| `@event.smaller_than(threshold, source)` | same sources; fires once when value falls below threshold |
| `@event.receive(message)` | local `cyberpi.broadcast(message)` / `broadcast_and_wait(message)` |
| `@event.wifi_broadcast(message)`, `@event.mesh_broadcast(message)` | Wi-Fi/mesh broadcast with matching key; also used as `@cyberpi.event.wifi_broadcast('giftShaken')` (built-in main8) |
| `@event.cloud_broadcast(message)` | cloud broadcast message |
| `@event.upload_broadcast(message)` | upload-mode broadcast (present in module) |
| `@event.is_makex_state('auto'|'manual')` | MakeX mode state |

Boolean decorators are used **without parentheses**:
```python
@event.is_shake
def on_shake():
    ...
```
`is_press` and threshold decorators return a decorator, so they take arguments:
```python
@event.is_press('a')
def on_a():
    ...

@event.greater_than(50, 'light_sensor')
def on_bright():
    ...
```

The module also exposes `event.keyboard_pressed` and `event.green_flag_click`
(mBlock stage helpers) and `event.is_function` in `dir(event)` on this unit.

Trigger semantics (vendor `event_manager.py`):

- `TRIGGER_ONCE_BY_VALUE_TRUE = 2`: fires once on false→true transition.
- `TRIGGER_ONCE_BY_VALUE_LARGER = 4` / `SMALLER = 6`: fires once when the
  comparison becomes true, resets when false again.
- `TRIGGER_ALWAYS_WITH_NOT_NONE = 10` for broadcast events.
- `@event.start` uses `EVE_SYSTEM_LAUNCH` and triggers at registration.

Built-in examples of the event API (`retrieved/original/main1.py`,
`main2.py`, `main8.py`) are the best reference for real syntax.

### Extension sensor objects (built into CyberPi firmware)

These are available as `cyberpi.<object>` and correspond to mBlock extension
blocks (often with a port/`index` selector, default 1). Signatures below are
from `api_cyberpi_api.py` (**from vendor source**) unless noted:

| Object | Methods |
|---|---|
| `cyberpi.button` | `is_press(index=1)`, `get_count(index=1)`, `reset_count(index=1)` |
| `cyberpi.angle_sensor` | `get(index=1)`, `reset(index=1)`, `get_speed(index=1)`, `is_clockwise(index=1)`, `is_anticlockwise(index=1)` |
| `cyberpi.slider` | `get(index=1)` |
| `cyberpi.light_sensor` | `get(index=1)` |
| `cyberpi.sound_sensor` | `get(index=1)` |
| `cyberpi.ultrasonic` | `get(index=1)` (distance) |
| `cyberpi.ranging_sensor` | `get(index=1)` |
| `cyberpi.pir` | `is_detect(index=1)`, `get_count(index=1)`, `reset_count(index=1)` |
| `cyberpi.multi_touch` | `is_touch(ch='any', index=1)`, `set(level='middle', index=1)`, `reset(level='middle', index=1)` |
| `cyberpi.dual_rgb_sensor` | `get_red/get_green/get_blue(ch=1, index=1)`, `is_color(color='white', ch=1, index=1)`, `get_light(ch=1, index=1)`, `get_gray_level(ch=1, index=1)`, `set_led(color='white', index=1)`, `off_led(index=1)` |
| `cyberpi.motion_sensor` | `is_tiltleft/right/up/down(index=1)`, `is_faceup/facedown(index=1)`, `is_shake(index=1)`, `get_shakeval(index=1)`, `get_accel(axis, index=1)`, `get_gyro(index=1)`, `get_roll/pitch/yaw(index=1)`, `get_rotation(index=1)`, `reset_rotation(index=1)` |
| `cyberpi.quad_rgb_sensor` | `get_line_sta(index=1)`, `get_offset_track(index=1)`, `is_line(ch, index=1)`, `is_background(ch, index=1)`, `is_color(color='white', ch=1, index=1)`, `get_red/green/blue/gray(ch, index=1)`, `get_color(ch, index=1)`, `get_color_sta(ch, index=1)`, `get_light(ch, index=1)`, `reset(index=1)`, `set_led_on(id, color='white', index=1)`, `set_led(color='white', index=1)`, `set_led_off(id, index=1)`, `off_led(index=1)`, `set_line(index=1)`, `set_background(index=1)`, `set_line_mode(mode=1, index=1)` |
| `cyberpi.soil_sensor` | `get(index=1)` |
| `cyberpi.temp_sensor` | `get(index=1)` |
| `cyberpi.humiture` | `get_humidity(index=1)`, `get_temp(index=1)` |
| `cyberpi.mq2` | `is_detect(level='high', index=1)`, `get(index=1)` |
| `cyberpi.flame_sensor` | `is_detect(index=1)`, `get(index=1)` |
| `cyberpi.magnetic_sensor` | `is_detect(index=1)`, `get_count(index=1)`, `reset_count(index=1)` |
| `cyberpi.led_matrix` | `show(image='hi', index=1)`, `show_at(image, x=0, y=0, index=1)`, `print(message, index=1)`, `print_until_done(message, index=1)`, `print_at(message, x=0, y=0, index=1)`, `on(x=0, y=0, index=1)`, `off(x=0, y=0, index=1)`, `toggle(x=0, y=0, index=1)`, `get(x=0, y=0, index=1)`, `clear(index=1)` |
| `cyberpi.rgb_led` | `on(r=0, g=0, b=0, index=1)`, `off(index=1)`, `set_red/green/blue(val, index=1)`, `add_red/green/blue(val, index=1)`, `get_red/green/blue(index=1)` |
| `cyberpi.led_driver` | `on(r=0, g=0, b=0, id='all', index=1)`, `off(id='all', index=1)`, `set_red/green/blue(val, id='all', index=1)`, `add_red/green/blue(val, id='all', index=1)`, `set_mode(mode='steady', index=1)`, `show(color, index=1)` |
| `cyberpi.servo_driver` | `set(angle, index=1)`, `add(angle, index=1)`, `get(index=1)`, `get_load(index=1)`, `release(index=1)` |
| `cyberpi.motor_driver` | `set(power, index=1)`, `add(power, index=1)`, `get(index=1)`, `get_load(index=1)`, `stop(index=1)` |
| `cyberpi.speaker` | `mute(index=1)`, `stop(index=1)`, `set_vol(volume, index=1)`, `add_vol(vol, index=1)`, `get_vol(index=1)`, `play_tone(frq, t=None, index=1)`, `play_music(name, index=1)`, `play_music_until_done(name, index=1)`, `is_play(index=1)` |
| `cyberpi.ultrasonic2` | `get(index=1)`, `led_show(bri_1, bri_2=0, ..., bri_8=0, index=1)`, `set_bri(led_bri, id, index=1)`, `add_bri(led_bri, id, index=1)`, `get_bri(id, index=1)`, `play(emotion, index=1)` |
| `cyberpi.science` | `pir_is_active(index=1)`, `flame_is_active(index=1)`, `flame_get(index=1)`, `soil_get(index=1)`, `soil_get_resistance(index=1)`, `soil_get_adc_value(index=1)`, `mq2_is_active(index=1)`, `mq2_get(index=1)`, `mq2_on(threshold, index=1)`, `mq2_off(index=1)`, `touch_is_active(index=1)`, `touch_get_resistance(index=1)`, `humiture_get_temp(index=1)`, `humiture_get_humidity(index=1)`, `compass_get(axis, index=1)`, `compass_get_angle(index=1)`, `compass_reset(switch, index=1)`, `compass_is_active(index=1)`, `atmos_get(index=1)`, `atmos_get_altitude(index=1)` |
| `cyberpi.smart_camera` | `get_count(index=1)`, `reset_count(index=1)`, `set_mode(mode='color', index=1)`, `learn(sign=1, t='until_button', index=1)`, `detect_sign(sign, index=1)`, `detect_sign_location(sign, location, index=1)`, `get_sign_x/y/wide/hight(sign, index=1)`, `open_light(index=1)`, `close_light(index=1)`, `reset(index=1)`, `detect_label(label, index=1)`, `get_label_x(label, index=1)`, `get_label_y(sign, index=1)`, `detect_cross(index=1)`, `get_cross_x/y(index=1)`, `get_cross_road(index=1)`, `get_cross_angle(sn=1, index=1)`, `set_line(mode='black', index=1)`, `get_vector_start_x/y(index=1)`, `get_vector_end_x/y(index=1)`, `set_vector_angle(angle, index=1)`, `get_vector_angle(index=1)`, `set_kp(kp, index=1)`, `get_sign_diff_speed(sign, axis, axis_val, index=1)`, `get_label_diff_speed(label, axis, axis_val, index=1)`, `get_follow_vector_diff_speed(index=1)`, `is_lock_sign(sign, axis, axis_val, index=1)`, `is_lock_label(sign, axis, axis_val, index=1)` |
| `cyberpi.pocket` | Pocket shield API: `motor_add/set/get/drive/stop`, `servo_add/set/get/release/drive`, `led_on/show/move/off/add_bri/set_bri/get_bri`, `read_digital/write_digital/read_analog/set_pwm` (same shapes as `mbot2`) |

---

## 9. Python API: mBot2 shield (`mbot2`)

Use `import mbot2` or `cyberpi.mbot2` (identical module object). Block-generated
Python for mBot2 uses `mbot2.<func>(...)` with `import mbot2`.

### Port naming

From live `cyberpi.mbot2.port_table`:

```python
{0:0, 1:1, 2:2, 3:3, 4:4,
 'ALL':0, 'all':0, 'em2':2, 'EM1':1, 'EM2':2,
 'S1':1, 's1':1, 'S2':2, 's2':2, 'S3':3, 's3':3, 'S4':4, 's4':4,
 'M1':1, 'm1':1, 'M2':2, 'm2':2}
```

`pwm_port_table` additionally maps `'all':0, 'ALL':0, 'S1':1, 'S2':2` (S3/S4
also numerically map but the mBlock pin menu exposes only S1/S2 for pins).
Ports are case-insensitive on this firmware for the names shown. Ports:
- encoder motors: `"EM1"` (left wheel), `"EM2"` (right wheel), `"ALL"`/`"all"`
- DC motors: `"M1"`, `"M2"`, `"all"`
- servos: `"S1"`–`"S4"`, `"all"`
- LED strips: `"S1"`, `"S2"`, `"all"`
- extension pins: `"S1"`, `"S2"` (digital/analog/PWM)

### Chassis / motion (blocking helpers)

| Function | Arguments / units | Notes |
|---|---|---|
| `mbot2.forward(speed=50, t="null")` | `speed` in RPM (block label: "at [POWER] RPM"); `t` seconds optional | Drive forward; with `t` runs for that time then stops; without `t` runs continuously. Block calls `mbot2.forward(POWER, TIME)` or `mbot2.forward(POWER)`. |
| `mbot2.backward(speed=50, t="null")` | same | Drive backward. |
| `mbot2.turn_left(speed=50, t="null")` | same | Turn in place left. |
| `mbot2.turn_right(speed=50, t="null")` | same | Turn in place right. |
| `mbot2.straight(distance, speed=50)` | `distance` cm (signed; negative = backward), `speed` RPM default 50 | Drive straight for a distance using encoders/gyro. mBlock turns inches into cm by multiplying by 2.54 and uses the signed value; "backward" passes `-distance`. |
| `mbot2.turn(angle, speed=50)` | `angle` degrees, `speed` RPM default 50 | Rotate in place by angle. mBlock's `cw` option emits `mbot2.turn(-ANGLE)` and `ccw` emits `mbot2.turn(ANGLE)`. |
| `mbot2.drive_speed(EM1_speed, EM2_speed)` | RPM each | Set both encoder motors' speeds (differential drive). |
| `mbot2.drive_power(EM1_power, EM2_power)` | % each | Set both encoder motors' power. |
| `mbot2.EM_set_speed(speed, port)` | RPM, port `EM1/EM2/ALL` | Closed-loop speed set. `speed=0` equivalent to stop in blocks. |
| `mbot2.EM_set_power(power, port)` | %, port | Open-loop power set. |
| `mbot2.EM_turn(angle, speed, port)` | angle °, speed RPM, port | Rotate motor by given angle (block default 180°, 50 RPM, `ALL`). |
| `mbot2.EM_stop(port="all")` | port | Stop encoder motor(s). |
| `mbot2.EM_get_angle(port)` | port | Accumulated angle in degrees (relative to last reset). |
| `mbot2.EM_get_speed(port)` | port | Current speed (RPM). |
| `mbot2.EM_get_power(port)` | port | Current power (%). |
| `mbot2.EM_reset_angle(port)` | port | Reset accumulated angle to 0. |
| `mbot2.EM_lock(is_lock, port)` | `is_lock` truthy (`1`/`0`/`True`/`False`), port | Enable/disable autolock (holding position when stopped). mBlock emits `mbot2.EM_lock(1, "ALL")` / `0`. |
| `mbot2.set_auto()` | — | "Calibrate chassis parameters" block. |
| `mbot2.reset()` | — | "Reset chassis parameters" block. |

### DC motors

| Function | Arguments | Notes |
|---|---|---|
| `mbot2.motor_set(power, port)` | power −100…100 %, port `M1/M2/all` | Set motor power; block `mbot2.motor_set(50, "all")`. |
| `mbot2.motor_add(power, port)` | delta %, port | Change power by delta; block `mbot2.motor_add(10, "all")`. |
| `mbot2.motor_drive(power1, power2)` | %, % | Set M1/M2 powers simultaneously. |
| `mbot2.motor_get(port)` | port `M1/M2` | Read output power (%) |
| `mbot2.motor_stop(port)` | port | Stop motor(s). |

### Servos

| Function | Arguments | Notes |
|---|---|---|
| `mbot2.servo_set(angle, port)` | angle 0–180°, port `S1..S4/all` | Set servo angle; `servo_set(0, port)` is "back to zero position". |
| `mbot2.servo_add(angle, port)` | delta °, port | Increase angle by delta. |
| `mbot2.servo_drive(angle1, angle2, angle3, angle4)` | four angles | Set S1–S4 simultaneously. |
| `mbot2.servo_get(port)` | port `S1..S4` | Current angle (°). |
| `mbot2.servo_release(port)` | port | Release servo (drop torque). |

### LED strips (port S1/S2)

| Function | Arguments | Notes |
|---|---|---|
| `mbot2.led_on(r, g=0, b=0, id="all", port="all")` | RGB 0–255, `id` = `"all"` or 1..36, port `"all"`, `"S1"`, `"S2"` | Set an LED (or all) to RGB; block `mbot2.led_on(r, g, b, id, "S1")`. |
| `mbot2.led_show(color, port)` | `color` = space-separated colour names, port | Set whole strip; mBlock maps face-panel digits 0–8 to `black, red, orange, yellow, green, cyan, blue, purple, white` and passes e.g. `"red green blue ..."`. The face-panel default has 15 LEDs; the block menu exposes LED indices up to 36. |
| `mbot2.led_move(step, cycle, port)` | step, cycle, port | Roll the LED pattern by `step` LEDs; `cycle` times. |
| `mbot2.led_off(id="all", port="all")` | id, port | Turn off one/all LEDs (API default port in PyPI wrapper is 1; use explicit `"S1"`/`"S2"`/`"all"`). |
| `mbot2.led_add_bri(brightness, port)` | brightness % delta, port | Adjust strip brightness. |
| `mbot2.led_set_bri(brightness, port)` | 0–100 %, port | Set strip brightness (default observed 30). |
| `mbot2.led_get_bri(port)` | port | Current strip brightness (observed 30 for S1/S2). |
| `mbot2.led.led_num` | attribute | `5` in the legacy `mbot2.led` object (used internally; strip length is defined by the LED strip hardware/face panel). |

### Extension pins (S1/S2)

| Function | Arguments | Notes |
|---|---|---|
| `mbot2.read_digital(port)` | port | 0/1; block also exposes "pin is high?" as boolean on the same call. |
| `mbot2.write_digital(val, port)` | `val` 0/1, port | Set digital output. |
| `mbot2.read_analog(port)` | port | Voltage in volts (0–5.0); block rounds to 1 decimal, e.g. `round(mbot2.read_analog("S1"), 1)`. |
| `mbot2.set_pwm(duty, frequency, port)` | `duty` 0–100 %, `frequency` ∈ {2000, 1000, 500, 200, 100, 50, 20, 10, 5, 2} Hz, port | Analog/PWM output; block `mbot2.set_pwm(50, 2000, "S1")`. |

### Differential-drive details from mBlock blocks

- The "moves forward/backward/turns left/turns right at [POWER] RPM for [TIME] s"
  block generates `mbot2.forward/backward/turn_left/turn_right(power, time)`.
- The continuous version generates `mbot2.forward(power)` etc.; a power of
  `0` is special-cased by mBlock to `mbot2.EM_stop("all")` for the continuous
  block.
- The "encoder motor EM1/EM2/ALL at [SPEED] RPM / [POWER] % for [TIME] s"
  block generates `mbot2.EM_set_speed(power, port)` or
  `mbot2.EM_set_power(power, port)`, then `time.sleep(t)`, then
  `mbot2.EM_stop(port)`. The no-time version omits the stop.
- The "encoder motor [EM1/EM2/ALL] rotates by [ANGLE]°" block generates
  `mbot2.EM_turn(ANGLE, 50, "PORT")`.
- `mbot2.drive_speed(l, r)` / `drive_power(l, r)`: if one side is 0 the block
  sends stop to that side (generated as drive + EM_stop for the zero side);
  both 0 stops all.

### Shield ROS/Python module notes

On the device, `cyberpi.mbot2` also exposes many internal functions/attributes
(`_get_port`, `pid`, `turn_degrees`, `forward_with_gyro`, `mbot2_calibration`,
`get_mot2_calibration_parameters`, `set_mot2_calibration_parameters`, etc.);
do not rely on them for user programs unless debugging. The public block API is
the table above. `cyberpi.mbot2.curr_config`, `read_config`/`write_config`, and
`CONFIG_FILE_PATH` refer to the calibration/config system.

---

## 10. Python API: networking and cloud

### Wi-Fi

| Function | Notes |
|---|---|
| `cyberpi.wifi.connect(ssid, password)` | connect to access point (block `cyberpi_wifi_set`) |
| `cyberpi.wifi.is_connect()` | bool (`0` observed disconnected) |
| `cyberpi.wifi.reconnect()` | reconnect |
| `cyberpi.wifi.disconnect()` | disconnect |
| `cyberpi.wifi.get_mac()`, `start()`, `stop()`, `get_wifi_info()`, `mode()`, `set_mode(...)` | present in `dir(cyberpi.wifi)`; `WLAN_MODE_STA/AP/APSTA` |

### Cloud services

| Function | Arguments | Notes |
|---|---|---|
| `cyberpi.cloud.setkey(key)` | key | cloud API key |
| `cyberpi.cloud.weather(option, woe_id)` | weather option (0–5 block values), location id | weather data |
| `cyberpi.cloud.air(option, woe_id)` | option `'aqi'|'pm25'|'pm10'|'co'|'so2'|'no2'` | air quality |
| `cyberpi.cloud.time(option, location)` | option `'year'|'month'|'date'|'day'|'hour'|'minute'|'second'`, location `'UTC+0'` … `'UTC+12'`/`'UTC-1'`…`'UTC-12'` | internet time |
| `cyberpi.cloud.time_data(tz)` | timezone string | dict of date/time values |
| `cyberpi.cloud.read_data(option)` | `'year'|'month'|'day'|'week'|'hour'|'minute'|'second'` | read cached time |
| `cyberpi.cloud.listen(language, t=3)` | language code, seconds | speech recognition |
| `cyberpi.cloud.listen_result()` | — | recognition result |
| `cyberpi.cloud.tts(language, message)` | language, text | text to speech |
| `cyberpi.cloud.translate(language, message)` | target language, text | translation |
| `cyberpi.cloud.tts_set_url(url)`, `translate_set_url(url)`, `recognition_set_url(url)` | url | override service endpoints |

Language codes seen in blocks:
- TTS: `zh` (plus localized menu names for Taiwanese Mandarin, Cantonese,
  Japanese, English, French, German, Spanish, Portuguese, Russian, Korean,
  Italian, Dutch).
- Speech recognition: `chinese`, `chinese_taiwan`, `cantonese`, `english`,
  `french`, `german`, `spanish`, `italian`, `japanese`, `portuguese`, `russian`,
  `korean`.
- Translation: `chinese`, `english`, `cantonese`, `japanese`, `french`,
  `german`, `spanish`, `portuguese`, `russian`, `korean`, `italian`, `dutch`.

### Broadcasts, mesh, upload and cloud messaging

| Object | Methods |
|---|---|
| `cyberpi.wifi_broadcast` | `set(message, value=0)`, `get(message)`, `start()`, `stop()`, `set_channel(ch)` (`1`, `6`, `11` in block menu; default 6 observed in config), `get_channel()` |
| `cyberpi.mesh_broadcast` | `set(message, value=0)`, `get(message)` |
| `cyberpi.upload_broadcast` | `set(message, value=0)`, `get(message)` |
| `cyberpi.cloud_broadcast` | `set(message, value=0)`, `get(message)`, `get_info_online(message)` |
| `cyberpi.mesh` | `set(name)`, `join(name)`, `get_info_once(message)`, plus internals `start`, `broadcast`, `get_info`, etc. |
| `cyberpi.mqtt` | present on device with `start`, `config`, `connect`, `subscribe_message`, `publish_message`, `receive_message`, `set_broker`, `set_callback`, `off` (internal/experimental surface, see `dir(cyberpi.mqtt)`) |
| `cyberpi.espnow` | present on device: `start`, `send`, `add_dev`, `del_dev`, `config`, `init`, `reply`, `set_channel`, `get_channel`, `set_role`, `set_slave_mac`, `set_sniffer_mode`, `get_sniffer_mode` |

Events for network messages:

```python
@cyberpi.event.wifi_broadcast("giftShaken")   # or @event.wifi_broadcast(...)
def on_wifi_broadcast():
    ...

@cyberpi.event.mesh_broadcast("message")
@cyberpi.event.cloud_broadcast("message")
@cyberpi.event.upload_broadcast("message")
```

Observed built-in `original/main8.py` uses
`cyberpi.wifi_broadcast.start()` and
`@cyberpi.event.wifi_broadcast('giftShaken')`, then
`cyberpi.broadcast_and_wait('giftShaken')` and
`cyberpi.wifi_broadcast.set('giftShaken', 0)`.

### Cloud/radio names present in `dir(cyberpi)`

Other firmware objects (mostly internal/extension support):
`cyberpi.communication` (`read`, `send`, `enable_repl`, `disable_repl`,
`enable_protocol`, `disable_protocol`, etc.), `cyberpi.speaker`,
`cyberpi.emotion` (emotion names for ultrasonic2/expressions),
`cyberpi.makeblock` (system mode, MP mode, BLE state, timer, NVS, restart,
etc.), `cyberpi.config` (config read/write, constants),
`cyberpi.nvs` (`read`, `write`, `delete_key`, `delete_all`, namespaces
`USER_NAMESPACE`, `OTA_NAMESPACE`, keys `WIFI_SSID`, `WIFI_PASSWORD`, ...),
`cyberpi.network` (WLAN/socket helpers),
`cyberpi.ai`/`ai_camera` (AI camera extension), `cyberpi.texture`.

---

## 11. Python API: extension sensors and devices

The firmware exposes the `cyberpi` extension API even if no hardware is
attached. Calling methods for missing modules may return 0/None or raise; use
the corresponding mBlock extension blocks as the canonical interface. The
tables in §8 cover the common extension objects. Additional objects available
via `dir(cyberpi)`:

- **`cyberpi.driver` / `cyberpi.drivers`**: low-level driver containers
  (`communication`, `led`, `light_sensor`, `nvs`, `speech_recognition`, `wifi`,
  `wifi_espnow`, `mbuild_ope`, `speaker`, `emotion`, `network2`, `motion_sensor`,
  `mic`, `cloud_translate`; `drivers.update/init/deinit`).
- **`cyberpi.convert`**: conversion helpers (empty dir).
- **`cyberpi.iot`**: `weather`, `air`, `cy_time`, `cy_read_data`, etc.
- **`cyberpi.sketch`, `Sprite`, `cyberpi.screen`, `cyberpi.background`,
  `cyberpi.texture`, `cyberpi.emotion`**: graphics and UI.
- **`cyberpi.plot`, `screen`, `table`, `lv`**: LVGL/display internals;
  advanced use only.
- **`cyberpi.speech_recognition`**: cloud speech recognition URL setter and
  helpers.

Extension names seen in the extracted mBlock bundles (for block mapping):
`cyberpi_sprite`, `cyberpi_mbuild_ultrasonic2`, `cyberpi_mbuild_blue_led_matrix`,
`mbuild_quad_color_sensor`, `mbuild`, `cyberpi_upload_message`, plus the main
`cyberpi` and `mbot2` extensions. Their block opcodes and generated Python
snippets are in `mblock_extract/` (see References).

---

## 12. Program templates

### 12.1 Run a snippet directly over BLE (raw REPL)

```bash
cd /Users/ygrenzinger/work/code/mbot2
./repl_run - <<'EOF'
import cyberpi, time
cyberpi.console.clear()
cyberpi.console.set_font(16)
cyberpi.console.println("Hello mBot2")
cyberpi.led.on(0, 255, 0, "all")
cyberpi.audio.play_until("start")
EOF
```

Then read a result through shared globals:

```bash
./repl_run "RES = cyberpi.get_battery()"
./cyberpi_ble "RES"
```

(Remember: `print()` output is swallowed in raw REPL; store values in globals
and query them via `cyberpi_ble`.)

### 12.2 Uploaded/offline program with events and mBot2 motion

```python
# e.g. /flash/main1.py (write with open/write/close, then reboot)
import time, event, cyberpi, mbot2

@event.start
def on_start():
    cyberpi.led.set_bri(30)
    cyberpi.led.show("green green green green green")
    cyberpi.console.set_font(16)
    cyberpi.console.println("mBot2 ready")
    cyberpi.console.println("A = forward  B = back")
    cyberpi.console.println("joystick center = stop")

@event.is_press('a')
def on_a():
    mbot2.straight(30, 50)      # 30 cm forward

@event.is_press('b')
def on_b():
    mbot2.straight(-30, 50)     # 30 cm backward

@event.is_press('middle')
def on_stop():
    mbot2.EM_stop("all")
    mbot2.motor_stop("all")
```

### 12.3 Joystick teleoperation loop

```python
import time, cyberpi, mbot2

cyberpi.audio.set_vol(45)
try:
    while True:
        x = cyberpi.joystick.get_x()
        y = cyberpi.joystick.get_y()
        # Skid-steer mixing. Negate the right wheel RPM at EM2 on this robot.
        left = y + x
        right = y - x
        if abs(left) < 10 and abs(right) < 10:
            mbot2.EM_stop("all")
        else:
            mbot2.drive_speed(left, -right)
        time.sleep(0.05)
except Exception:
    mbot2.EM_stop("all")
    raise
```

Note: values of `joystick.get_x()/get_y()` should be calibrated experimentally
on your unit; the logic above is illustrative. Always test motion commands with
the robot lifted off the ground first.

### 12.4 Sensor read + event threshold

```python
import time, event, cyberpi

@event.start
def start():
    cyberpi.console.clear()
    cyberpi.console.set_font(16)
    cyberpi.console.println("waiting for light > 60")

@event.greater_than(60, 'light_sensor')
def bright():
    cyberpi.led.on(255, 255, 255, "all")
    cyberpi.audio.play("prompt-tone")

@event.smaller_than(30, 'light_sensor')
def dark():
    cyberpi.led.off("all")
```

### 12.5 Read a file over BLE (hex + live slices)

```bash
cd /Users/ygrenzinger/work/code/mbot2
./repl_run "import binascii; RH = binascii.hexlify(open('/flash/main1.py','rb').read()).decode(); RHLEN = len(RH)"
./cyberpi_ble "RHLEN" "RH[0:800]" "RH[800:1600]"
```

Reassemble the hex strings (`RH[0:800] + RH[800:1600] + ...`) and decode.
`retrieve.py` automates this for all files and handles missing chunks/retries.

### 12.6 Write a file over BLE (hex payload)

```bash
cd /Users/ygrenzinger/work/code/mbot2
HEX=$(python3 - <<'PY'
src = "import cyberpi\ncyberpi.led.on(0, 255, 0, 'all')\n"
print(src.encode().hex())
PY
)
./repl_run "import binascii; f = open('/flash/main1.py', 'wb'); f.write(binascii.unhexlify('$HEX')); f.close()"
./cyberpi_ble "cyberpi.get_firmware_version()"   # verify device is responsive
```

Always close the file. Keep a backup of the previous contents and restore it if
you are only testing.

### 12.7 Minimal driving programs for the mBot2 shield

```python
import time, cyberpi, mbot2

# Move straight 50 cm at 50 RPM
mbot2.straight(50, 50)

# Rotate by 90 degrees (sign convention: mBlock 'cw' emits turn(-90),
# 'ccw' emits turn(90))
mbot2.turn(90, 50)

# Time-based movement
mbot2.forward(50, 2)      # 2 s forward at 50 RPM
time.sleep(0.5)
mbot2.backward(50, 2)

# Forward at 40 RPM left and 60 RPM right (inverted EM2)
mbot2.drive_speed(40, -60)
time.sleep(1)
mbot2.EM_stop("all")

# Encoder motor by angle
mbot2.EM_turn(360, 50, "EM1")

# DC motor, servo, LED strip, pin
mbot2.motor_set(50, "M1")
time.sleep(1)
mbot2.motor_stop("M1")
mbot2.servo_set(90, "S1")
mbot2.led_on(255, 0, 0, 1, "S1")
mbot2.led_show("red red red red red", "S1")
mbot2.led_set_bri(30, "S1")
mbot2.write_digital(1, "S1")
print(mbot2.read_digital("S1"), mbot2.read_analog("S1"))
```

### 12.8 Live-mode queries (no code stored on device)

```bash
cd /Users/ygrenzinger/work/code/mbot2
./cyberpi_ble \
  "cyberpi.get_firmware_version()" \
  "cyberpi.get_battery()" \
  "cyberpi.get_extra_battery()" \
  "cyberpi.get_shield()" \
  "cyberpi.led.get_bri()" \
  "cyberpi.get_loudness('maximum')" \
  "cyberpi.get_roll()" "cyberpi.get_pitch()" "cyberpi.get_yaw()"
```

Live-mode commands that move hardware (e.g.
`cyberpi.mbot2.straight(20, 50)`) also work, but have motion/safety
implications; keep the robot clear and use small values.

---

## 13. Diagnostics and troubleshooting

| Symptom | Cause / fix |
|---|---|
| `ble_scan` sees nothing | Bluetooth off / permission denied (macOS TCC), or the robot is off. Scan with no service filter and match `Makeblock` name prefix; `ble_scan 10` prints RSSI and peripheral id. |
| Connects but `cyberpi_ble` times out on `idx=1` | Another central (mBlock, phone, Thonny) is holding the connection; close it. Or board just rebooted/busy — wait 5–10 s and retry. `cyberpi_ble` retries each query twice (2 s each) and has a 30 s overall timeout. |
| Live query returns `{"err":"AttributeError"}` | Typo, wrong module attribute, or API absent on this firmware. Check `dir(cyberpi)` / `dir(cyberpi.mbot2)` via live eval. |
| Live query returns `{"err":"NameError"}` | Variable/global not defined in the current shared namespace (e.g. raw REPL not run yet, or device rebooted and lost globals). |
| Live-mode `uos.*` / `open(...)` hangs or disconnects | Filesystem operations in live-mode eval are unsafe on this firmware. Use raw REPL (`repl_run`) and expose results through globals. |
| Response frame truncated / parse failure / `!! overall timeout` | Payload > ~4 KB or contains raw newlines/quotes. Hex-encode binary or multi-line content and query slices (`RH[off:off+800]`). `cyberpi_ble` discards buffers > 4096 bytes. |
| `repl_run` says `timeout (stage=4)` | Raw REPL entry sequence raced or board busy/rebooted. Retry; make sure no other BLE central is connected; `DEBUG_EXEC=1 ./repl_run ...` shows raw RX/TX. After a full reboot wait ~10 s. |
| `repl_run` returns 0 but no printed output | Expected: stdout/stderr are swallowed by this firmware. Assign results to globals and query with `cyberpi_ble`. |
| File readback is empty after writing | You did not close/flush the file. Use `f=open(...); f.write(...); f.close()`. |
| Device stops running boot program after raw REPL work | `cyberpi.makeblock.get_mp_mode()` is `1` (friendly REPL). A power cycle/reconnect via mBlock restores normal script mode; `machine.reset()`/`cyberpi.restart()` alone did not on this unit. `cyberpi_ble` live queries still work. |
| Exception in raw REPL is invisible | Expected: raw REPL stderr is empty. Wrap code in `try/except` and store `repr(e)` in a global, then read via live eval. |
| Motors/device behaves unexpectedly | Battery low (`get_battery()` / `get_extra_battery()`), motor power supply off, or calibration config `/flash/_config.py` changed. Keep the robot lifted for motion tests. |
| `cyberpi.restart()` or `machine.reset()` | These drop BLE and the board may take several seconds to advertise again; wait 5–10 s before reconnecting with `cyberpi_ble`. |

### Verification checklist after connecting

```bash
cd /Users/ygrenzinger/work/code/mbot2
./ble_scan 5
./ble_probe Makeblock 5
./cyberpi_ble "cyberpi.get_firmware_version()" "cyberpi.get_name()" \
               "cyberpi.get_shield()" "cyberpi.get_battery()" \
               "cyberpi.get_extra_battery()" "cyberpi.led.get_bri()"
```

Expected output (this unit, when connected and not in REPL mode):
`44.01.016`, `cyberpi`, `mbot2`, battery %, extra battery %, LED brightness 30.

### Safety notes

- Sending motion commands makes the robot move. Test with the robot on a stand
  or wheels lifted, use small distances/speeds, and always stop motors
  (`mbot2.EM_stop("all")`, `mbot2.motor_stop("all")`) when done.
- Do not overwrite `/flash/boot.py`, `/flash/_config.py`, `/flash/factory*.py`,
  or `/original/*` unless you have a backup and a recovery path (BLE/USB may
  become unavailable if boot files are broken).
- Back up `/flash/main1..8.py` (they are user slots) before writing test
  programs; restore them if you modify them.

---

## 14. Recovered programs and device inventory

All files were retrieved over BLE using `retrieve.py` and saved under
`retrieved/`:

```
retrieved/
├── flash/
│   ├── _config.py           117 B
│   ├── boot.py               75 B
│   ├── factory1.py … factory8.py   118 B each
│   └── main1.py … main8.py    0 B each (empty user program slots)
└── original/
    ├── main1.py            2535 B  Magic recorder
    ├── main2.py            2045 B  The Voice Show
    ├── main3.py            2127 B  Kaleidoscopes
    ├── main4.py            2728 B  Trigonometric function line
    ├── main5.py            6775 B  Find Green (sprite game)
    ├── main6.py            5699 B  Math quiz game
    ├── main7.py           16589 B  Aircraft shooting game
    └── main8.py           12675 B  Shake it / Send gifts (wifi_broadcast)
```

- **No user programs were stored on the robot**: `/flash/main1.py`–`main8.py`
  were all 0 bytes.
- The eight `/original/mainN.py` files are built-in mBlock5 demo programs
  (CRLF line endings; sizes above are the raw file sizes). They were copied
  byte-for-byte with hex encoding.
- `/flash/factory1.py`–`factory8.py` are thin wrappers that import frozen
  `factory.fac_mainN` modules (see §5).
- `/music/*.mp3` built-in audio assets were listed but not retrieved; they are
  binary audio assets that can be played by name (`cyberpi.audio.play("hi")`).
- Temporary test files created during probing were removed; `/flash/main1.py`
  was restored to its original 0-byte state; the final `/flash` listing matched
  the original listing.

Note: after BLE raw-REPL testing, the unit's `cyberpi.makeblock.get_mp_mode()`
was `1` (friendly REPL) even after `machine.reset()`/`cyberpi.restart()`.
A cold power cycle is recommended to return the robot to normal standalone
script execution. The filesystem and config were restored; BLE live mode and
raw REPL remain functional.

---

## 15. References

Local workspace (`/Users/ygrenzinger/work/code/mbot2`):

- `tool/cyberpi_ble.py` — live-mode `f3/f4` query tool.
- `tool/repl_run.py` — raw REPL runner (shared global trick).
- `tool/cyberpi_exec.py` — older REPL runner (sends Ctrl-B).
- `tool/ble_scan.py` / `tool/ble_probe.py` / `tool/repl_test.py` /
  `tool/repl_probe.py` — scan/probe and diagnostics.
- `tool/ble_proto.py` — shared protocol + BLE transport helpers.
- `pyproject.toml` / `uv.lock` — uv-managed Python project (`bleak`).
- `retrieve.py` — file retriever; output in `retrieved/`.
- `introspect.py` — helper to query `dir()`/attributes via live mode.
- `retrieved/` — all recovered text files.
- `mblock_extract/` (in the session temp directory) — extracted mBlock 5
  extensions `cyberpi`, `mbot2`, `cyberpi_sprite`, etc., with block opcodes,
  Python templates, menus and i18n; `common/meoser.js` — MEOS upload protocol.
- `pypi/makeblock_pkg/` (session temp) — `makeblock` PyPI package containing
  `protocols/PackData.py` (frame formats) and
  `modules/cyberpi/{api_cyberpi_api,table_cyberpi_api,event,event_manager}.py`.

Key source facts:

- `PackData.py`: `TYPE_SCRIPT=0x28`, `TYPE_ONLINE=0x0d`, `TYPE_SUBSCRIBE=0x29`,
  `repl_mode()` script,
  `HalocodePackData.broadcast() == f3 f6 03 00 0d 00 01 0e f4`.
- `api_cyberpi_api.py` / `table_cyberpi_api.py`: generated API signatures and
  firmware script targets for every `cyberpi.*` and `cyberpi.mbot2.*` method.
- `cyberpi/src/cates/*/blocks.js` and `mbot2/src/cates/*/blocks.js`:
  block opcodes, arguments, menus, and generated Python code.
- `cyberpi/src/index.js`: upload path selection (`/flash/main.py` vs
  `/flash/_xx_<project>.py`) and online protocol helpers.
- Device `dir()` introspection captured during probing:
  `cyberpi`, `mbot2`, `event`, `cyberpi.led`, `cyberpi.mbot2.led`, etc.
