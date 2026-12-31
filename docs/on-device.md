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
  come from vendor source. Native MEOS remains experimental. Automatic launch
  on cold boot is unverified.

Live-mode filesystem calls caused timeouts on the profiled device. Use raw REPL
for filesystem operations, and avoid overwriting user data. Only one BLE client
can connect at a time.

## Program management

On mBot2 firmware `44.01.016`, use BLE raw REPL to replace one existing
user file. Slots 1–8 map to `/flash/main1.py` through `/flash/main8.py`.
Only **Program 2** has a confirmed manual launch. The other menu mappings
follow the filenames. See the [experiment record](upload-experiments.md).

```sh
uv run mbot upload programs/hello.py --slot 2 --dry-run
uv run mbot programs list
uv run mbot upload programs/hello.py --slot 2
```

Dry runs are offline and include the static MicroPython compatibility check.
Uploads also compile the staged source on the device before writing the slot.
Use UTF-8 Python source with a simple ASCII identifier
as the filename stem (up to 32 characters). The local limit is 64 KiB.
Available device memory may impose a lower limit. If multiple robots
advertise, run `uv run ble_scan 8` and supply the identifier before the
command, for example `uv run mbot --device ID programs list`.

Uploads skip the full flash backup by default.
The uploader still checks the target slot, requires `--overwrite` for an
occupied slot, verifies staging and reads back the result. No recovery
copy is saved in this mode.

Add `--backup` to an upload to save a verified copy under `~/.mbot2-backups`.
Restores always save a recovery backup first.
Two matching reads of all top-level flash files can take several minutes.
Keep the printed directory private. The uploader stages chunks in RAM,
compares the staged bytes, checks the original again, writes and closes
the file, and reads it back over a fresh connection. Occupied slots require
`--overwrite`. A successful exit confirms the stored bytes. Power-cycle
with BLE disconnected, then select and run **Program 2** in CyberOS.
The command leaves startup configuration and program labels alone.

To take a separate backup and later restore just one slot, use a new directory.

```sh
uv run mbot backup --output ./backups/trial-01
uv run mbot upload programs/hello.py --slot 2 --overwrite
uv run mbot restore ./backups/trial-01 --slot 2 --overwrite
```

Restore also accepts the automatic backup directory. It checks device identity,
firmware, shield, destination and blob integrity. An empty file is restorable.
Missing files are never created or deleted. The final write is not atomic.
After an interruption, check the read-back report and inspect the slot before
restoring from the pre-write backup. There is no automatic write retry.
