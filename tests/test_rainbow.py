import runpy
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

PROGRAM = Path(__file__).resolve().parents[1] / "programs" / "rainbow.py"
TRACK = ["white", "black", "black", "white"]
RED = ["red", "black", "black", "red"]


class RainbowTest(unittest.TestCase):
    def play(self, readings, stop=False, stick=()):
        self.bot = Mock()
        self.board = Mock()
        clock = Mock()
        clock.ticks_ms.side_effect = iter(range(0, 100000, 20))
        clock.ticks_diff.side_effect = lambda a, b: a - b
        self.board.quad_rgb_sensor.get_color_sta.side_effect = readings
        # Release A, press A, ride until stopped, exit at the next menu.
        buttons = iter(
            [
                False,
                True,
                *([False] * (len(readings) // 4)),
                stop,
            ]
        )
        directions = iter(stick)

        def pressed(button):
            if button == "up":
                self.direction = next(directions, None)
            if button in ("up", "down"):
                return self.direction == button
            return next(buttons)

        self.board.controller.is_press.side_effect = pressed
        modules = {"mbot2": self.bot, "cyberpi": self.board, "time": clock}
        with patch.dict("sys.modules", modules), self.assertRaises(StopIteration):
            runpy.run_path(str(PROGRAM))
        self.bot.EM_stop.assert_called_once_with("all")
        self.board.audio.stop.assert_called()

    def test_patch_plays_once_and_can_repeat_after_gap(self):
        self.play(RED * 5 + TRACK * 4 + RED, stop=True)
        self.assertEqual(self.board.audio.play_tone.call_args_list, [call(262)] * 2)
        self.assertEqual(self.bot.drive_speed.call_count, 10)

    def test_steers_toward_black_and_stops_on_b(self):
        self.play(TRACK + ["black"] + ["white"] * 6 + ["black"], stop=True)
        self.assertEqual(
            self.bot.drive_speed.call_args_list,
            [call(24, -24), call(0, -48), call(48, 0)],
        )

    def test_wide_line_inner_color_full_patch_and_recovery(self):
        self.play(
            ["black"] * 4
            + ["white", "blue", "black", "white"]
            + ["blue"] * 4
            + ["white"] * 4
            + TRACK,
            stop=True,
        )
        self.board.audio.play_tone.assert_called_once_with(392)
        self.assertEqual(
            self.bot.drive_speed.call_args_list,
            [call(24, -24), call(32, -16), call(18, -18), call(26, -10), call(24, -24)],
        )

    def test_prolonged_loss_stops_even_on_color(self):
        self.play(["red"] * 4 * 46)
        self.assertEqual(self.bot.drive_speed.call_count, 45)
        self.board.console.println.assert_any_call("Find black!")

    def test_speed_changes_once_per_push_and_respects_limits(self):
        stick = ["up", "up", None, "down"] + ["down", None] * 4 + ["up", None] * 7
        self.play(TRACK * len(stick), stop=True, stick=stick)
        speeds = [c.args[0] for c in self.bot.drive_speed.call_args_list]
        self.assertEqual(speeds[:4], [30, 30, 30, 24])
        self.assertEqual(min(speeds), 12)
        self.assertEqual(speeds[-2:], [48, 48])

    def test_speed_scales_turns_and_patches(self):
        self.play(
            ["black", "white", "white", "white"] + ["red"] * 4, stop=True, stick=["up"]
        )
        self.assertEqual(
            self.bot.drive_speed.call_args_list, [call(0, -60), call(22, -22)]
        )

    def test_sensor_exception_stops_motors(self):
        with self.assertRaises(OSError):
            self.play(TRACK + [OSError(), None, None, None])
        self.bot.EM_stop.assert_called_once_with("all")
        self.board.audio.stop.assert_called()
