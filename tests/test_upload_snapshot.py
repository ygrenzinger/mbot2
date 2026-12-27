import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tool import upload_snapshot as snapshot


class ExperimentTests(unittest.TestCase):
    def test_inventory_and_bytes(self):
        with patch.object(
            snapshot,
            "read_raw",
            side_effect=[b"[('main1.py',0),('_xx_a.py',2)]", b"hi"],
        ):
            files = snapshot.capture()
        self.assertEqual(len(files), 9)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "trial"
            records = snapshot.save(folder, {}, files)["files"]
            self.assertIsNone(records["/flash/main2.py"])
            self.assertEqual(records["/flash/main1.py"]["size"], 0)
            self.assertEqual(
                (folder / records["/flash/_xx_a.py"]["sha256"]).read_bytes(), b"hi"
            )
            with self.assertRaises(FileExistsError):
                snapshot.save(folder, {}, files)

    def test_short_file(self):
        with (
            patch.object(snapshot, "read_raw", side_effect=[b"[('main1.py',2)]", b"x"]),
            self.assertRaises(RuntimeError),
        ):
            snapshot.capture()

    def test_retry(self):
        with patch.object(snapshot, "capture", side_effect=[{"a": b"a"}, {}, {}]):
            self.assertEqual(snapshot.verified_capture(), {})
        with (
            patch.object(snapshot, "capture", side_effect=[{}, RuntimeError(), {}]),
            self.assertRaises(RuntimeError),
        ):
            snapshot.verified_capture()

    @patch.object(snapshot.secrets, "token_hex", return_value="abcd")
    @patch.object(snapshot, "run")
    def test_raw(self, run, token):
        for replies in [[["old", 0]], [["abcd", 4], ["abcd", "00"]]]:
            with (
                patch.object(snapshot, "live", side_effect=replies),
                self.assertRaises(RuntimeError),
            ):
                snapshot.read_raw("data=b''")
        with patch.object(
            snapshot, "live", side_effect=[["abcd", 802], ["abcd", "00" * 400, "ff"]]
        ):
            self.assertEqual(snapshot.read_raw("data=b''"), bytes(400) + b"\xff")

    def test_marker(self):
        directory = Path(__file__).parent / "fixtures/meos"
        fixture = json.loads((directory / "SlotTestA.json").read_text())
        data = (directory / "SlotTestA.py").read_bytes()
        self.assertEqual(len(data), fixture["size"])
        checksum = 0
        for offset in range(0, len(data), 4):
            checksum ^= int.from_bytes(data[offset : offset + 4], "little")
        self.assertEqual(checksum.to_bytes(4, "little").hex(), fixture["xor"])

    def test_live_baseline(self):
        args = ["upload_snapshot.py", "--name", "Makeblock_test", "--address", "ABC"]
        with (
            patch.object(snapshot.sys, "argv", args),
            patch.dict(snapshot.os.environ),
            patch.object(snapshot, "live", return_value=list(range(8))) as live,
            patch.object(snapshot, "verified_capture") as capture,
            patch("builtins.print"),
        ):
            snapshot.main()
            live.assert_called_once_with(list(snapshot.FIELDS.values()))
            capture.assert_not_called()
            self.assertEqual(snapshot.os.environ["MBOT_BLE_ADDRESS"], "ABC")

    def test_compare(self):
        baseline = {
            "name": "Makeblock_test",
            "address": "ABC",
            "firmware": "44",
            "shield": "mbot2",
        }
        old = {"baseline": baseline, "files": {"/flash/main1.py": None}}
        new = {"baseline": baseline.copy(), "files": {"/flash/main1.py": {"size": 0}}}
        with patch("builtins.print") as output:
            snapshot.compare(old, new)
            output.assert_called_once_with("/flash/main1.py", None, "->", {"size": 0})
        new["baseline"]["address"] = "DEF"
        with self.assertRaises(ValueError):
            snapshot.compare(old, new)


class DiscoveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_exact_target(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock

        from tool import ble_proto

        def scanner(detection_callback):
            for name, address in [
                ("Makeblock_test2", "abc"),
                ("Makeblock_test", "def"),
                ("Makeblock_test", "abc"),
            ]:
                detection_callback(SimpleNamespace(address=address, name=name), None)
            return AsyncMock()

        with (
            patch.dict(
                snapshot.os.environ,
                MBOT_BLE_ADDRESS="ABC",
                MBOT_BLE_NAME="Makeblock_test",
            ),
            patch.object(ble_proto, "BleakScanner", scanner),
        ):
            device, name = await ble_proto.scan_for_prefix(timeout=0.1)
            self.assertEqual((device.address, name), ("abc", "Makeblock_test"))
