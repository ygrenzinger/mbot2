# On-device MicroPython apps

On-device programs execute on CyberPi and use `cyberpi`, `event`, and optionally
`mbot2`. The detailed API and examples are in [SPEC §§6–12](../SPEC.md#6-python-api-core-cyberpi-module) and
the recovered vendor demos in [retrieved/original](../retrieved/original/).

## Non-motion example

This finite raw-REPL example reads the ambient light sensor and shows a value on
the console. It changes the display but does not write a program file or move a motor.

```sh
./repl_run - <<'PY'
import cyberpi
light = cyberpi.get_bri()
cyberpi.console.clear()
cyberpi.console.set_font(16)
cyberpi.console.println('Light: ' + str(light))
PY
```

Raw REPL execution was observed on the profiled unit; this exact example has not
been newly tested. REPL stdout and exceptions were swallowed on that firmware,
so an empty response does not prove success. To check a value, store it in a
global and query that global separately with `./cyberpi_ble 'light'`.

## Application structure and events

Stored mBlock-style programs typically import `time`, `event`, and `cyberpi`,
then use event decorators; add `import mbot2` when controlling the shield. See
[event APIs](../SPEC.md#event-module-import-event--cyberpievent) and the
[program templates](../SPEC.md#12-program-templates) for examples. Do not assume
that a long-running loop is suitable for a synchronous live-mode request.

## Development and deployment

- **Immediate execution:** `./repl_run` sends code through the raw REPL; see
  [SPEC §4.3](../SPEC.md#43-raw-micropython-repl-over-ble). It leaves the device
  in REPL mode and may affect later standalone startup.
- **Persistent program:** inspect the active `run_file_name`, back up any
  existing file, and use raw REPL for filesystem writes. Explicitly close files
  and read them back before relying on them. Do not touch boot, calibration,
  factory, or original files without a backup. Restore user slots after tests.
- **Startup limitation:** after REPL use on the profiled unit, soft reset did
  not automatically start the active user slot. A cold power cycle or mBlock
  reconnect may restore normal boot behavior; verify on the target device.
- **mBlock upload:** the MEOS upload details in [SPEC §4.4](../SPEC.md#44-mblock-meos-upload-protocol)
  come from vendor source. End-to-end direct upload and launch are not verified
  here; do not treat writing a file as proof it will run on boot.

Live-mode filesystem calls caused timeouts on the profiled device. Use raw REPL
for filesystem operations, and avoid overwriting user data. Only one BLE client
can connect at a time.
