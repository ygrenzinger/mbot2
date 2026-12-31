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
        # Release A, poll menu stick (while A stays unpressed), press A, ride until stopped, exit at the next menu.
        buttons = iter(
            [
                False,
                *([False] * len(stick)),
                True,
                *([False] * (len(readings) // 4)),
                stop,
            ]
        )
        directions = iter(stick)
        self.direction = None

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

    def test_prolonged_blank_loss_stops(self):
        self.play(["white"] * 4 * 46)
        self.assertEqual(self.bot.drive_speed.call_count, 45)
        self.board.console.println.assert_any_call("Find black!")

    def test_prolonged_color_patch_does_not_count_as_lost(self):
        self.play(["red"] * 4 * 46, stop=True)
        self.assertEqual(self.bot.drive_speed.call_count, 46)
        self.board.audio.play_tone.assert_called_once_with(262)
        self.assertNotIn(call("Find black!"), self.board.console.println.call_args_list)

    def test_color_patch_steers_toward_colored_eyes(self):
        self.play(
            ["white", "red", "red", "white"]
            + ["white", "red", "white", "white"]
            + TRACK,
            stop=True,
        )
        self.assertEqual(
            self.bot.drive_speed.call_args_list,
            [call(18, -18), call(10, -26), call(24, -24)],
        )

    def test_blank_gap_sweeps_when_no_side_is_remembered(self):
        self.play(TRACK + ["white"] * 4 * 20, stop=True)
        calls = self.bot.drive_speed.call_args_list
        gap_calls = calls[1:]
        self.assertNotIn(call(18, -18), gap_calls)
        self.assertIn(call(28, -8), gap_calls)
        self.assertIn(call(8, -28), gap_calls)

    def test_menu_speed_changes_once_per_push_and_updates_leds(self):
        stick = ["up", "up", None, "down"] + ["down", None] * 4 + ["up", None] * 7
        self.play(TRACK, stop=True, stick=stick)
        self.assertEqual(self.bot.drive_speed.call_args_list, [call(48, -48)])
        self.board.console.println.assert_any_call("Speed: 24")
        self.board.console.println.assert_any_call("Speed: 12")
        self.board.console.println.assert_any_call("Speed: 48")
        # Default 24 lights 3 yellow LEDs; max 48 lights 5 red LEDs.
        for led in (1, 2, 3):
            self.board.led.on.assert_any_call(255, 180, 0, led)
        for led in (1, 2, 3, 4, 5):
            self.board.led.on.assert_any_call(255, 0, 0, led)

    def test_menu_speed_scales_turns_and_patches_and_ignores_stick_during_ride(self):
        bot = Mock()
        board = Mock()
        clock = Mock()
        clock.ticks_ms.side_effect = iter(range(0, 100000, 20))
        clock.ticks_diff.side_effect = lambda a, b: a - b
        readings = ["black", "white", "white", "white"] + ["red"] * 4
        board.quad_rgb_sensor.get_color_sta.side_effect = readings
        # Release A, press up on menu, press A, ride 2 ticks, exit at next menu.
        buttons = iter([False, False, True, False, False, True])
        stick = iter(["up"])
        current_dir = [None]

        def pressed(button):
            if button == "up":
                current_dir[0] = next(stick, "down")
                return current_dir[0] == "up"
            if button == "down":
                return current_dir[0] == "down"
            return next(buttons)

        board.controller.is_press.side_effect = pressed
        modules = {"mbot2": bot, "cyberpi": board, "time": clock}
        with patch.dict("sys.modules", modules), self.assertRaises(StopIteration):
            runpy.run_path(str(PROGRAM))
        self.assertEqual(bot.drive_speed.call_args_list, [call(0, -60), call(22, -22)])
        # Stick was never polled as "down" during the ride, so speed stayed 30.
        board.console.println.assert_any_call("Speed: 30")

    def test_speed_persists_across_runs(self):
        bot = Mock()
        board = Mock()
        clock = Mock()
        clock.ticks_ms.side_effect = iter(range(0, 100000, 20))
        clock.ticks_diff.side_effect = lambda a, b: a - b
        board.quad_rgb_sensor.get_color_sta.side_effect = TRACK * 2
        # Menu 1: release A, up -> 30, press A; ride 1: tick, pause (B);
        # Menu 2: release A, press A; ride 2: tick, pause (B); Menu 3: exit.
        buttons = iter([False, False, True, False, True, False, False, True, False, True])
        stick = iter(["up"])
        current_dir = [None]

        def pressed(button):
            if button == "up":
                current_dir[0] = next(stick, None)
                return current_dir[0] == "up"
            if button == "down":
                return False
            return next(buttons)

        board.controller.is_press.side_effect = pressed
        modules = {"mbot2": bot, "cyberpi": board, "time": clock}
        with patch.dict("sys.modules", modules), self.assertRaises(StopIteration):
            runpy.run_path(str(PROGRAM))
        self.assertEqual(
            bot.drive_speed.call_args_list, [call(30, -30), call(30, -30)]
        )
        # Menu 2 still shows the retained speed of 30.
        board.console.println.assert_any_call("Speed: 30")

    def test_low_speed_gap_clamps_turn_and_keeps_inner_wheel_forward(self):
        bot = Mock()
        board = Mock()
        clock = Mock()
        clock.ticks_ms.side_effect = iter(range(0, 100000, 20))
        clock.ticks_diff.side_effect = lambda a, b: a - b
        # One strong right-edge hit sets bias at high offset, then a blank gap.
        board.quad_rgb_sensor.get_color_sta.side_effect = [
            "white", "white", "white", "black",
            "white", "white", "white", "white",
        ]
        # Menu: release A, down, release, down -> 12, press A; ride 2 ticks; pause (B).
        buttons = iter([False, False, False, False, True, False, False, True])
        stick = iter(["down", None, "down"])
        current_dir = [None]

        def pressed(button):
            if button == "up":
                return False
            if button == "down":
                current_dir[0] = next(stick, None)
                return current_dir[0] == "down"
            return next(buttons)

        board.controller.is_press.side_effect = pressed
        modules = {"mbot2": bot, "cyberpi": board, "time": clock}
        with patch.dict("sys.modules", modules), self.assertRaises(StopIteration):
            runpy.run_path(str(PROGRAM))
        # At 12 RPM limit is 5: slow=9, turn=5 -> inner wheel 4 (never reverse).
        self.assertEqual(
            bot.drive_speed.call_args_list, [call(24, 0), call(14, -4)]
        )

    def test_sensor_exception_stops_motors(self):
        with self.assertRaises(OSError):
            self.play(TRACK + [OSError(), None, None, None])
        self.bot.EM_stop.assert_called_once_with("all")
        self.board.audio.stop.assert_called()
