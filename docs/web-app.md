# Web application guide

The existing [Web Bluetooth spike](../app/README.md) is a single HTML page with
connection, battery, LED and experimental driving controls. It is a starting
point, not evidence that every function, browser, or failure case has been tested.
Follow its wheel-lifted test procedure before trying motion.

## Requirements and discovery

Use a browser/platform that supports Web Bluetooth, a secure context such as
HTTPS or `http://localhost`, and an explicit user gesture for device selection.
Availability and permissions vary by browser, OS, and device; see the
[compatibility matrix](conformance.md#compatibility-matrix). Only one BLE
central can use the robot at once.

The advertisement observed on the test device has no service UUID. Do not use a
service filter for discovery; allow access to the service separately:

```js
// Call directly from a user-initiated click handler.
const device = await navigator.bluetooth.requestDevice({
  filters: [{ namePrefix: 'Makeblock' }],
  optionalServices: [0xffe1],
});
```

Then connect, discover FFE1/FFE2/FFE3, subscribe to notifications, send the
online handshake, and follow the [protocol guide](ble-protocol.md). The device
chooser can be cancelled, and permission or connection can fail; present those
as recoverable states. Feature-detect `navigator.bluetooth` before offering
connection. Do not assume a browser can reconnect without user interaction.

To serve locally on the same computer:

```sh
python3 -m http.server 8000 --directory app
```

Open `http://localhost:8000/mbot2-control.html`. For Android, localhost refers
to the phone itself; use the `adb reverse` or HTTPS instructions in the
[spike README](../app/README.md). A plain HTTP LAN address is not a secure context.

## Suggested architecture

Keep UI, typed robot operations, protocol framing, and BLE transport separate:

```text
UI -> robot API -> frame encoder/response parser -> Web Bluetooth
```

A minimal read-only API could provide `connect()`, `getBattery()`,
`getFirmwareVersion()`, and `disconnect()`. Add LED operations only after
validating arguments. Reject invalid types and values rather than interpolating
untrusted text into Python. Prefer fixed command templates and narrowly parsed
responses. The browser app and on-device app use the same hardware concepts,
but the on-device app calls Python APIs directly rather than using BLE frames.

Model connection states explicitly: disconnected, selecting, connecting, ready,
and failed. Serialize writes, match response indices, bound timeouts, and clear
pending operations on disconnect. Handle notifications fragmented across events.
The [protocol guide](ble-protocol.md) contains the wire requirements.

## Motion is a separate safety milestone

The spike includes experimental driving, but its page-hide, pointer-release, and
disconnect stops are best effort. They cannot send a command after the link is
lost. Do not deploy unattended or safety-critical remote motion without an
independent, tested robot-side watchdog and a physical way to stop the robot.
Use bounded speeds and an explicit stop control, and test with wheels lifted.
