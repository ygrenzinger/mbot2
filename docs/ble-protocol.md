# BLE and live-mode protocol

This describes the observed live-mode path for the profiled device, not a
complete Makeblock protocol or a validated upload implementation. Source and
additional REPL details: [SPEC §§3–4](../SPEC.md#3-ble-transport) and
[`tool/ble_proto.py`](../tool/ble_proto.py).

## Connection

1. Discover by advertised name prefix `Makeblock`; the tested advertisement
   did not include the service UUID. Only one BLE central can connect at once.
2. Connect and discover service `0000ffe1-0000-1000-8000-00805f9b34fb`, notify
   characteristic `0000ffe2-0000-1000-8000-00805f9b34fb`, and write
   characteristic `0000ffe3-0000-1000-8000-00805f9b34fb`.
3. Enable notifications before writing. Send the online handshake
   `f3 f6 03 00 0d 00 01 0e f4`; the reference client waits 500 ms afterward.
4. Send script frames and correlate mode-1 responses by their 16-bit index.
   Serialize writes, including their chunks, so frames cannot interleave. The
   browser spike uses 20-byte chunks; this is a conservative implementation
   choice, not a proven universal transport limit.

## Frame encoding

For a script, first encode the source as UTF-8 bytes `s`. The data field is the
two-byte little-endian **byte length** of `s`, followed by `s`. Let `n` be the
length of data plus four bytes for type, mode, and index. Lengths are unsigned
16-bit; reject scripts whose data plus four exceeds 65535 bytes.

```text
f3 header n_lo n_hi 28 mode idx_lo idx_hi data... checksum f4
header   = (f3 + n_lo + n_hi) & ff
checksum = (28 + mode + idx_lo + idx_hi + sum(data)) & ff
total frame bytes = n + 6
```

All constants in that diagram are hexadecimal. Index and length fields are
little-endian. Mode `1` requests a response; mode `0` does not. The online
handshake is a different fixed frame, not a script frame. See
[test vectors](conformance.md#frame-vectors) for examples.

## Receiving and responses

Notifications are a byte stream: one notification can contain a partial frame
or multiple frames. Buffer bytes, find `f3`, validate header, length, checksum
and `f4`, and resynchronize after invalid input. Impose a reasonable maximum
frame size and a buffer limit; do not silently treat a truncated frame as valid.
The reference parser (`F3Parser` in `tool/ble_proto.py`) has a 4096-byte cap, not a proven device limit.

Script responses echo the index and contain a length-prefixed payload such as
`{"ret":60}` or `{"err":"AttributeError"}`. Payloads are **not reliably JSON**:
Python literals may appear, and strings may contain unescaped quotes or newlines.
Use narrowly defined result types for browser APIs; reject malformed or unexpected
payloads. Never evaluate a received payload as JavaScript or Python code. Hex
encoding and sliced reads are an observed workaround for arbitrary data; see
[SPEC §4.3](../SPEC.md#43-raw-micropython-repl-over-ble).

## Reliability and security

- Set timeouts, reject pending requests on disconnect, and discard stale
  responses; avoid reusing an index while a request using it is pending.
- A timeout does not prove a command failed. Do **not** automatically retry
  non-idempotent or movement commands: they may execute more than once. The
  existing `cyberpi_ble` tool retries queries and is not a safe template for all commands.
- Avoid filesystem operations in live mode; they caused disconnects on this
  unit. Long or blocking commands may time out.
- Script frames execute Python on the robot. Expose typed, validated operations
  to users, not arbitrary code from an untrusted page or remote source. BLE
  access should be treated as robot-control access.
- A disconnect is not a stop command. A robot-side watchdog with independently
  verified stop behavior is required before relying on remote driving; browser
  events and best-effort stop messages cannot guarantee safety.
