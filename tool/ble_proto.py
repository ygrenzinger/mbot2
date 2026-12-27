"""Shared BLE transport and Makeblock f3/f4 protocol helpers.

Implements the Makeblock f3/f4 protocol on top of the cross-platform ``bleak``
library (CoreBluetooth on macOS, WinRT on Windows, BlueZ/D-Bus on Linux).

Frames:
  f3 [hdr_check] [datalen_lo] [datalen_hi] [type] [mode] [idx_lo] [idx_hi] [data...] [cksum] f4
  hdr_check = ((datalen >> 8) + (datalen & 0xff) + 0xf3) & 0xff
  For a script: type=0x28, data = [len_lo, len_hi, utf8(script)]
  cksum = (type + mode + idx_lo + idx_hi + sum(data)) & 0xff
  mode 1 = run with response, mode 0 = fire and forget
  online mode frame: f3 f6 03 00 0d 00 01 0e f4
"""

from __future__ import annotations

import asyncio
import inspect
import os
from dataclasses import dataclass
from typing import Optional

from bleak import BleakClient, BleakScanner

SERVICE_UUID = "0000ffe1-0000-1000-8000-00805f9b34fb"
NOTIFY_UUID = "0000ffe2-0000-1000-8000-00805f9b34fb"
WRITE_UUID = "0000ffe3-0000-1000-8000-00805f9b34fb"

ONLINE_MODE_FRAME = bytes([0xF3, 0xF6, 0x03, 0x00, 0x0D, 0x00, 0x01, 0x0E, 0xF4])
REPL_MODE_SCRIPT = (
    "global_objects.communication_o.enable_protocol("
    "global_objects.communication_o.REPL_PROTOCOL_GROUP_ID)"
)

DEFAULT_NAME_PREFIX = "Makeblock"


def hexd(data: bytes) -> str:
    """Space-separated lowercase hex."""
    return " ".join(f"{b:02x}" for b in data)


def script_frame(script: str, idx: int, mode: int = 1) -> bytes:
    """Build an f3/f4 script frame (type 0x28)."""
    s = script.encode("utf-8")
    data = bytes([len(s) & 0xFF, (len(s) >> 8) & 0xFF]) + s
    datalen = len(data) + 4
    hdr_check = ((datalen >> 8) + (datalen & 0xFF) + 0xF3) & 0xFF
    idx_lo, idx_hi = idx & 0xFF, (idx >> 8) & 0xFF
    out = bytearray(
        [0xF3, hdr_check, datalen & 0xFF, (datalen >> 8) & 0xFF, 0x28, mode & 0xFF, idx_lo, idx_hi]
    )
    out += data
    cksum = (0x28 + (mode & 0xFF) + idx_lo + idx_hi + sum(data)) & 0xFF
    out.append(cksum)
    out.append(0xF4)
    return bytes(out)


@dataclass
class Response:
    type: int
    idx: int
    payload: bytes
    raw: str


class F3Parser:
    """Byte-stream reassembly of f3/f4 frames."""

    def __init__(self) -> None:
        self._buf: bytearray = bytearray()
        self._receiving = False
        self._datalen = 0

    def feed(self, data: bytes | bytearray) -> list[Response]:
        out: list[Response] = []
        for b in data:
            r = self._feed_byte(b)
            if r is not None:
                out.append(r)
        return out

    def _feed_byte(self, byte: int) -> Optional[Response]:
        buf = self._buf
        buf.append(byte)
        if len(buf) > 3:
            n = len(buf)
            b3, b2, b1, b0 = buf[n - 4], buf[n - 3], buf[n - 2], buf[n - 1]
            if b3 == 0xF3 and ((b0 + b1 + b3) & 0xFF) == b2:
                self._buf = bytearray([0xF3, b2, b1, b0])
                self._datalen = b1 + (b0 << 8)
                self._receiving = True
        buf = self._buf
        if self._receiving:
            expected = self._datalen + 6
            if len(buf) == expected and buf[0] == 0xF3:
                frame = bytes(buf)
                self._buf = bytearray()
                self._receiving = False
                self._datalen = 0
                return self._parse(frame)
            if len(buf) > 4096:
                self._buf = bytearray()
                self._receiving = False
                self._datalen = 0
        elif len(buf) > 64:
            self._buf = bytearray(buf[-4:])
        return None

    @staticmethod
    def _parse(frame: bytes) -> Optional[Response]:
        if len(frame) < 8:
            return None
        ftype = frame[4]
        if ftype == 0x28:
            if len(frame) < 10:
                return None
            idx = frame[6] | (frame[7] << 8)
            data = frame[8:-2]
            if len(data) < 2:
                return None
            payload = bytes(data[2:])
            raw = payload.decode("utf-8", errors="replace")
            return Response(type=ftype, idx=idx, payload=payload, raw=raw)
        return Response(type=ftype, idx=0, payload=b"", raw="")


def advertisement_name(device, adv=None) -> str:
    """Best-effort advertised name: local_name first, then device.name."""
    name = None
    if adv is not None:
        name = getattr(adv, "local_name", None)
    if not name:
        name = getattr(device, "name", None)
    return name or ""


async def scan_for_prefix(prefix: str = DEFAULT_NAME_PREFIX, timeout: float = 10.0):
    """Scan with NO service filter (the advertisement has services=[]) and return
    the first device whose advertised name starts with ``prefix``, or None."""
    loop = asyncio.get_running_loop()
    done: asyncio.Future = loop.create_future()

    exact_name = os.getenv("MBOT_BLE_NAME")
    address = os.getenv("MBOT_BLE_ADDRESS")

    def cb(device, adv):
        if done.done():
            return
        name = advertisement_name(device, adv)
        if exact_name and name != exact_name:
            return
        if address and device.address.casefold() != address.casefold():
            return
        if name.startswith(prefix):
            done.set_result((device, name))

    scanner = BleakScanner(detection_callback=cb)
    await scanner.start()
    try:
        try:
            return await asyncio.wait_for(done, timeout=timeout)
        except asyncio.TimeoutError:
            return None
    finally:
        try:
            await scanner.stop()
        except Exception:
            pass


async def _maybe_await(value):
    if inspect.isawaitable(value):
        return await value
    return value


async def connect(device, timeout: float = 20.0) -> BleakClient:
    client = BleakClient(device)
    try:
        await asyncio.wait_for(_maybe_await(client.connect()), timeout=timeout)
    except asyncio.TimeoutError:
        raise TimeoutError("connect timed out") from None
    return client


async def disconnect(client: BleakClient) -> None:
    try:
        await _maybe_await(client.disconnect())
    except Exception:
        pass


def _matches(uuid: str, full: str) -> bool:
    """Match a full 128-bit UUID or a 16-bit short form ('ffe2')."""
    u = str(uuid).lower()
    short = full[4:8]
    return u == full or u == short or u.startswith(f"0000{short}-") or u.endswith(f"-{short}")


def find_chars(client: BleakClient):
    """Return (write_char, notify_char) matching FFE3 / FFE2, or (None, None)."""
    write_char = None
    notify_char = None
    try:
        services = client.services
    except Exception:
        services = []
    for service in services or []:
        for c in getattr(service, "characteristics", []) or []:
            if _matches(c.uuid, WRITE_UUID):
                write_char = c
            elif _matches(c.uuid, NOTIFY_UUID):
                notify_char = c
    return write_char, notify_char


def _char_props(char) -> set[str]:
    props = getattr(char, "properties", None) or []
    return {str(p).lower() for p in props}


def _mtu_chunk_size(client: BleakClient, char) -> int:
    """Max bytes for one write.

    Prefers bleak's per-characteristic max_write_without_response_size, then
    the negotiated ATT MTU (default 23 -> 20 payload bytes), as enforced on
    Windows/Linux stacks that do not auto-negotiate a larger MTU.
    """
    try:
        m = getattr(char, "max_write_without_response_size", None)
        if m and int(m) >= 20:
            return int(m)
    except Exception:
        pass
    try:
        mtu = int(client.mtu_size)
        if mtu >= 23:
            return mtu - 3
    except Exception:
        pass
    return 20


async def write_char(client: BleakClient, char, data: bytes, *, retry: bool = True) -> None:
    """Write ``data`` to the FFE3 characteristic.

    Uses write-without-response when supported and
    chunks to the negotiated MTU so it works on stacks that enforce the
    23-byte default (typical on Windows/Linux without MTU negotiation).
    """
    props = _char_props(char)
    response = "write-without-response" not in props
    chunk = _mtu_chunk_size(client, char)
    for i in range(0, len(data), chunk):
        part = data[i : i + chunk]
        try:
            await client.write_gatt_char(char, part, response=response)
        except Exception:
            if response or not retry:
                raise
            # Some stacks reject without-response on this characteristic.
            await client.write_gatt_char(char, part, response=True)
        if i + chunk < len(data):
            await asyncio.sleep(0.015)


def extract_repl_reply(buf: bytes) -> tuple[bytes, bytes, bool]:
    """Parse a raw-REPL reply ``OK <stdout> 0x04 <stderr> 0x04 >``.

    Returns (stdout, stderr, ok_found). Stderr is taken up to the second 0x04.
    """
    ok = buf.find(b"OK")
    if ok < 0:
        return b"", b"", False
    after = ok + 2
    e1 = buf.find(0x04, after)
    if e1 < 0:
        return b"", b"", False
    e2 = buf.find(0x04, e1 + 1)
    if e2 < 0:
        return b"", b"", True
    return buf[after:e1], buf[e1 + 1 : e2], True


def repl_reply_complete(buf: bytes) -> bool:
    """True when buf contains the raw-REPL reply terminator (two 0x04 + '>')."""
    return buf.count(0x04) >= 2 and buf.endswith(b">")
