import asyncio
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from tool import meos_protocol as protocol
from tool import meos_upload as upload

FIXTURES = Path(__file__).parent / "fixtures" / "meos"
WIRE = json.loads((FIXTURES / "wire.json").read_text())
OK, ERROR, BAD_SUM = [bytes.fromhex(WIRE["simulated"][str(i)]) for i in (0, 1, 240)]
SCRIPT = bytes.fromhex("f3f906002801010000002af4")


class Codec(unittest.TestCase):
    def test_requests(self):
        for case in WIRE["cases"]:
            data = bytes.fromhex(case["data"])
            frames = list(protocol.requests(WIRE["path"], data))
            self.assertEqual([x.hex() for x in frames], case["frames"])
            self.assertEqual(
                len(protocol.FrameStream().feed(b"".join(frames))), len(frames)
            )
        marker = (FIXTURES / "SlotTestA.py").read_bytes()
        self.assertEqual(protocol.checksum(marker).hex(), "00464612")
        self.assertEqual(
            list(protocol.requests("x", "é".encode()))[1][-4:-2], b"\xc3\xa9"
        )

    def test_split_and_combined(self):
        for i in range(len(OK) + 1):
            stream = protocol.FrameStream()
            frames = stream.feed(OK[:i]) + stream.feed(OK[i:] + ERROR + BAD_SUM)
            self.assertEqual(list(map(protocol.status, frames)), [0, 1, 240])
        self.assertEqual(protocol.FrameStream().feed(OK[:-1]), [])

    def test_corruption(self):
        for i in (0, 1, 2, -1, -2):
            bad = bytearray(OK)
            bad[i] ^= 1
            with self.assertRaises(ValueError):
                protocol.FrameStream().feed(bad)
        for i in range(6):
            bad = bytearray(OK[4:-2])
            bad[i] ^= 1
            with self.assertRaises(ValueError):
                protocol.status(bad)


class Transport(unittest.IsolatedAsyncioTestCase):
    async def simulate(self, replies, actual=b"a" * 81):
        client = AsyncMock()
        client.is_connected = True
        self.client = client
        self.state = upload.Transfer("/flash/_xx_trial.py", "backup")
        self.inspect = AsyncMock(return_value=actual)
        char = SimpleNamespace(
            properties=["write-without-response"], max_write_without_response_size=180
        )

        async def send(*args, **kwargs):
            item = next(replies)
            if item == "disconnect":
                client.is_connected = False
                raise ConnectionError
            if item == "late":
                asyncio.get_running_loop().call_later(
                    0.1, client.start_notify.call_args.args[1], None, OK
                )
                return
            if item == "cancel":
                raise asyncio.CancelledError
            client.start_notify.call_args.args[1](None, item)

        client.write_gatt_char.side_effect = send
        with (
            patch.object(upload.ble, "connect", return_value=client),
            patch.object(upload.ble, "find_chars", return_value=(char, char)),
        ):
            await upload.trial(
                None, self.state, b"a" * 81, b"", self.inspect, timeout=0.05
            )

    async def test_complete(self):
        await self.simulate(iter([SCRIPT + OK, OK, OK]))
        self.assertEqual(self.state.acknowledged, 3)
        self.assertEqual(self.state.readback, "expected")
        self.client.disconnect.assert_awaited_once()

    async def test_readback_required(self):
        with self.assertRaisesRegex(RuntimeError, "mismatch"):
            await self.simulate(iter([OK] * 3), b"bad")

    async def test_stop_and_inspect(self):
        for replies, error in [
            ([ERROR], RuntimeError),
            ([OK, BAD_SUM], RuntimeError),
            ([OK + OK], RuntimeError),
            ([OK[:-1]], asyncio.TimeoutError),
            ([SCRIPT], asyncio.TimeoutError),
            (["late"], asyncio.TimeoutError),
            ([OK, "disconnect"], ConnectionError),
            ([OK, "cancel"], asyncio.CancelledError),
            ([OK[:-2] + b"\0\xf4"], ValueError),
        ]:
            with self.subTest(replies=replies), self.assertRaises(error):
                await self.simulate(iter(replies), b"")
            self.assertEqual(self.state.state, "uncertain")
            self.assertEqual(self.state.readback, "original")
            self.assertEqual(self.client.write_gatt_char.await_count, len(replies))
            self.client.disconnect.assert_awaited_once()
            self.inspect.assert_awaited_once()
