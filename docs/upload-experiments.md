# CyberPi upload experiments

[Phase 1 plan](program-upload-plan.md#phase-1) · [Device guide](../AGENTS.md) · [Protocol notes](../SPEC.md#44-mblock-meos-upload-protocol)

## Trial log

| Trial | Firmware | Client / link | Slot / project | Changed paths | Configuration or delta | Immediate display | Disconnected launch | Cold boot | Restoration |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 2026-12-27 baseline | 44.01.016 | Python / BLE | Unknown / none | No file writes requested | main1.py, type 1, index 7, mode 1 | Unobserved | Untested | Unobserved | No slot edits |
| 2026-12-27 direct file trial | 44.01.016 | Python raw REPL / BLE | Program 2 / hello.py | /flash/main2.py, 0 → 74 → 0 bytes | main1.py unchanged, type 1 → 2, index 7 → 1 | Unobserved | Operator confirmed Hello! after manual launch | Automatic launch unverified | Empty file verified, selection left untouched |

**Observed.** One matching advertisement, Makeblock_LEECE334309BA6, RSSI −64 dBm, no service UUIDs. The operator confirmed the device despite a different macOS identifier from the guide. Live queries returned mbot2, battery 80% and extra battery 0%. Mode 1 preceded this snapshot. No visual pre-REPL baseline was supplied.

**Observed backup.** Snapshot `20261227T101544Z` completed after two identical passes. All 18 top-level files passed a separate local size and SHA-256 check. All eight `main1.py` through `main8.py` entries existed with zero bytes. There were no additional project files. Slot 2 is a candidate for trial A only after confirming the corresponding menu entry and recovery method. The checkout contains only `retrieved/original/`, so the new private manifest is the baseline for flash comparisons.

**Vendor-derived.** [Makeblock’s instructions](https://support.makeblock.com/hc/en-us/articles/15891344634391-10-How-to-Upload-Programs-to-CyberPi-or-mBot2) describe Program 1 as the default and selecting and running another slot before upload. The web client supports project naming. The extension documented in SPEC §4.4 uses /flash/main.py below 44.01.006 and `/flash/_xx_<project>.py` on newer firmware. The [offline example](../tests/fixtures/meos/SlotTestA.json) assumes the exact 79 UTF-8 bytes of SlotTestA.py including the final LF. Its XOR was computed by byte position modulo four and checked independently using little-endian words. It is a prediction, not a BLE capture.

**Official client preflight.** [Makeblock’s desktop connection guide](https://support.makeblock.com/hc/en-us/articles/15850718565399) describes USB-C or a Bluetooth adaptor. No mBlock or mLink application was found in /Applications and no USB serial port was visible under /dev/cu.*. Direct BLE through Bleak worked. Official client support for this direct link remains unverified.

**Direct file trial.** The write required an empty file. A separate read matched all 74 source bytes. After BLE disconnected, the operator ran Program 2 and saw Hello! The configuration delta was observed on reconnect before cleanup. Restoration required an exact match to the test source and a separate read confirmed zero bytes. This establishes manual launch for this slot only. The test did not use MEOS.

**Unverified.** Neither the displayed slot nor the startup program can be inferred from the index. No official upload was attempted. Native project mapping, finalization, cold startup and reversal of project metadata remain open. Keep native writes disabled until recovery is established. Phase 2 can proceed offline.

## Repeat the control

1. Keep the stationary robot supervised. Close other BLE clients. Cold-cycle with BLE disconnected, record the first screen before input, then note the selected slot and menu labels privately. Check power and ensure any program that might start is safe.
2. Run the following sequentially. The snapshot tool sets MBOT_BLE_NAME and MBOT_BLE_ADDRESS for every subprocess so that each reconnect matches both values exactly (address case is ignored). Replace both example identifiers with the confirmed scan values. Omit --snapshot for live checks alone.

```sh
uv run ble_scan 8
name=Makeblock_LEECE334309BA6
address=FFAA7D21-9E40-382B-5040-D6C8E339E9B0
uv run python upload_snapshot.py --name "$name" --address "$address"
uv run python upload_snapshot.py --name "$name" --address "$address" --snapshot
```

3. Keep the printed UTC directory under ~/.mbot2-backups private. The manifest maps top-level /flash files to byte counts and SHA-256 blob filenames. Null means missing. Zero bytes means present. Two consecutive inventories and contents must agree. Nonempty files must fit in device RAM with their hex encoding. A failed capture is unusable. Nested directories and firmware-internal metadata are outside coverage.
4. Cold-cycle again after REPL, without a client. Compare first screen, menu and selection with step 1. If the original observation is missing, repeat this control before testing uploads.

## Current plan — direct slot replacement

Use [mbot upload and restore](on-device.md#program-management) over raw REPL.
The manual Program 2 experiment established the file mapping and restoration
to zero bytes. The automated writer still needs a supervised hardware trial.
Repeat with a multi-chunk display program, replace it, restore the original,
and compare unrelated files with the baseline. Record the first cold-boot
screen separately from the result of manually running the slot. Confirm the
remaining menu mappings individually using disposable slots.

## Deferred investigation — native MEOS

Keep MEOS separate from normal slot uploads. When an official client and
recoverable test destination are available, capture HEAD and BODY replies,
timing, status location, offset correlation and finalization. Compare the
resulting files, labels and selection with direct slot replacement before
enabling native writes. The simulated frames are provisional.

### Official trials and recovery

- Require a confirmed empty, disposable slot, a safe way to reselect the original program and a demonstrated way to clear the test slot and revert its label. Stop if any is unknown. A byte backup alone cannot restore unknown CyberOS metadata.
- Disconnect Python. Record mBlock version, device profile and BLE connection result. If unsupported, stop and retain the offline fixtures. In My Programs select and run the test slot. In Upload mode use [SlotTestA](../tests/fixtures/meos/SlotTestA.py) or equivalent display blocks. Keep generated source privately. Record transfer status, label and immediate display separately.
- Disconnect, launch manually, cold-cycle and note the first screen before input. Launch again from the menu. Only then run the comparison below with the original snapshot directory as BASE. Record a row for each attempt, including failures. Check every unrelated slot and stop on unexpected changes.
- Repeat with SlotTestB in the same slot, then SlotTestC in a second verified empty slot if available. Compare each against both the preceding trial and the baseline.
- Use the previously demonstrated CyberOS or official client procedure to return each test slot to its original bytes and label. Reselect the original safe program, disconnect, cold-cycle and compare screens and menu. Repeat the comparison. Require matching paths, sizes, digests and selection fields. Record residual changes and stop on mismatch. Never edit boot, factory, calibration or original files or guess a project deletion.

```sh
BASE="$HOME/.mbot2-backups/20261227T101544Z"  # substitute your baseline
uv run python upload_snapshot.py --name "$name" --address "$address" --snapshot --compare "$BASE"
uv run python -m unittest discover -s tests
```
