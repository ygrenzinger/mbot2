import runpy
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

PROGRAM = Path(__file__).resolve().parents[1] / "programs" / "rainbow.py"
TRACK = ["white", "black", "black", "white"]
RED = ["red", "black", "black", "red"]


class RainbowTest(unittest.TestCase):
    def play(self, readings, stop=False):
        self.bot = Mock()
        self.board = Mock()
        clock = Mock()
        clock.ticks_ms.side_effect = iter(range(0, 100000, 20))
        clock.ticks_diff.side_effect = lambda a, b: a - b
        self.board.quad_rgb_sensor.get_color_sta.side_effect = readings
        # Release A, press A, ride until stopped, exit at the next menu.
        self.board.controller.is_press.side_effect = [
            False,
            True,
            *([False] * (len(readings) // 4)),
            stop,
            StopIteration,
        ]
        modules = {"mbot2": self.bot, "cyberpi": self.board, "time": clock}
        with patch.dict("sys.modules", modules), self.assertRaises(StopIteration):
            runpy.run_path(str(PROGRAM))
        self.bot.EM_stop.assert_called_once_with("all")
        self.board.audio.stop.assert_called()

    def test_patch_plays_once_and_can_repeat_after_gap(self):
        self.play(RED * 5 + TRACK * 4 + RED + ["white"] * 4)
        self.assertEqual(self.board.audio.play_tone.call_args_list, [call(262)] * 2)
        self.assertEqual(self.bot.drive_speed.call_count, 10)

    def test_steers_toward_black_and_stops_on_b(self):
        self.play(TRACK + ["black"] + ["white"] * 6 + ["black"], stop=True)
        self.assertEqual(
            self.bot.drive_speed.call_args_list,
            [call(24, -24), call(0, -48), call(48, 0)],
        )

    def test_sensor_exception_stops_motors(self):
        with self.assertRaises(OSError):
            self.play(TRACK + [OSError(), None, None, None])
        self.bot.EM_stop.assert_called_once_with("all")
        self.board.audio.stop.assert_called()
