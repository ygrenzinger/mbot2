const DISTANCE_RED_MAX_CM = 4; // 0-4 cm: red "Too close" + double beep
const DISTANCE_ORANGE_MAX_CM = 20; // 5-20 cm: orange "Object near" + single beep
const DISTANCE_CAUTION_MAX_CM = 60; // 21-60 cm: yellow "Caution", silent
const DISTANCE_MAX_CM = 300;

const ALARM_ORANGE_MIN_VOL = 30; // at 20 cm
const ALARM_ORANGE_MAX_VOL = 60; // at 5 cm
const ALARM_ORANGE_SLOW_MS = 800; // at 20 cm
const ALARM_ORANGE_FAST_MS = 400; // at 5 cm
const ALARM_RED_EDGE_VOL = 65; // at 5 cm boundary
const ALARM_RED_CLOSE_VOL = 85; // at 0 cm
const ALARM_RED_SLOW_MS = 460; // cycle at 5 cm
const ALARM_RED_FAST_MS = 300; // cycle at 0 cm
function clampValue(value, min, max) {
  return Math.min(max, Math.max(min, value));
}
export function classifyDistance(cm) {
  const safeCm = Math.max(0, cm);
  const rounded = Math.round(safeCm);

  if (rounded >= DISTANCE_MAX_CM) {
    return {
      cm: safeCm,
      rounded,
      alarmZone: null,
      screenValue: "300+ cm",
      screenStatus: "NO OBJECT",
      zone: "out",
    };
  }
  if (rounded <= DISTANCE_RED_MAX_CM) {
    return {
      cm: safeCm,
      rounded,
      alarmZone: "red",
      screenValue: `${rounded} cm`,
      screenStatus: "TOO CLOSE",
      zone: "too-close",
    };
  }
  if (rounded <= DISTANCE_ORANGE_MAX_CM) {
    return {
      cm: safeCm,
      rounded,
      alarmZone: "orange",
      screenValue: `${rounded} cm`,
      screenStatus: "OBJECT NEAR",
      zone: "near",
    };
  }
  if (rounded <= DISTANCE_CAUTION_MAX_CM) {
    return {
      cm: safeCm,
      rounded,
      alarmZone: null,
      screenValue: `${rounded} cm`,
      screenStatus: "CAUTION",
      zone: "caution",
    };
  }
  return {
    cm: safeCm,
    rounded,
    alarmZone: null,
    screenValue: `${rounded} cm`,
    screenStatus: "CLEAR",
    zone: "clear",
  };
}

export function orangeAlarmVolume(cm) {
  const d = clampValue(cm, 5, 20);
  return Math.round(
    ALARM_ORANGE_MAX_VOL -
      ((d - 5) / 15) * (ALARM_ORANGE_MAX_VOL - ALARM_ORANGE_MIN_VOL),
  );
}

export function orangeAlarmInterval(cm) {
  const d = clampValue(cm, 5, 20);
  return Math.round(
    ALARM_ORANGE_FAST_MS +
      ((d - 5) / 15) * (ALARM_ORANGE_SLOW_MS - ALARM_ORANGE_FAST_MS),
  );
}

export function redAlarmVolume(cm) {
  const d = clampValue(cm, 0, 5);
  return Math.round(
    ALARM_RED_CLOSE_VOL - (d / 5) * (ALARM_RED_CLOSE_VOL - ALARM_RED_EDGE_VOL),
  );
}

export function redAlarmCycle(cm) {
  const d = clampValue(cm, 0, 5);
  return Math.round(
    ALARM_RED_FAST_MS + (d / 5) * (ALARM_RED_SLOW_MS - ALARM_RED_FAST_MS),
  );
}
