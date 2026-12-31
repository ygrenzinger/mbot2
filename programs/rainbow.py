"""Rainbow Rails for CyberPi. Follow black and play notes across short color patches."""

import time

import cyberpi
import mbot2

NOTES = {
    "red": (262, 255, 0, 0),
    "orange": (349, 255, 80, 0),
    "cyan": (494, 0, 255, 255),
    "yellow": (294, 255, 180, 0),
    "green": (330, 0, 255, 0),
    "blue": (392, 0, 40, 255),
    "purple": (440, 180, 0, 255),
}


SPEED_LEDS = (
    (1, (0, 255, 0)),  # 12 RPM
    (2, (0, 255, 0)),  # 18 RPM
    (3, (255, 180, 0)),  # 24 RPM
    (3, (255, 80, 0)),  # 30 RPM
    (4, (255, 80, 0)),  # 36 RPM
    (4, (255, 0, 0)),  # 42 RPM
    (5, (255, 0, 0)),  # 48 RPM
)


POSITIONS = (-3, -1, 1, 3)


def wheels(colors, speed):
    # Average the positions of all eyes over black, from left to right.
    hits = [x for x, color in zip(POSITIONS, colors) if color == "black"]
    if not hits:
        return None
    turn = speed * sum(hits) // (3 * len(hits))
    return speed + turn, speed - turn


def show_speed(speed):
    count, (r, g, b) = SPEED_LEDS[(speed - 12) // 6]
    cyberpi.led.off("all")
    for led in range(1, count + 1):
        cyberpi.led.on(r, g, b, led)


def show_menu(message, speed):
    cyberpi.console.clear()
    cyberpi.console.println(message)
    cyberpi.console.println("A: Go!")
    cyberpi.console.println("B: Stop")
    cyberpi.console.println("Up/Down: Speed")
    cyberpi.console.println("Speed: " + str(speed))
    show_speed(speed)


def adjust_speed(speed, previous):
    direction = int(cyberpi.controller.is_press("up")) - int(
        cyberpi.controller.is_press("down")
    )
    if direction and direction != previous:
        speed = max(12, min(48, speed + 6 * direction))
    return speed, direction


def ride(speed):
    active = None
    clear = 0
    played = None
    lost = None
    bias = 0
    try:
        cyberpi.led.off("all")
        while True:
            if cyberpi.controller.is_press("b"):
                return "Paused", speed
            colors = [
                cyberpi.quad_rgb_sensor.get_color_sta(ch)
                for ch in ("L2", "L1", "R1", "R2")
            ]
            now = time.ticks_ms()
            # CyberPi MicroPython lacks the two-argument next(iterator, default).
            color = None
            for reading in colors:
                if reading in NOTES:
                    color = reading
                    break

            speeds = wheels(colors, speed)
            limit = speed * 5 // 12
            slow = speed * 3 // 4
            if speeds is not None:
                lost = None
                left, right = speeds
                turn = max(-limit, min(limit, left - speed))
                if turn:
                    bias = turn
            elif color is not None:
                # Color covers the line: keep steering toward the colored eyes.
                lost = None
                hits = [
                    x for x, reading in zip(POSITIONS, colors) if reading in NOTES
                ]
                turn = speed * sum(hits) // (3 * len(hits))
                turn = max(-limit, min(limit, turn))
                if turn:
                    bias = turn
                left, right = slow + turn, slow - turn
            else:
                # Blank gap: curve toward the last offset, or sweep if unknown.
                if lost is None:
                    lost = now
                elapsed = time.ticks_diff(now, lost)
                if elapsed >= 900:
                    return "Find black!", speed
                if bias:
                    turn = bias
                else:
                    turn = limit if elapsed // 300 % 2 == 0 else -limit
                left, right = slow + turn, slow - turn
            # EM1 drives the left wheel. EM2 drives the inverted right wheel.
            mbot2.drive_speed(left, -right)

            if played is not None and time.ticks_diff(now, played) >= 180:
                cyberpi.audio.stop()
                cyberpi.led.off("all")
                played = None

            if color is None:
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
    finally:
        mbot2.EM_stop("all")
        cyberpi.audio.stop()
        cyberpi.led.off("all")


def main():
    message = "Rainbow Rails"
    speed = 24
    while True:
        show_menu(message, speed)
        # Require a fresh press after menu selection or a lost line.
        while cyberpi.controller.is_press("a"):
            time.sleep(0.05)
        previous = 0
        while not cyberpi.controller.is_press("a"):
            updated, previous = adjust_speed(speed, previous)
            if updated != speed:
                speed = updated
                show_menu(message, speed)
            time.sleep(0.05)
        message, speed = ride(speed)


main()
