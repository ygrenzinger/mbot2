import { classifyDistance } from "../core/distance.js";
const DISTANCE_POLL_MS = 250;
const DISTANCE_FAIL_POLL_MS = 1000;

export function distanceMonitor({ robot, clock, emit, log, track }) {
  let connected = false;
  let distanceToken = 0;
  let distanceTimer = null;
  let distanceFailures = 0;
  let distanceErrorLogged = false;

  let key = null,
    pending = false;
  async function stopWallDetector() {
    if (key === null) return;
    const old = key;
    key = null;
    pending = true;
    emit({ wallDetector: false, wallDetectorPending: true });
    try {
      await robot.stopWallDetector(old);
    } catch (error) {
      log(
        "Wall detector stop unconfirmed, waiting for watchdog: " +
          error.message,
        "log-err",
      );
    } finally {
      pending = false;
      if (connected) emit({ wallDetectorPending: false });
    }
  }

  async function toggleWallDetector() {
    if (!connected || pending) return;
    if (key !== null) return track(stopWallDetector());
    const id = (key = Math.floor(Math.random() * 1000000000));
    pending = true;
    emit({ wallDetectorPending: true });
    try {
      await robot.startWallDetector(id, () => key === id);
      if (key !== id) return;
      pending = false;
      emit({ wallDetector: true, wallDetectorPending: false });
      startDistancePolling();
    } catch (error) {
      if (key !== id) return;
      log("Wall detector startup failed: " + error.message, "log-err");
      await track(stopWallDetector());
    }
  }

  function renderDistance(cm) {
    const safeCm = Math.max(0, cm);
    const info = classifyDistance(safeCm);
    emit({ distance: { status: "fresh", info } });
  }

  function markDistanceStale() {
    emit({ distance: { status: "stale" } });
  }
  function stopDistancePolling() {
    distanceToken++;
    if (distanceTimer) {
      clock.clearTimeout(distanceTimer);
      distanceTimer = null;
    }
    distanceFailures = 0;
    distanceErrorLogged = false;
  }

  function pauseDistanceMonitoring() {
    stopDistancePolling();
    if (key !== null) track(stopWallDetector());
  }

  function startDistancePolling() {
    stopDistancePolling();
    if (!connected) return;
    emit({ distance: { status: "reading" } });
    const token = distanceToken;
    const tick = async () => {
      if (token !== distanceToken || !connected) return;
      const active = pending ? null : key;
      try {
        const value =
          active === null
            ? await robot.getDistance()
            : await robot.readWallDetector(active);
        if (active !== null && active !== key) return tick();
        if (!Number.isFinite(value) || value < 0)
          throw Error("Invalid sonar sample or stopped worker");
        if (token !== distanceToken || !connected) return;
        distanceFailures = 0;
        distanceErrorLogged = false;
        renderDistance(value);
      } catch (err) {
        if (token !== distanceToken || !connected) return;
        if (active !== null && active === key) track(stopWallDetector());
        distanceFailures++;
        if (!distanceErrorLogged) {
          log(
            "Distance read failed: " + (err && err.message ? err.message : err),
            "log-err",
          );
          distanceErrorLogged = true;
        }
        markDistanceStale();
      }
      if (token !== distanceToken || !connected) return;
      const delay =
        distanceFailures > 0 ? DISTANCE_FAIL_POLL_MS : DISTANCE_POLL_MS;
      distanceTimer = clock.setTimeout(tick, delay);
    };
    tick();
  }

  return {
    start() {
      connected = true;
      emit({ wallDetectorPending: pending });
      startDistancePolling();
    },
    pause() {
      pauseDistanceMonitoring();
      connected = false;
    },
    toggleWallDetector,
  };
}
