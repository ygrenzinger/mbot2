# MEOS examples

The SlotTest files are finite display probes. SlotTestA.json records the
vendor path prediction and expected checksum for the exact source bytes.

wire.json contains offline vectors derived from SPEC §4.4. A separate
reference calculation used little-endian integer XOR of four-byte groups,
integer byte lists and additive frame checksums without importing the
production encoder. The path exercises UTF-8 at the codec level. Longer
payloads include a complete nested online handshake.

The simulated replies interpret byte 9 as a zero-based index in the
unwrapped content, following three reserved zero bytes. This is a hypothesis.
The fake transport expects one reply per HEAD and BODY, with no separate
finalization. Duplicate replies arriving during another request cannot be
distinguished without correlation evidence. Replace these examples with
independently captured replies and verify timing, offset semantics and
empty-file finalization before enabling writes or freezing browser fixtures.
