import { classifyDistance } from "../core/distance.js";
const DISTANCE_POLL_MS = 250;
const DISTANCE_FAIL_POLL_MS = 1000;
const DISTANCE_SCREEN_MIN_MS = 500;

export function distanceMonitor({ robot, clock, emit, log, track }) {
  let connected = false;
  let distanceToken = 0;
  let distanceTimer = null;
  let distanceFailures = 0;
  let distanceErrorLogged = false;
  let distanceFresh = false;
  let lastDistanceInfo = null;

  let key = null,
    pending = false;
  const screenState = {
    enabled: true,
    timer: null,
    pending: null, // { sig, info }
    lastSig: "",
    lastSentAt: 0,
    hasContent: false,
  };

  async function stopAlarm() {
    if (key === null) return;
    const old = key;
    key = null;
    pending = true;
    emit({ alarm: false, alarmPending: true });
    try {
      await robot.stopAlarm(old);
    } catch (error) {
      log(
        "Alarm stop unconfirmed, waiting for watchdog: " + error.message,
        "log-err",
      );
    } finally {
      pending = false;
      if (connected) emit({ alarmPending: false });
    }
  }

  async function toggleAlarm() {
    if (!connected || pending) return;
    if (key !== null) return track(stopAlarm());
    const id = (key = Math.floor(Math.random() * 1000000000));
    pending = true;
    emit({ alarmPending: true });
    try {
      await robot.startAlarm(id, () => key === id);
      if (key !== id) return;
      pending = false;
      emit({ alarm: true, alarmPending: false });
      startDistancePolling();
    } catch (error) {
      if (key !== id) return;
      log("Alarm startup failed: " + error.message, "log-err");
      await track(stopAlarm());
    }
  }

  function sendDistanceScreenNow(sig, info) {
    if (screenState.timer) {
      clock.clearTimeout(screenState.timer);
      screenState.timer = null;
    }
    screenState.pending = null;
    if (!connected || !screenState.enabled || !distanceFresh) return;
    track(robot.showDistance(info));
    screenState.lastSig = sig;
    screenState.lastSentAt = clock.now();
    screenState.hasContent = true;
  }

  function flushDistanceScreen() {
    screenState.timer = null;
    const pending = screenState.pending;
    if (!pending) return;
    if (!connected || !screenState.enabled || !distanceFresh) {
      screenState.pending = null;
      return;
    }
    sendDistanceScreenNow(pending.sig, pending.info);
  }

  function updateDistanceScreen(info) {
    if (!screenState.enabled || !connected || !distanceFresh) return;
    const sig = `${info.screenValue}|${info.screenStatus}`;
    if (sig === screenState.lastSig) {
      if (screenState.pending) {
        screenState.pending = null;
        if (screenState.timer) {
          clock.clearTimeout(screenState.timer);
          screenState.timer = null;
        }
      }
      return;
    }
    if (screenState.pending && screenState.pending.sig === sig) return;
    const wait = Math.max(
      0,
      DISTANCE_SCREEN_MIN_MS - (clock.now() - screenState.lastSentAt),
    );
    if (wait <= 0) {
      sendDistanceScreenNow(sig, info);
    } else {
      screenState.pending = { sig, info };
      if (!screenState.timer)
        screenState.timer = clock.setTimeout(flushDistanceScreen, wait);
    }
  }

  function clearDistanceScreen() {
    if (screenState.timer) {
      clock.clearTimeout(screenState.timer);
      screenState.timer = null;
    }
    screenState.pending = null;
    screenState.lastSig = "";
    if (!screenState.hasContent) return;
    screenState.hasContent = false;
    if (connected) track(robot.clearScreen());
  }

  function setDistanceScreenEnabled(enabled) {
    screenState.enabled = !!enabled;
    emit({ screen: screenState.enabled });
    log("CyberPi screen mirror " + (screenState.enabled ? "on" : "off"));
    if (!screenState.enabled) {
      clearDistanceScreen();
    } else if (connected && distanceFresh && lastDistanceInfo) {
      updateDistanceScreen(lastDistanceInfo);
    }
  }

  function renderDistance(cm) {
    const safeCm = Math.max(0, cm);
    const info = classifyDistance(safeCm);
    distanceFresh = true;
    lastDistanceInfo = info;
    emit({ distance: { status: "fresh", info } });

    updateDistanceScreen(info);
  }

  function markDistanceStale() {
    distanceFresh = false;
    lastDistanceInfo = null;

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
    distanceFresh = false;
    lastDistanceInfo = null;
  }

  function pauseDistanceMonitoring() {
    stopDistancePolling();
    if (key !== null) track(stopAlarm());
    clearDistanceScreen();
  }

  function startDistancePolling() {
    stopDistancePolling();
    if (!connected) return;
    if (screenState.timer) {
      clock.clearTimeout(screenState.timer);
      screenState.timer = null;
    }
    screenState.pending = null;
    screenState.lastSig = "";
    emit({ distance: { status: "reading" } });
    const token = distanceToken;
    const tick = async () => {
      if (token !== distanceToken || !connected) return;
      const active = pending ? null : key;
      try {
        const value =
          active === null
            ? await robot.getDistance()
            : await robot.readAlarm(active);
        if (active !== null && active !== key) return tick();
        if (!Number.isFinite(value) || value < 0)
          throw Error("Invalid sonar sample or stopped worker");
        if (token !== distanceToken || !connected) return;
        distanceFailures = 0;
        distanceErrorLogged = false;
        renderDistance(value);
      } catch (err) {
        if (token !== distanceToken || !connected) return;
        if (active !== null && active === key) track(stopAlarm());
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
      emit({ alarmPending: pending });
      startDistancePolling();
    },
    pause() {
      pauseDistanceMonitoring();
      connected = false;
    },
    toggleAlarm,
    setDistanceScreenEnabled,
  };
}
