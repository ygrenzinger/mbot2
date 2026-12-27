"""Rainbow Rails for CyberPi. Keep the black track visible between color patches."""

import time

import cyberpi
import mbot2

NOTES = {
    "red": (262, 255, 0, 0),
    "yellow": (294, 255, 180, 0),
    "green": (330, 0, 255, 0),
    "blue": (392, 0, 40, 255),
    "purple": (440, 180, 0, 255),
}


def wheels(colors):
    # Average the positions of all eyes over black, from left to right.
    hits = [x for x, color in zip((-3, -1, 1, 3), colors) if color == "black"]
    if not hits or len(hits) == 4:
        return None
    turn = 8 * sum(hits) // len(hits)
    return 24 + turn, 24 - turn


def ride():
    active = None
    clear = 0
    played = None
    start = time.ticks_ms()
    try:
        while time.ticks_diff(time.ticks_ms(), start) < 60000:
            if cyberpi.controller.is_press("b"):
                return "Paused"
            colors = [
                cyberpi.quad_rgb_sensor.get_color_sta(ch)
                for ch in ("L2", "L1", "R1", "R2")
            ]
            speeds = wheels(colors)
            if speeds is None:
                return "Find black!"
            left, right = speeds
            # EM1 drives the left wheel. EM2 drives the inverted right wheel.
            mbot2.drive_speed(left, -right)

            now = time.ticks_ms()
            if played is not None and time.ticks_diff(now, played) >= 180:
                cyberpi.audio.stop()
                cyberpi.led.off("all")
                played = None

            color = colors[0] if colors[0] in NOTES else colors[3]
            if color not in NOTES:
                clear += 1
                if clear >= 3:
                    active = None
            else:
                clear = 0
                if color != active:
                    active = color
                    freq, r, g, b = NOTES[color]
                    cyberpi.led.on(r, g, b, "all")
                    cyberpi.audio.play_tone(freq)
                    played = now
            time.sleep(0.02)
        return "Time's up!"
    finally:
        mbot2.EM_stop("all")
        cyberpi.audio.stop()
        cyberpi.led.off("all")


def main():
    message = "Rainbow Rails"
    while True:
        cyberpi.console.clear()
        cyberpi.console.println(message)
        cyberpi.console.println("A: Go!")
        cyberpi.console.println("B: Stop")
        # Require a fresh press after menu selection or a lost line.
        while cyberpi.controller.is_press("a"):
            time.sleep(0.05)
        while not cyberpi.controller.is_press("a"):
            time.sleep(0.05)
        message = ride()


main()
