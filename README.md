# mBot2

GitHub: https://github.com/ygrenzinger/mbot2

A set of experiments around the **Makeblock mBot2** (a CyberPi board with the
mBot2 shield): probing the robot over Bluetooth Low Energy, talking to its
MicroPython runtime, recovering its files, and building a browser control
app. Everything learned along the way is written down as a clear
specification of the device, its API and its BLE protocols.

## Hardware quick reference

Previous [device checks](docs/hardware.md#tested-device-profile) identified
the CyberPi and mBot2 Shield on this robot.

| Component | Hardware and ports |
|---|---|
| CyberPi | ESP32, Wi-Fi, Bluetooth Low Energy, 128 × 128 color display, 5 RGB LEDs, A/B buttons, 5-way joystick |
| CyberPi sensors and audio | Accelerometer, gyroscope, ambient light sensor, microphone and speaker |
| mBot2 Shield | Rechargeable battery, encoder motor ports `EM1`/`EM2`, DC motor ports `M1`/`M2`, servo ports `S1`–`S4` |

The [standard kit](https://support.makeblock.com/hc/en-us/articles/1500006183021-What-is-mBot-Neo-mBot2)
also includes these parts. Their current connections are unverified.

- **2 encoder motors** drive the wheels. The [control app](app/robot/cyberpi-robot.js) uses `EM1` for the left wheel and `EM2` for the right (inverted).
- **Ultrasonic Sensor 2** measures distance in cm via `cyberpi.ultrasonic2.get(1)`.
- **Quad RGB Sensor** detects colors and tracks lines via `cyberpi.quad_rgb_sensor`.

## Rainbow Rails

Build a song on the floor with [Rainbow Rails](programs/rainbow.py).
Each color flashes the LEDs and plays one note. Can you make the robot
play the same tune going around the loop in either direction?

1. Make a big oval with gentle turns on white paper. Start with a black
   tape line about 15 mm wide. The two middle eyes should see black and
   the two outer eyes should see white.
2. Stick matching colored paper squares (about 4 cm) on both sides of
   the line, touching its edges. Any eye can trigger a note. Short patches can also cover the line. Leave at
   least 5 cm of white space between pairs. Try red, green, blue, green!
3. Center the sensor on the line. Press **A** to go and **B** to stop.
   Tap the joystick **up** to go faster or **down** to slow down. Each ride
   starts at 24 RPM. Each push changes speed by 6 RPM (12–48 RPM).
   It drives straight over wide black tape and steers toward colored patches
   that cover the line. On white gaps it steers toward the last line position
   or sweeps to find the line. After 0.9 seconds on blank white, it stops and
   waits for **A** again. There is no lap timer.

| Red | Yellow | Green | Orange | Blue | Purple | Cyan |
|---|---|---|---|---|---|---|
| Do (C) | Re (D) | Mi (E) | Fa (F) | Sol (G) | La (A) | Si (B) |

**Grown-up setup** — Check [Program 2](docs/on-device.md#program-management)
is free, then run `uv run mbot upload programs/rainbow.py --slot 2`.
Power-cycle and select Program 2. First test with wheels lifted and the
track held under the sensor. Check forward direction, steering and **B**.
Supervise on a clear floor away from stairs. There is no obstacle detection.

## What's in this repository

| Path | Description |
|---|---|
| [`SPEC.md`](SPEC.md) | Detailed research reference: device, hardware, BLE transport, wire protocols, MicroPython API, filesystem, program templates, troubleshooting, recovered inventory. |
| [`docs/`](docs/README.md) | Implementation-focused guides summarizing `SPEC.md` (hardware/API, on-device apps, BLE protocol, web apps, conformance). |
| [`AGENTS.md`](AGENTS.md) | Operational guide for agents: quick start, device facts, protocol essentials, workflows and safety. |
| [`tool/`](tool/) | Python CLI tools (BLE via `bleak`) to scan, probe, query and run code on the robot. |
| [`app/`](app/README.md) | Single-page Web Bluetooth control spike (`app/mbot2-control.html`). |
| [`retrieved/`](retrieved/) | Copies of `/flash` and `/original` files read from the robot. |
| [`retrieve.py`](retrieve.py), [`introspect.py`](introspect.py) | Scripts to fetch files from the robot and query live values. |
| [`usb_watch.py`](usb_watch.py) | Earlier USB enumeration experiment (USB did not enumerate; use BLE). |

## Manage programs with mbot

Install [uv](https://docs.astral.sh/uv/), then run these commands from the
repository root. Close mBlock and any other app connected to the robot first.
The CLI uses Bluetooth Low Energy and checks for an mBot2 shield and CyberPi
firmware `44.01.016` before accessing slots.

```bash
uv tool install .
mbot --help
mbot scan
mbot status
mbot ls
mbot upload programs/hello.py 2 --dry-run
mbot upload programs/hello.py 2
```

You can also use `uv run mbot` from the checkout without installing the tool.
Discovery is automatic. If several robots are nearby, use the exact identifier
from `mbot scan` with `mbot --device ID status` or set `MBOT_BLE_ADDRESS`.

**After uploading**, wait for read-back verification, power the robot off and
on with BLE disconnected, then select Program 2 in CyberOS. Raw REPL access
can change startup behavior, even when listing or downloading files. Slots
1–8 map to `/flash/main1.py` through `main8.py`. Only Program 2 has had its
menu mapping tested on this robot.

| Command | Behavior |
|---|---|
| `mbot ls` | Show slot sizes and project files. Zero bytes means empty. The older `mbot programs list` also works. |
| `mbot download 2` | Save `main2.py` locally. Use `-o copy.py` to choose another name. Existing files are protected. |
| `mbot upload programs/hello.py --slot 2 --overwrite` | Replace an occupied slot. Add `--backup` to save a verified recovery copy under `~/.mbot2-backups/` first. |
| `mbot backup --output saved` | Capture flash files in a new directory. |
| `mbot restore saved 2 --overwrite` | Restore slot 2 from a backup of this device after making a recovery backup. |
| `mbot clear 2` | Confirm before emptying the slot without a backup. Use `--yes` to skip confirmation. |
| `mbot run 2` | Experimentally execute a short, trusted script once in the raw REPL. This leaves the configured boot slot unchanged. |
| `mbot stop` | Request encoder motor, DC motor and script stops over BLE. |

The offline dry run checks the slot number, local source file and static
MicroPython compatibility (imports and known unsupported constructs). During
upload the progress bar tracks staging. The CLI then checks the staged bytes,
compiles the source on the device, and verifies the file after writing.

**Motion safety.** Lift the wheels or provide clear floor space and supervise
the robot. Remote run and stop are unverified on hardware. Use CyberOS for
event-driven programs and long loops. The raw REPL times out after about
25 seconds and code may keep running after a timeout or disconnect. BLE
discovery takes several seconds. Power off immediately if motion is unsafe.

## Low-level BLE tools

```bash
uv sync                                   # install BLE tools

uv run ble_scan 8                         # unfiltered BLE scan, look for Makeblock_*
uv run ble_probe Makeblock 8              # inspect GATT services/characteristics

uv run cyberpi_ble "cyberpi.get_battery()" "cyberpi.get_firmware_version()"
uv run repl_run "X = 1 + 1"               # execute raw MicroPython REPL
uv run cyberpi_ble "X"                    # read the result via live mode
```

> Only one BLE central at a time: close mBlock, the phone app and other BLE
> tools before connecting. See [AGENTS.md](AGENTS.md) for details and safety
> rules around motors.

## Documentation

- Start here: [docs/README.md](docs/README.md)
- Full research reference: [SPEC.md](SPEC.md)
- Agent/operator guide: [AGENTS.md](AGENTS.md)

Vendor-derived API details and behavior observed on one firmware version should
not be assumed to apply to every device.
