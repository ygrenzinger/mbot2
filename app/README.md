# Stage A — Web Bluetooth spike

Single-page spike for the plan in `~/.opencode/plan/mbot2-android-control-app.md`.
File: `app/mbot2-control.html`.

**Deployed:** https://ygrenzinger.github.io/mbot2/app/mbot2-control.html

## Serve it to an Android phone (secure context required)

Web Bluetooth needs HTTPS **or** `http://localhost`. Two easy options from this Mac:

1. USB port-forward (recommended, no cert):
   - Enable USB debugging on the phone, plug it in, then:
     ```bash
     python3 -m http.server 8000 --directory app
     adb reverse tcp:8000 tcp:8000
     ```
   - Open `http://localhost:8000/mbot2-control.html` in **Chrome** on the phone.
     (`cyberpi_ble`/`repl_run` note: use whichever host tools are available; this
     does not need the Android SDK beyond `adb`.)
2. Any static HTTPS host (GitHub Pages, local tunnel, etc.) — upload the single
   HTML file.

Close mBlock, the Makeblock phone app, and Mac BLE tools first: **one BLE central
at a time**.

## What the page does

- `navigator.bluetooth.requestDevice({ filters: [{ namePrefix: 'Makeblock' }], optionalServices: [0xffe1] })`
  (no advertisement service filter).
- Connects, gets `FFE1` → `FFE2` (notify) + `FFE3` (write), enables notifications,
  sends the online handshake `f3 f6 03 00 0d 00 01 0e f4`, waits 500 ms.
- Sends safety `motor_stop('all')` + `EM_stop('all')`, then queries
  `cyberpi.get_battery()` with a mode-1 frame (go/no-go gate, logged).
- Chunked writes (20 B chunks, `writeValueWithoutResponse` when available) on a
  serialized queue so frame chunks never interleave.
- Ports `F3Parser` (byte-stream reassembly, same algorithm as `cyberpi_ble.swift`).
- Mode-1 queries time out after 2 s and match responses by `idx`; driving uses
  `mode=0` only at ~15 Hz (`TICK_MS = 66`) with "skip tick if write busy" and
  immediate `EM_stop('all')` on pointer release, STOP button, page hide, and
  disconnect best-effort.
- Extras: LED colors/off, beep (`cyberpi.audio.play('prompt-tone')`), console
  text, battery poll every 5 s, Ping ×10 RTT, Self-test of live-mode module
  names, downloadable log.
- Drive module selector: `cyberpi.mbot2` (default) or `import mbot2;` form, so
  the exact working command can be confirmed on-device.

## Test procedure (robot wheels lifted first)

1. Open page in Chrome, tap **Connect**, pick `Makeblock_…`. Log should show
   notifications enabled, handshake, safety stop, and a battery % (`GO`).
2. Tap **Self-test** and **Ping x10**; save the log. Record:
   - which module form works (`cyberpi.mbot2` vs `import mbot2`),
   - Ping min/avg/max (mode-1 RTT),
   - battery response.
3. Hold D-pad buttons; check direction/sign conventions (`left = y+x`,
   `right = y-x`), confirm stop on release, watch `TX ≈ 15 Hz` and max gap.
   Confirm the robot stops when tapping **STOP**.
4. Background the tab / lock screen / walk out of range while driving (wheels
   lifted!): note whether the robot stops and what the log shows. This is the
   open watchdog question (plan milestone 6); a page cannot send a stop once the
   BLE link is already gone, so note the observed behavior for Stage B.
5. Try LED swatches, Beep, screen text, battery read.

## Frame-encoding note

`SPEC.md` §4.1 shows an example for script `1+1` with length bytes `05 00` and
checksum `bc`; that is internally inconsistent (`1+1` is 3 bytes). The actual
reference implementation (`cyberpi_ble.swift`) and this spike produce:

```
1+1, mode=1, idx=1  ->  f3 fc 09 00 28 01 01 00 03 00 31 2b 31 ba f4
```

Use the Swift-compatible bytes above as the ground truth for later unit tests
(verify with `./cyberpi_ble "1+1"`).
