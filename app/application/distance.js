import {
  classifyDistance,
  orangeAlarmVolume,
  orangeAlarmInterval,
  redAlarmVolume,
  redAlarmCycle,
} from "../core/distance.js";
const DISTANCE_POLL_MS = 250;
const DISTANCE_FAIL_POLL_MS = 1000;
const DISTANCE_SCREEN_MIN_MS = 500;

const ALARM_ORANGE_FREQ = 660;
const ALARM_ORANGE_TONE_S = 0.08;
const ALARM_RED_FREQ = 990;
const ALARM_RED_TONE_S = 0.07;
const ALARM_RED_GAP_MS = 120; // between the two beeps

export function distanceMonitor({ robot, clock, emit, log, track }) {
  let connected = false;
  let distanceToken = 0;
  let distanceTimer = null;
  let distanceFailures = 0;
  let distanceErrorLogged = false;
  let distanceFresh = false;
  let lastDistanceCm = null;
  let lastDistanceInfo = null;

  const alarmState = {
    enabled: true,
    timer: null,
    zone: null, // "orange" | "red" | null
    cm: 0,
    redSecond: false, // true when the next red pulse is the second of the pair
    outputStarted: false,
    lastSentVolume: null,
    volumeChanged: false,
    savedVolume: 50,
  };

  const screenState = {
    enabled: true,
    timer: null,
    pending: null, // { sig, info }
    lastSig: "",
    lastSentAt: 0,
    hasContent: false,
  };

  function sendAlarmTone(freq, duration, volume) {
    if (!connected) return;
    const change = alarmState.lastSentVolume !== volume;
    if (change) {
      alarmState.lastSentVolume = volume;
      alarmState.volumeChanged = true;
    }
    alarmState.outputStarted = true;
    track(robot.tone(freq, duration, change ? volume : null));
  }
  function silenceAlarmOutput() {
    if (alarmState.timer) {
      clock.clearTimeout(alarmState.timer);
      alarmState.timer = null;
    }
    alarmState.redSecond = false;
    if (!alarmState.outputStarted) {
      alarmState.lastSentVolume = null;
      return;
    }
    alarmState.outputStarted = false;
    const restore = alarmState.volumeChanged;
    alarmState.volumeChanged = false;
    alarmState.lastSentVolume = null;
    if (!connected) return;
    track(robot.silence(restore ? alarmState.savedVolume : null));
  }
  function stopDistanceAlarm() {
    if (alarmState.timer) {
      clock.clearTimeout(alarmState.timer);
      alarmState.timer = null;
    }
    alarmState.zone = null;
    alarmState.redSecond = false;
    silenceAlarmOutput();
  }

  function scheduleAlarmTick(delay) {
    if (alarmState.timer) clock.clearTimeout(alarmState.timer);
    alarmState.timer = clock.setTimeout(alarmTick, delay);
  }

  function alarmTick() {
    alarmState.timer = null;
    if (!alarmState.enabled || !connected || !alarmState.zone) return;
    const cm = alarmState.cm;
    if (alarmState.zone === "orange") {
      alarmState.redSecond = false;
      sendAlarmTone(
        ALARM_ORANGE_FREQ,
        ALARM_ORANGE_TONE_S,
        orangeAlarmVolume(cm),
      );
      scheduleAlarmTick(orangeAlarmInterval(cm));
    } else if (alarmState.zone === "red") {
      sendAlarmTone(ALARM_RED_FREQ, ALARM_RED_TONE_S, redAlarmVolume(cm));
      if (!alarmState.redSecond) {
        alarmState.redSecond = true;
        scheduleAlarmTick(ALARM_RED_GAP_MS);
      } else {
        alarmState.redSecond = false;
        scheduleAlarmTick(Math.max(120, redAlarmCycle(cm) - ALARM_RED_GAP_MS));
      }
    }
  }

  function updateDistanceAlarm(cm, zone) {
    const allowed = alarmState.enabled && connected;
    if (!allowed || !zone) {
      if (
        alarmState.zone !== null ||
        alarmState.outputStarted ||
        alarmState.timer
      )
        stopDistanceAlarm();
      return;
    }
    alarmState.cm = cm;
    if (alarmState.zone !== zone) {
      if (alarmState.timer) {
        clock.clearTimeout(alarmState.timer);
        alarmState.timer = null;
      }
      alarmState.zone = zone;
      alarmState.redSecond = false;
      alarmTick();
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

  function setDistanceAlarmEnabled(enabled) {
    alarmState.enabled = !!enabled;
    emit({ alarm: alarmState.enabled, screen: screenState.enabled });
    log("Distance alarm " + (alarmState.enabled ? "on" : "off"));
    if (!alarmState.enabled) {
      stopDistanceAlarm();
    } else if (
      connected &&
      distanceFresh &&
      lastDistanceInfo &&
      lastDistanceInfo.alarmZone
    ) {
      updateDistanceAlarm(lastDistanceCm, lastDistanceInfo.alarmZone);
    }
  }

  function setDistanceScreenEnabled(enabled) {
    screenState.enabled = !!enabled;
    emit({ alarm: alarmState.enabled, screen: screenState.enabled });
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
    lastDistanceCm = safeCm;
    lastDistanceInfo = info;
    emit({ distance: { status: "fresh", info } });
    updateDistanceAlarm(safeCm, info.alarmZone);
    updateDistanceScreen(info);
  }

  function markDistanceStale() {
    distanceFresh = false;
    lastDistanceCm = null;
    lastDistanceInfo = null;
    stopDistanceAlarm();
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
    lastDistanceCm = null;
    lastDistanceInfo = null;
    stopDistanceAlarm();
  }

  function pauseDistanceMonitoring() {
    stopDistancePolling();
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
      try {
        const value = await robot.getDistance();
        if (token !== distanceToken || !connected) return;
        const cm = typeof value === "number" ? value : Number(value);
        if (!Number.isFinite(cm))
          throw new Error("non-numeric reading: " + JSON.stringify(value));
        distanceFailures = 0;
        distanceErrorLogged = false;
        renderDistance(cm);
      } catch (err) {
        if (token !== distanceToken || !connected) return;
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
      startDistancePolling();
    },
    pause() {
      pauseDistanceMonitoring();
      connected = false;
    },
    setDistanceAlarmEnabled,
    setDistanceScreenEnabled,
    setVolume(v) {
      alarmState.savedVolume = Number.isFinite(v)
        ? Math.min(100, Math.max(0, Math.round(v)))
        : 50;
    },
  };
}
