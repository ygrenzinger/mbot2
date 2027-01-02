import { wheels } from "../core/motion.js";
export function driveController({ robot, clock, emit, track, allowed }) {
  let source = null,
    timer,
    vector,
    maxRpm = 80,
    busy,
    moving = false,
    lastTick,
    stats;
  function stop(force = false) {
    busy = null;
    if (force || moving) track(robot.stop());
    moving = false;
  }
  function release(force = false) {
    clock.clearInterval(timer);
    source = null;
    stop(force);
    emit({ source, rate: null });
  }
  function tick() {
    const now = clock.now();
    if (now - lastTick >= 500) {
      const inputWasTilt = source === "tilt";
      release();
      if (inputWasTilt) emit({ tiltError: "Control paused" });
      return;
    }
    lastTick = now;
    const speeds = wheels(vector, maxRpm);
    if (!speeds.active) return stop();
    if (busy) return;
    moving = true;
    const pending = track(robot.drive(speeds));
    busy = pending;
    pending.then(() => {
      if (busy === pending) busy = null;
    });
    stats.sent++;
    stats.gap = Math.max(stats.gap, now - stats.last);
    stats.last = now;
    if (now - stats.start >= 1000) {
      emit({
        rate: { hz: (stats.sent * 1000) / (now - stats.start), gap: stats.gap },
      });
      stats = { start: now, last: now, sent: 0, gap: 0 };
    }
  }
  return {
    release,
    setMaxRpm(value) {
      maxRpm = value;
    },
    update(input, { x, y }) {
      if (!allowed() || (source && source !== input)) return;
      vector = { x, y };
      if (source) return;
      lastTick = clock.now();
      source = input;
      stats = { start: lastTick, last: lastTick, sent: 0, gap: 0 };
      emit({ source, tiltError: null });
      timer = clock.setInterval(tick, 66);
      tick();
    },
  };
}
