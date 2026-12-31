import unittest
from pathlib import Path

from tool import program_compat as compat

PROGRAMS = Path(__file__).resolve().parents[1] / "programs"


class ProgramCompatTest(unittest.TestCase):
    def test_repository_programs_are_compatible(self):
        for path in sorted(PROGRAMS.glob("*.py")):
            compat.check(path.read_bytes(), str(path))

    def test_rejects_unavailable_modules(self):
        for source in (
            b"import requests\n",
            b"from pathlib import Path\n",
            b"from .local import value\n",
        ):
            with self.assertRaises(ValueError):
                compat.check(source, "test.py")

    def test_accepts_device_modules_and_single_argument_next(self):
        compat.check(
            b"import cyberpi, mbot2, time, uos\n"
            b"from math import sqrt\n"
            b"value = next(iter([]))\n",
            "test.py",
        )

    def test_rejects_two_argument_next_with_location(self):
        with self.assertRaisesRegex(
            ValueError, r"test\.py:2: two-argument next\(\)"
        ):
            compat.check(b"items = []\nvalue = next(iter(items), None)\n", "test.py")
