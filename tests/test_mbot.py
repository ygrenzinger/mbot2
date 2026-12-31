import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tool import mbot
from tool import program_slots as slots
from tool import upload_snapshot as snapshot

DEVICE = {
    "name": "Makeblock_x",
    "address": "ABC",
    "firmware": slots.FIRMWARE,
    "shield": "mbot2",
    "run_file_name": "main1.py",
}


class CLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name) / "backup"
        self.path = Path(tmp.name) / "hello.py"
        self.path.write_bytes(b"print(1)")
        self.args = ["upload", str(self.path), "--slot", "2"]
        for target in (
            "builtins.print",
            "tool.upload_snapshot.run",
            "tool.mbot.discover",
        ):
            mock = patch(target)
            self.addCleanup(mock.stop)
            setattr(self, target.split(".")[-1] + "_mock", mock.start())

    def test_offline(self):
        self.assertEqual(mbot.main(self.args + ["--dry-run"]), 0)
        for data in (b"", b"\xff", b"\0", b"a" * (slots.MAX_SOURCE + 1)):
            self.path.write_bytes(data)
            self.assertEqual(mbot.main(self.args), 1)
        for name in ("bad-name.py", "bad.txt", ".py"):
            with self.assertRaises(ValueError):
                slots.source(self.path.with_name(name))
        self.discover_mock.assert_not_called()
        self.run_mock.assert_not_called()

    def test_positional_and_conflicting_slots(self):
        args = ["upload", str(self.path), "2", "--dry-run"]
        self.assertEqual(mbot.main(args), 0)
        self.assertEqual(mbot.main(args + ["--slot", "3"]), 2)
        self.assertEqual(mbot.main(["clear", "9", "--yes"]), 2)
        self.discover_mock.assert_not_called()

    def test_upload_rejects_incompatible_program_offline(self):
        for source in (
            b"import requests\n",
            b"value = next(iter([]), None)\n",
        ):
            self.path.write_bytes(source)
            self.assertEqual(mbot.main(self.args), 1)
            self.assertEqual(mbot.main(self.args + ["--dry-run"]), 1)
        self.discover_mock.assert_not_called()
        self.run_mock.assert_not_called()

    def test_download_and_clear(self):
        with (
            patch.object(mbot, "identify", return_value=DEVICE),
            patch.object(snapshot, "read_raw", return_value=b"saved") as read,
            patch.object(slots, "replace") as write,
        ):
            output = self.path.parent / "copy.py"
            args = ["download", "3", "-o", str(output)]
            self.assertEqual(mbot.main(args), 0)
            self.assertEqual(output.read_bytes(), b"saved")
            self.assertEqual(mbot.main(args), 1)
            read.assert_called_once()
            self.assertIn("/flash/main3.py", read.call_args.args[0])
            with patch.object(mbot.typer, "confirm", side_effect=mbot.typer.Abort):
                self.assertEqual(mbot.main(["clear", "3"]), 1)
            write.assert_not_called()
            self.assertEqual(mbot.main(["clear", "3", "--yes"]), 0)
            write.assert_called_once_with(3, None, b"", overwrite=True)

    def test_run_requires_fresh_result(self):
        from unittest.mock import Mock

        robot = Mock()
        namespace = {"open": lambda path, mode: self.path.open(mode), "cyberpi": robot}

        def execute(module, code):
            exec(code, namespace)  # noqa: S102 - offline MicroPython simulation

        self.run_mock.side_effect = execute
        with (
            patch.object(mbot, "identify", return_value=DEVICE),
            patch.object(
                snapshot,
                "live",
                side_effect=lambda queries: [namespace[q] for q in queries],
            ),
        ):
            self.assertEqual(mbot.main(["run", "2"]), 0)
            robot.mbot2.EM_stop.assert_called_once_with("all")
            robot.mbot2.motor_stop.assert_called_once_with("all")
            self.run_mock.side_effect = None
            self.assertEqual(mbot.main(["run", "2"]), 1)

    def test_stop(self):
        self.discover_mock.return_value = ("Makeblock_x", "ABC")
        with patch.dict(mbot.os.environ), patch.object(snapshot, "live") as live:
            self.assertEqual(mbot.main(["stop"]), 0)
            live.assert_called_once_with(
                [
                    "cyberpi.mbot2.EM_stop('all')",
                    "cyberpi.mbot2.motor_stop('all')",
                    "cyberpi.stop_all()",
                ]
            )

    def test_firmware(self):
        self.discover_mock.return_value = ("Makeblock_x", "ABC")
        with (
            patch.dict(mbot.os.environ),
            patch.object(snapshot, "live", return_value=[None] * len(snapshot.FIELDS)),
        ):
            self.assertEqual(mbot.main(self.args), 1)
        self.run_mock.assert_not_called()

    def test_guard(self):
        with (
            patch.object(mbot, "identify", return_value=DEVICE),
            patch.object(slots, "backup", return_value={"main2.py": b"occupied"}),
            patch.object(slots, "replace") as write,
        ):
            self.assertEqual(mbot.main(self.args + ["--backup"]), 1)
            self.print_mock.assert_any_call(
                "mbot: Occupied destination requires --overwrite", file=mbot.sys.stderr
            )
            write.assert_not_called()
        self.run_mock.assert_not_called()

    def test_backup_restore(self):
        files = dict.fromkeys(snapshot.SLOTS, b"")
        with (
            patch.object(mbot, "identify", return_value=DEVICE),
            patch.object(snapshot, "verified_capture", return_value=files),
        ):
            self.assertEqual(mbot.main(["backup", "--output", str(self.folder)]), 0)

        for device, path in [
            (dict(DEVICE, address="wrong"), "/flash/main2.py"),
            (DEVICE, "/flash/_xx_missing.py"),
        ]:
            with self.assertRaises(ValueError):
                slots.load_backup(self.folder, device, path)
        next(p for p in self.folder.iterdir() if p.name != "manifest.json").write_bytes(
            b"changed"
        )
        with self.assertRaises(ValueError):
            slots.load_backup(self.folder, DEVICE, "/flash/main2.py")
        self.run_mock.assert_not_called()

    def test_simulated_replacement_and_restore(self):
        files = dict.fromkeys(snapshot.SLOTS, b"")
        remote = self.folder.parent / "main2.py"
        remote.write_bytes(b"")
        self.path.write_bytes("print('é')\n".encode() * 170)
        namespace = {}

        def slot_open(path, mode):
            self.assertEqual(path, "/flash/main2.py")
            return remote.open(mode)

        namespace["open"] = slot_open

        def run(module, code):
            self.assertEqual(module, "repl_run")
            exec(code, namespace)  # noqa: S102 - offline MicroPython simulation
            return ""

        def live(expressions):
            return [eval(expr, namespace) for expr in expressions]

        def capture():
            return dict(files, **{"main2.py": remote.read_bytes()})

        self.run_mock.side_effect = run
        with (
            patch.object(mbot, "identify", return_value=DEVICE),
            patch.object(snapshot, "live", side_effect=live),
            patch.object(snapshot, "verified_capture", side_effect=capture),
            patch.object(Path, "home", return_value=self.folder.parent),
        ):
            self.assertEqual(mbot.main(self.args + ["--backup"]), 0)
            self.assertEqual(remote.read_bytes(), self.path.read_bytes())
            folder = next((self.folder.parent / ".mbot2-backups").iterdir())
            self.assertEqual(slots.load_backup(folder, DEVICE, "/flash/main2.py"), b"")
            self.assertEqual(
                mbot.main(["restore", str(folder), "--slot", "2", "--overwrite"]), 0
            )
            self.assertEqual(remote.read_bytes(), b"")

            with patch.object(slots, "backup") as backup:
                self.assertEqual(mbot.main(self.args), 0)
                self.assertEqual(remote.read_bytes(), self.path.read_bytes())
                self.path.write_bytes(b"pass")
                self.assertEqual(mbot.main(self.args), 1)
                self.assertNotEqual(remote.read_bytes(), b"pass")
                self.assertEqual(mbot.main(self.args + ["--overwrite"]), 0)
                self.assertEqual(remote.read_bytes(), b"pass")
                backup.assert_not_called()

    def test_failed_staging_never_opens_for_write(self):
        for reads in ([b"changed"], [b"old", b"partial"]):
            with (
                patch.object(snapshot, "read_raw", side_effect=reads),
                self.assertRaisesRegex(RuntimeError, "No write attempted"),
            ):
                slots.replace(2, b"old", b"new")
        self.assertFalse(
            any("'wb'" in call.args[1] for call in self.run_mock.call_args_list)
        )

    def test_device_compile_failure_never_opens_for_write(self):
        namespace = {}
        self.run_mock.side_effect = lambda module, code: (
            namespace.__setitem__("_mbot_compile_token", "failed") or ""
            if "compile(" in code
            else ""
        )
        with (
            patch.object(
                snapshot, "read_raw", side_effect=[b"old", b"def ("]
            ),
            patch.object(
                snapshot,
                "live",
                side_effect=lambda queries: [namespace[q] for q in queries],
            ),
            self.assertRaisesRegex(ValueError, "Device rejected program source"),
        ):
            slots.replace(2, b"old", b"def (")
        self.assertFalse(
            any("'wb'" in call.args[1] for call in self.run_mock.call_args_list)
        )

    def test_uncertain_write_inspected_once(self):
        import re

        compile_tokens = []

        def run(module, code):
            if "compile(" in code:
                compile_tokens.append(
                    re.search(r"_mbot_compile_token = '([0-9a-f]+)'", code).group(1)
                )
                return ""
            if compile_tokens:
                raise RuntimeError("disconnect")
            return ""

        self.run_mock.side_effect = run
        with (
            patch.object(
                snapshot, "read_raw", side_effect=[b"old", b"new", b"partial"]
            ) as inspect,
            patch.object(
                snapshot,
                "live",
                side_effect=lambda queries: [compile_tokens[-1]],
            ),
            self.assertRaisesRegex(RuntimeError, "matches neither"),
        ):
            slots.replace(2, b"old", b"new")
        self.assertEqual(self.run_mock.call_count, 3)
        self.assertEqual(inspect.call_count, 3)

    def test_slot_paths(self):
        for slot in range(1, 9):
            self.assertEqual(slots.slot_path(slot), f"/flash/main{slot}.py")
        for slot in (0, 9, True, "../boot"):
            with self.assertRaises(ValueError):
                slots.slot_path(slot)


class Discovery(unittest.IsolatedAsyncioTestCase):
    async def test_exact_address_required_for_multiple_robots(self):
        from types import SimpleNamespace

        found = {
            key: (SimpleNamespace(address=key, name="Makeblock_" + key), None)
            for key in ("A", "B")
        }
        with patch.object(mbot.ble.BleakScanner, "discover", return_value=found):
            for address in (None, "C"):
                with self.assertRaises(ValueError):
                    await mbot.discover(address)
            self.assertEqual(await mbot.discover("b"), ("Makeblock_B", "B"))
