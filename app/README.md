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
2. Any static HTTPS host (GitHub Pages, local tunnel, etc.) — serve the complete app directory including its JavaScript modules and CSS.

Close mBlock, the Makeblock phone app, and Mac BLE tools first: **one BLE central
at a time**.

## What the page does

- `navigator.bluetooth.requestDevice({ filters: [{ namePrefix: 'Makeblock' }], optionalServices: [0xffe1] })`
  (no advertisement service filter).
- Connects, gets `FFE1` → `FFE2` (notify) + `FFE3` (write), enables notifications,
  sends the online handshake `f3 f6 03 00 0d 00 01 0e f4`, waits 500 ms.
- Sends safety `motor_stop('all')` + `EM_stop('all')`, installs and checks a RAM-only motor watchdog, then queries
  `cyberpi.get_battery()` with a mode-1 frame (go/no-go gate, logged).
- Chunked writes (20 B chunks, `writeValueWithoutResponse` when available) on a
  serialized queue so frame chunks never interleave.
- Ports `F3Parser` (byte-stream reassembly, same algorithm as `tool/ble_proto.py`).
- Mode-1 queries time out after 2 s and match responses by `idx`; driving uses
  `mode=0` only at ~15 Hz (`TICK_MS = 66`) with "skip tick if write busy" and
  priority brake on pointer release, STOP button, page hide, and
  disconnect best-effort.
- Extras: LED colors/off, beep (`cyberpi.audio.play('prompt-tone')`), console
  text, battery poll every 5 s, Ping ×10 RTT, Self-test of live-mode module
  names, downloadable log.
- Drive module selector: `cyberpi.mbot2` (default) or `import mbot2;` form, so
  the exact working command can be confirmed on-device.
- Hold-to-drive **Tilt** button left of the pad as a second control method:
  press and hold to arm `deviceorientation`, calibrates neutral at press-down,
  maps forward/back + left/right tilt with deadzone/smoothing, and stops on
  release, tab hide, or disconnect. A neutral hold needs no new readings.
  During motion, steady accelerometer samples within 0.6 m/s² of the gravity
  vector sampled at the last orientation update keep a fixed tilt valid.
  Without either signal for 1 s the app releases tilt. A drive-loop pause of
  500 ms or more releases either control and requires a new press. Screen changes
  while held trigger a fresh neutral calibration; touch and tilt cannot be
  active simultaneously.

## Motor watchdog and connection checks

The app queries the motor worker every 500 ms and disconnects after three
consecutive failed checks. Each query has a 500 ms timeout. Only drive
commands renew motion. The worker checks for expiry every 10 ms and calls
`EM_stop('all')` when the last command is at least 500 ms old. A brake
clears the expiry latch. The worker exits after 4 s without link checks.

These are software timers. Firmware scheduling and physical braking add
delay. The worker cannot protect against a frozen CyberPi. Keep wheels
lifted for validation.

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
   Then press and hold **Tilt** (wheels lifted), tilt forward/back and
   left/right, and verify it stops on release. Permission prompt (if any)
   appears on first press; verbose hex logs calibration and tilt samples.
4. Background the tab / lock screen / walk out of range while driving (wheels
   lifted!): note whether the robot stops and what the log shows. This is the
   open watchdog question (plan milestone 6); a page cannot send a stop once the
   BLE link is already gone, so note the observed behavior for Stage B.
5. Try LED swatches, Beep, screen text, battery read.

## Frame-encoding note

The reference implementation (`tool/ble_proto.py`) and this spike encode the
three-byte script `1+1` as:

```
1+1, mode=1, idx=1  ->  f3 fc 09 00 28 01 01 00 03 00 31 2b 31 ba f4
```

These bytes are consistent with `SPEC.md` §4.1 and can be used in encoder unit
tests. Confirm the exchange on your device with `./cyberpi_ble "1+1"`.

## Architecture and tests

Serve this directory as a unit. The HTML loads main.js using native ES modules.
There is no build or dependency installation step. Run `node --test` from
`app/` with Node 24 or newer. Tests use simulated transport, robot and timers.

- `main.js` constructs a fresh Bluetooth transport, session and robot per connection.
- `robot/` owns GATT, frame serialization, queries, command generation and diagnostics.
- `core/` contains pure motion, tilt and distance calculations.
- `application/` manages readiness, driving, polling and robot output. Subscribe
  to controller snapshots for updates. Call activity(visible, controlSelected)
  when the page or selected panel changes.
- `ui/` binds browser events, renders the snapshots and manages the wake lock.

STOP discards queued drive frames and runs after the active frame. A lost
Bluetooth link can still leave the robot moving. Keep wheels lifted for testing.

### Wall detector

The detector starts off on every connection. Press **Wall detector** to load a temporary
MicroPython thread into CyberPi RAM. The browser reads cached distance while
the thread runs and polls the sonar directly otherwise.
The detector shows the rounded distance in cm on the CyberPi when it changes,
at most twice per second. Stopping it clears the display.
Leaving Control, hiding the page or disconnecting stops the detector. Lost heartbeats
expire after three seconds. This watchdog controls audio and display, never motors.

The worker targets 50 ms samples. On approach it beeps every 800 ms at 60 cm,
accelerates from 40 to 20 cm, double-beeps at 20 cm and holds a tone at 10 cm.
Each threshold has 2 cm of hysteresis on retreat. Startup errors appear in the
log and leave the detector off. There is no browser audio fallback.

Run `npm test` with Python 3 available. Stationary BLE testing with
the app's generated commands via Bleak measured 23 worker samples in 1.438 s
(16 Hz) while polling at 42 cm. Direct BLE reads typically took 90 ms plus
the browser's 250 ms delay between reads (~3 Hz). Initial upload and compilation
took about three seconds. Explicit stop and heartbeat expiry both restored
volume to 30%. These measurements cover software sampling, not independent
sonar refreshes or acoustic latency. Browser transport was not tested.
