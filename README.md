# mBot2

GitHub: https://github.com/ygrenzinger/mbot2

A set of experiments around the **Makeblock mBot2** (a CyberPi board with the
mBot2 shield): probing the robot over Bluetooth Low Energy, talking to its
MicroPython runtime, recovering its files, and building a browser control
app. Everything learned along the way is written down as a clear
specification of the device, its API and its BLE protocols.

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

## Quick start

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
