"""Stop-and-wait trial transport. Timing and finalization remain unverified."""

import asyncio
import re
from dataclasses import dataclass

from . import ble_proto as ble
from .meos_protocol import FrameStream, requests, status


@dataclass
class Transfer:
    destination: str
    backup: str
    acknowledged: int = 0
    state: str = "not started"
    readback: str = "unchecked"


async def _exchange(client, transfer, data, timeout):
    write, notify = ble.find_chars(client)
    if not write or not notify:
        raise RuntimeError("Missing BLE characteristics")
    stream = FrameStream()
    replies = asyncio.Queue()
    pending = False

    def receive(_, packet):
        nonlocal pending
        try:
            for content in stream.feed(packet):
                if content[0] == 0x28:
                    continue
                code = status(content)
                if not pending:
                    raise RuntimeError("Unsolicited or duplicate reply")
                pending = False
                replies.put_nowait(code)
        except (ValueError, RuntimeError) as error:
            replies.put_nowait(error)

    await asyncio.wait_for(client.start_notify(notify, receive), timeout)
    for frame in requests(transfer.destination, data):
        if not client.is_connected:
            raise ConnectionError("Disconnected")
        if not replies.empty() or stream.buffer:
            raise RuntimeError("Unexpected reply before request")
        pending = True
        transfer.state = "uncertain"
        await asyncio.wait_for(
            ble.write_char(client, write, frame, retry=False), timeout
        )
        result = await asyncio.wait_for(replies.get(), timeout)
        if isinstance(result, Exception):
            raise result
        if result:
            raise RuntimeError(
                {1: "Upload rejected", 240: "File checksum error"}.get(
                    result, f"MEOS error {result}"
                )
            )
        if not replies.empty() or stream.buffer or not client.is_connected:
            raise RuntimeError("Ambiguous acknowledgement")
        transfer.acknowledged += 1
    transfer.state = "acknowledged"


async def trial(device, transfer, data, original, inspect_file, timeout=5):
    """Use only with an isolated test destination and verified backup.

    inspect_file reconnects independently after disconnect, including on cancellation.
    """
    if not re.fullmatch(
        r"/flash/(?:main[1-8]|_xx_[A-Za-z_][A-Za-z0-9_]{0,31})\.py",
        transfer.destination,
    ):
        raise ValueError("Invalid trial destination")
    client = await ble.connect(device)
    try:
        try:
            await _exchange(client, transfer, data, timeout)
        finally:
            await asyncio.wait_for(ble.disconnect(client), timeout)
    finally:
        if transfer.state != "not started":
            try:
                actual = await asyncio.wait_for(inspect_file(transfer.destination), 600)
                transfer.readback = (
                    "expected"
                    if actual == data
                    else "original"
                    if actual == original
                    else "mismatch"
                )
            except Exception as error:  # noqa: BLE001 - preserve the original transfer failure
                transfer.readback = f"inspection failed ({error})"
    if transfer.readback != "expected":
        transfer.state = "uncertain"
        raise RuntimeError(
            f"Read-back {transfer.readback}. Check backup {transfer.backup}"
        )
