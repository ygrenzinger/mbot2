# mBot2 application documentation

Choose the path for your application:

- [Hardware and API reference](hardware.md): capabilities, units, safety, and the tested device profile.
- [On-device apps](on-device.md): MicroPython programs, REPL, and deployment limitations.
- [Standalone program upload plan](program-upload-plan.md) covers device experiments, the Python CLI and browser integration.
- [BLE protocol](ble-protocol.md): connection, framing, responses, and failure handling.
- [Web apps](web-app.md): browser requirements, architecture, and the existing Chrome spike.
- [Conformance and open questions](conformance.md): test vectors and a hardware test checklist.

These guides summarize [SPEC.md](../SPEC.md), the detailed research reference.
The repository's [AGENTS.md](../AGENTS.md) describes the local tools and robot
safety procedures. Vendor-derived API details and behavior observed on one
firmware version must not be assumed to apply to every device.

## Evidence labels

- **Observed**: recorded on the device described below or by the existing host tools;
  this is not a guarantee for other firmware.
- **Vendor**: derived from the Makeblock API or extension sources; hardware behavior
  may not have been tested.
- **Unverified**: a proposed behavior, incomplete workflow, or explicit test gap.

These documents do not imply that a new browser or hardware test was performed
when they were written. See the detailed reference for provenance of individual APIs.
