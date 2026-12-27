# Standalone mBot2 program upload over BLE

**Goal** — Install a local MicroPython file into a chosen CyberOS user slot, disconnect the computer, and run the program from the robot. Record separately whether it starts automatically after a cold boot.

**Status** — [Direct slot replacement](on-device.md#program-management) over BLE raw REPL is the current Python workflow. Manual launch and restoration were observed for Program 2. Native MEOS work in this plan is [deferred](upload-experiments.md#deferred-investigation--native-meos).

| Phase | Question | Deliverable |
| --- | --- | --- |
| [1. Establish device behavior](#phase-1) | What connects a transferred file to a runnable slot? | Reproducible experiment and recovery procedure |
| [2. Build the Python uploader](#phase-2) | Can we reproduce that behavior reliably? | Tested CLI and shared protocol examples |
| [3. Add browser upload](#phase-3) | Can the controller safely share its BLE session with the uploader? | Program editor and deployment workflow |

Keep Wi-Fi, firmware changes, arbitrary filesystem browsing and multi-file projects out of the first release. Use one harmless, finite program throughout. A successful transfer, a verified file, a selectable program and automatic startup are four separate results.

<a id="phase-1"></a>
## Phase 1 — Establish device behavior

**Objective** — Identify the destination, selection and startup rules before automating writes. Use the [device guide](../AGENTS.md), [vendor protocol notes](../SPEC.md#44-mblock-meos-upload-protocol) and [Makeblock slot instructions](https://support.makeblock.com/hc/en-us/articles/15891344634391-10-How-to-Upload-Programs-to-CyberPi-or-mBot2).

### 1.1 Record the baseline

1. Close other BLE clients. With the robot stationary and supervised, check the CyberOS menu, selected slot and visible program names. Record what starts on a cold boot before entering REPL.
2. Run the existing commands below, one client at a time. Match the intended peripheral against the advertised name and identifier. If several devices match, use an exact device selector before writing.
3. Record firmware, shield, battery, interpreter mode and active configuration. Treat the previously recorded firmware `44.01.016` and slot `main1.py` as historical observations. Resolve low power or unstable connectivity before any write.

```sh
uv run ble_scan 8
uv run cyberpi_ble "cyberpi.get_firmware_version()" "cyberpi.get_shield()" \
  "cyberpi.get_battery()" "cyberpi.get_extra_battery()" \
  "cyberpi.makeblock.get_mp_mode()" \
  "cyberpi.config.current_config['run_file_name']" \
  "cyberpi.config.current_config['run_script_type']" \
  "cyberpi.config.current_config['run_script_idx']"
```

### 1.2 Preserve the original state

- Use raw REPL for directory listings and file reads. Live mode should only retrieve prepared values in bounded slices. Follow [retrieve.py](../retrieve.py), which writes under `retrieved/`. Add an isolated output directory or use a separate working copy to preserve the checked-in snapshots.
- Save all eight user slots, relevant project files and their names, sizes and local SHA-256 digests in a timestamped backup outside version control. Distinguish missing files from zero-byte files. Verify complete reads and repeat any inconsistent retrieval.
- Choose an empty slot and record how to restore the previous selection. If no safe test slot or reliable recovery path exists, defer writes and continue with protocol analysis and offline tests.
- Cold-cycle after REPL use. Check the original menu and startup again. This control experiment isolates the effect of REPL entry. Never change boot, calibration, factory or original files.

### 1.3 Observe an official upload

Use a distinct project name and visible marker for each trial. A suitable MicroPython payload is shown below. If the official client generates code from blocks, use equivalent display blocks and save its generated source for comparison.

```python
import cyberpi

cyberpi.console.clear()
cyberpi.console.println("SLOT TEST A")
```

1. Disconnect Python. Try a supported mBlock BLE connection. USB did not enumerate on this setup. Record the client version, connection method and device profile.
2. In CyberOS, select and run the chosen slot under My Programs. Switch mBlock to Upload mode and upload the marker. Record the slot label and any immediate execution.
3. Disconnect mBlock. Launch the slot manually, then cold-cycle with no BLE client connected. Record the first visible screen before pressing anything. Confirm the marker can still be selected after boot.
4. Only then reconnect for live configuration and raw filesystem inspection. Compare changes against the baseline, including `mainN.py`, `_xx_*.py`, new metadata and selection fields. Do not infer the destination solely from the filename or slot index.
5. Repeat with marker B and a different project name in the same slot. If another empty slot is available, repeat there to distinguish naming from slot selection. Check that unrelated slots remain unchanged.
6. Restore test slots and the previous selection using the verified recovery procedure. Compare original bytes and menu state. Document any residual changes.

If mBlock cannot connect over available BLE, record the failure. Inspect the vendor extension references in [SPEC.md](../SPEC.md) and prepare offline fixtures. Defer native slot replacement until a controlled hardware trial establishes the mapping. A raw file write alone cannot establish official upload behavior.

### 1.4 Capture evidence and decide the next step

Create `docs/upload-experiments.md` with one row per trial. Include firmware, client, slot, project, changed paths, configuration delta, immediate display, disconnected launch, cold boot and restoration result. Label every conclusion observed, vendor-derived or unverified. Keep private program contents out of the report.

**Exit criteria** — A repeatable slot-selection procedure, verified backup and recovery, and a recorded startup result. If manual selection is required, make that the supported workflow. If mapping remains unknown, Phase 2 may proceed offline, with device writes limited to a separately established safe test destination.

---

<a id="phase-2"></a>
## Phase 2 — Build and validate the Python uploader

**Objective** — Make one verified upload reproducible from the terminal. Start with the profiled firmware and explicitly handle unsupported versions.

### 2.1 Define the CLI contract

Register `mbot` in [pyproject.toml](../pyproject.toml). Preserve existing tools. Implement in this order.

```sh
uv run mbot programs list
uv run mbot backup --output ./backups/trial-01
uv run mbot upload programs/hello.py --slot 2 --dry-run
uv run mbot upload programs/hello.py --slot 2
uv run mbot restore ./backups/trial-01 --slot 2
```

- Require a specific device when discovery is ambiguous. Validate slots 1–8, source encoding, supported size and safe project names. Reject arbitrary remote paths. Dry run must perform no device writes or REPL entry and disclose unresolved checks.
- Show the device, firmware, requested slot, resolved destination and source byte count. If slot selection is manual, explain the required CyberOS action and verify the selection where possible. Refuse ambiguous destinations.
- Back up before replacement. Require explicit overwrite intent for occupied slots. Bind recovery manifests to device, firmware, destination and original file state. Never silently switch to a different transport after an uncertain write.
- Report transfer, read-back, selection and launch independently. Return a failing exit status for failed or inconclusive required checks. Add a run command only if Phase 1 establishes a reliable launch operation.

### 2.2 Implement the native wire protocol (deferred)

1. Add `tool/meos_protocol.py` with pure encoders and decoders. Follow [SPEC §4.4](../SPEC.md#44-mblock-meos-upload-protocol) for UTF-8 bytes, little-endian lengths, padded four-byte XOR checksum, HEAD and offset-based BODY frames of up to 80 payload bytes.
2. Reuse [ble_proto.py](../tool/ble_proto.py) for discovery, connection, characteristics and MTU-aware writes. Preserve binary response bytes before script-specific decoding. Validate header, length, checksum, terminator, protocol and status. Handle split notifications and multiple frames in one notification.
3. Establish acknowledgement timing and finalization from vendor evidence and a controlled trial. Confirm whether each BODY receives a response and whether status identifies an offset. Do not assume safe retransmission or support for resume.
4. Store independently checked request and response examples as shared hex fixtures in `tests/fixtures/meos/`. Record their provenance. Avoid generating all expected bytes with the encoder under test.

### 2.3 Implement transfer, verification and recovery

- Put connection ownership and transfer state in `tool/meos_upload.py`. Subscribe before sending. Serialize requests, bound timeouts, surface firmware errors and always disconnect on exit. Keep MEOS payload boundaries separate from BLE write fragmentation.
- Put slot resolution, backup and restoration in `tool/program_slots.py`. Use the Phase 1 mapping. Support only demonstrated activation steps. Avoid speculative configuration edits or deleting the previous program before a transfer.
- On cancellation, timeout or disconnect, stop sending. Mark the destination uncertain, reconnect for inspection and compare against both the original and expected bytes. Restore from the verified backup if needed. Avoid blind retries.
- Compare uploaded bytes with the expected stored representation. If raw REPL is the only read-back method, explain its startup impact, separate verification from the disconnected launch test and repeat the cold boot check. Keep REPL execution available for debugging.
- Use the raw REPL file writer for direct slot replacement. Reserve the MEOS transport and acknowledgement tests for later investigation. Use bounded chunks, explicit close and byte comparison. Document its startup limitations.

### 2.4 Test before enabling ordinary uploads

| Test level | Cases | Required result |
| --- | --- | --- |
| Codec | 0, 1, 3, 4, 79, 80, 81 and 161 bytes, UTF-8, embedded frame markers | Exact fixture bytes, correct padding and offsets |
| Parser | Every split point, combined replies, damaged checksum, truncated frame, unrelated script reply | Only valid matching responses advance transfer |
| Simulated BLE | Rejected HEAD, checksum failure, delayed or duplicate reply, disconnect mid-BODY, cancellation | Bounded failure, no false success, recovery information retained |
| CLI | Wrong device, occupied slot, invalid path, unsupported firmware, incomplete backup, dry run | No unintended writes |
| Hardware | Marker A then B, multi-chunk source, disconnected selection, cold boot, restore | Correct marker, original state recoverable, unrelated slots unchanged |

Use `uv run python -m unittest discover -s tests` for the proposed offline suite. Record elapsed time and payload size on hardware before claiming a speed improvement. Simulate interruption first and reserve physical interruption tests for a recoverable empty slot.

**Exit criteria** — Offline tests pass, two successive uploads reproduce the intended slot behavior on hardware, and recovery restores the baseline. Publish supported firmware, exact CLI examples and the observed boot behavior in [on-device.md](on-device.md). Freeze the verified protocol fixtures for Phase 3.

---

<a id="phase-3"></a>
## Phase 3 — Integrate upload into the browser controller

**Objective** — Let a user edit or import one Python file, choose a slot, upload over Web Bluetooth and understand what to do on the robot. Use the existing browser session directly, with no Python server.

### 3.1 Share the verified protocol

- Implement binary MEOS handling in `app/robot/meos-protocol.js` against Phase 2 fixtures. Extend [protocol.js](../app/robot/protocol.js) where common frame handling belongs. Keep live script responses working.
- Use [web-bluetooth.js](../app/robot/web-bluetooth.js) for transport and [session.js](../app/robot/session.js) for notification routing and exclusive access. Keep one connection and one notification owner.
- Add `app/application/upload.js` for preflight, backup, transfer, verification, cancellation and recovery. Match the CLI's destination and overwrite rules. If the browser cannot safely verify or back up an occupied slot, disable replacement and explain how to use the CLI.

### 3.2 Coordinate with robot controls

1. Require a stationary robot. Stop active driving through the controller, clear queued movement, release held inputs and pause polling and autonomous behaviors before taking exclusive ownership. Abort if idle state cannot be established.
2. Prevent movement commands and competing requests during transfer. Preserve emergency stop handling by aborting upload before giving stop priority. Never rely on disconnect alone to stop motors.
3. On success, cancellation or loss of connection, release session ownership and keep movement disarmed. Do not replay old commands or silently resume driving. Recheck device identity and slot state before a retry.

### 3.3 Build the Programs view

Wire `app/ui/programs.js` into [main.js](../app/main.js), [mbot2-control.html](../app/mbot2-control.html) and [styles.css](../app/styles.css).

- Provide a plain text editor, local Python import, download and a finite display example. Preserve edits through disconnects. Never execute imported code on file selection.
- Show the connected device, firmware, slot contents where known, destination and byte count. Distinguish unknown slots from empty ones. Offer a downloadable backup before replacement.
- Show preparation, transfer progress, verification and completion as separate states. Label progress as sent or acknowledged according to the proven protocol. Keep cancellation available.
- End with the verified next action, such as selecting the slot in CyberOS. Show automatic launch only when independently confirmed. On failure, identify the affected slot and offer inspection or recovery.
- Provide accessible status announcements, keyboard controls and a clear unsupported-browser message with CLI instructions.

### 3.4 Verify parity and release

- Add Node tests in `app/tests/` for the shared vectors, fake session, control exclusion, cancellation, stale notifications, disconnect recovery and editor preservation. Run `npm test --prefix app` including existing controller tests.
- In a supported browser, test file import, slot selection, overwrite protection, progress, backup and reconnect. Verify that BLE permission denial leaves the editor usable.
- Upload the same marker from the CLI and browser in separate sessions. Compare stored bytes, slot labels, disconnected launch and cold boot. Restore the initial state. Record browser, OS and firmware versions.
- Update [web-app.md](web-app.md) and [conformance.md](conformance.md) with supported workflows, known limitations and recovery steps.

**Exit criteria** — The browser reproduces the CLI's verified deployment behavior, the existing controls pass regression tests, no movement resumes after upload, and failed transfers have an actionable recovery path. Keep unsupported operations disabled.
