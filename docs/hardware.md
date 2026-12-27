# Hardware and API reference

The mBot2 combines a CyberPi board with an mBot2 shield. On-device programs use
`import cyberpi` and, for shield functions, `import mbot2`; live-mode expressions
can use the preloaded `cyberpi` namespace. API availability and behavior may
vary by firmware. Ranges below are documented or vendor UI ranges, not a promise
that the firmware validates inputs.

## CyberPi

| Capability | Interface and units | Evidence / limitations |
|---|---|---|
| Screen | 128 × 128 color display; `cyberpi.console.clear()`, `println(text)`, `set_font(size)` | Display dimensions observed in built-in programs; API from reference. Font sizes 12, 16, 24, 32. |
| LEDs | `cyberpi.led.on(r, g, b, index)`; indices 1–5 or `"all"`; `cyberpi.led.get_bri()` is output brightness 0–100 | Five LEDs observed; consult [LED reference](../SPEC.md#rgb-led-ring-cyberpi-5-leds) for full API. |
| Battery | `cyberpi.get_battery()` returns an integer percentage | 60 observed; runtime value varies. |
| Light | `cyberpi.get_bri()` or `get_brightness()`, 0–100 | Ambient light, **not** LED output brightness. |
| Microphone | `cyberpi.get_loudness('maximum' or 'average')`, 0–100 | API from reference; choose a supported mode. |
| Buttons and joystick | `cyberpi.controller.is_press('a')`, `'b'`, directions or `'middle'`; `cyberpi.joystick.get_x()/get_y()` | API and rest values in reference; axis range is not established here. |
| Motion | `get_acc('x'/'y'/'z')` in m/s²; `get_gyro(axis)` in °/s; `get_roll()/get_pitch()/get_yaw()` in degrees | Sensor readings observed; coordinate conventions and accuracy need application-specific validation. |
| Audio | Speaker and microphone; `cyberpi.audio` | See [audio reference](../SPEC.md#audio) for API and vendor-derived ranges. |

## Shield

| Capability | Interface and units | Evidence / limitations |
|---|---|---|
| Encoder motors | `mbot2.drive_speed(left, -right)` in RPM; `mbot2.EM_stop('all')` | On this robot EM1 is left and EM2 is right (inverted). For other robots, check wheel direction on your assembly. Speed limits are not established here. |
| DC motor ports | `mbot2.motor_set(power, port)`, documented power −100 to 100%; `mbot2.motor_stop('all')` | Ports M1/M2; API from reference. |
| Servos | `mbot2.servo_set(angle, port)`, documented 0–180° | Ports S1–S4; attachment behavior not independently verified here. |
| Shield battery | `cyberpi.get_extra_battery()` returns an integer percentage | 0 observed; do not interpret it as proof of battery condition without checking the hardware. |
| Extensions | Pins, LED strips and external sensors | Consult [shield](../SPEC.md#9-python-api-mbot2-shield-mbot2) and [extension](../SPEC.md#11-python-api-extension-sensors-and-devices) references for port-specific limitations. |

Before moving motors or servos, lift the wheels or place the robot on a clear
floor, use conservative bounded values, supervise it, and stop afterward. A
lost BLE connection is **not** a verified motor stop. See
[safety](../AGENTS.md#10-safety) and [conformance](conformance.md).

## Tested-device profile

Prior probing recorded firmware API `44.01.016`, MicroPython banner
`44.01.008-16-g7e26a976-dirty`, shield `mbot2`, and advertised name
`Makeblock_LEECE334309BA6`. The active slot was `main1.py`; the retrieved user
slots were empty at that time. The macOS peripheral identifier, batteries,
calibration, language, filesystem, and BLE name are **unit-specific and may
change**. USB did not enumerate on the test host; this does not establish that
USB is unavailable on other hosts. Full profile: [SPEC §1](../SPEC.md#1-device-summary).
