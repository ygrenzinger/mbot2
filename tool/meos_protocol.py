"""Binary MEOS file requests from SPEC §4.4. No BLE dependencies."""

import struct

PREFIX = b"\x01\x00\x5e"
CHUNK = 80


def checksum(data: bytes) -> bytes:
    lanes = bytearray(4)
    for i, byte in enumerate(data):
        lanes[i % 4] ^= byte
    return bytes(lanes)


def _frame(command, payload):
    content = PREFIX + struct.pack("<BH", command, len(payload)) + payload
    size = struct.pack("<H", len(content))
    return (
        bytes([243, (243 + sum(size)) & 255])
        + size
        + content
        + bytes([sum(content) & 255, 244])
    )


def head(path: str, data: bytes) -> bytes:
    return _frame(
        1, struct.pack("<BI", 0, len(data)) + checksum(data) + path.encode("utf8")
    )


def body(offset: int, chunk: bytes) -> bytes:
    if not 0 < len(chunk) <= CHUNK:
        raise ValueError("Invalid BODY size")
    return _frame(2, struct.pack("<I", offset) + chunk)


def requests(path, data):
    yield head(path, data)
    for offset in range(0, len(data), CHUNK):
        yield body(offset, data[offset : offset + CHUNK])


class FrameStream:
    """Strict framing. Never resynchronize inside an incomplete binary payload."""

    def __init__(self):
        self.buffer = bytearray()

    def feed(self, data):
        buf = self.buffer
        buf.extend(data)
        frames = []
        while len(buf) >= 4:
            if buf[0] != 243 or (243 + buf[2] + buf[3]) & 255 != buf[1]:
                raise ValueError("Invalid F3 header")
            size = int.from_bytes(buf[2:4], "little")
            if not 1 <= size <= 4090:
                raise ValueError("Invalid frame length")
            end = size + 6
            if len(buf) < end:
                break
            content = bytes(buf[4 : end - 2])
            if buf[end - 1] != 244 or sum(content) & 255 != buf[end - 2]:
                raise ValueError("Invalid checksum or terminator")
            frames.append(content)
            del buf[:end]
        return frames


def status(content: bytes) -> int:
    """Simulation profile only. Interpret SPEC byte 9 relative to content."""
    if len(content) != 10 or content[:6] != PREFIX + b"\xf0\x04\x00":
        raise ValueError("Unexpected MEOS response")
    return content[9]
