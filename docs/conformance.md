# Conformance tests and open questions

The vectors below can test encoding without hardware. They were calculated from
the framing rules and checked against the structure in `tool/ble_proto.py`; this
documentation revision did not perform a fresh robot or browser test. An encoder
test is not proof of device interoperability.

## Frame vectors

| Input | Expected bytes (hex) |
|---|---|
| Online handshake | `f3 f6 03 00 0d 00 01 0e f4` |
| Script `1+1`, mode 1, index 1 | `f3 fc 09 00 28 01 01 00 03 00 31 2b 31 ba f4` |
| Empty script, mode 0, index 0 (encoding only; execution unverified) | `f3 f9 06 00 28 00 00 00 00 00 28 f4` |

`1+1` is three UTF-8 bytes, so its inner length is `03 00`, not `05 00`.
Also test non-ASCII source to ensure the inner length counts UTF-8 **bytes**,
indices above 255 to test little-endian order, and rejection of oversize frames.

## Parser and client tests

Using independently constructed or captured valid responses, test:

- Every split point in a frame, one byte per notification, and multiple frames
  in a notification; partial frames must not emit early.
- Noise, bad header, incorrect length, bad checksum, missing footer, truncation,
  and an oversized frame; confirm bounded buffering and resynchronization.
- Out-of-order response indices, unknown indices, timeout, late response,
  disconnect with pending requests, and index wraparound.
- Numeric return, device error, non-JSON Python literals, invalid UTF-8, and
  malformed/unescaped strings. Never execute payload text while parsing it.
- Concurrent writes cannot interleave chunks. No automatic replay of a timed-out
  non-idempotent command.

## Hardware checklist

Record date, hardware, firmware, browser/OS versions, results and a sanitized
log. Close other BLE clients before testing. Do not change persistent files for
these read-only tests.

1. Discover by name, connect, enable notifications and handshake.
2. Query `1+1`, `cyberpi.get_firmware_version()` and
   `cyberpi.get_battery()`; compare returned values with the device and record
   TX/RX bytes. Check disconnect and reconnect behavior.
3. Test notification fragmentation, timeouts and malformed-response handling
   with a mock transport where feasible; avoid sending malformed commands to a
   live device unless their consequences are understood.
4. Separately test LEDs and display with consent. For motor tests, lift wheels,
   provide physical supervision and a stop method, and follow
   [app/README.md](../app/README.md#test-procedure-robot-wheels-lifted-first).
   A link-loss test must not assume the motor will stop.

## Compatibility matrix

| Environment | Status | Notes |
|---|---|---|
| macOS CoreBluetooth CLI, profiled robot | Previously observed | BLE connection and live queries recorded in SPEC; USB did not enumerate on that host. |
| Chrome Web Bluetooth spike, desktop | Not established by this documentation | Requires a compatible browser/OS, secure context and user permission. Record actual versions and results. |
| Chrome Web Bluetooth spike, Android | Not established by this documentation | See Android serving instructions in the spike README; record actual versions and results. |
| Other browsers and operating systems | Unverified | Feature-detect; do not assume Web Bluetooth support. |

## Open questions

- Does this firmware stop motors on BLE loss, page suspension, or client crash?
  A tested independent watchdog is still needed for reliable remote motion.
- What are the precise script/frame size limits, write pacing requirements, and
  parser recovery behavior across firmware and browser platforms?
- Can direct MEOS upload, configuration, and boot launch be verified end to end
  without risking user files? Vendor-derived details are not a verified workflow.
- Which hardware API ranges, coordinate conventions, and extension devices work
  across firmware versions? Test each supported profile rather than extrapolating.
