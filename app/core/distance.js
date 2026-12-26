const DISTANCE_RED_MAX_CM = 10;
const DISTANCE_ORANGE_MAX_CM = 20;
const DISTANCE_CAUTION_MAX_CM = 60;
const DISTANCE_MAX_CM = 300;

export function classifyDistance(cm) {
  const safeCm = Math.max(0, cm);
  const rounded = Math.round(safeCm);

  if (rounded >= DISTANCE_MAX_CM) {
    return {
      cm: safeCm,
      rounded,
      screenValue: "300+ cm",
      screenStatus: "NO OBJECT",
      zone: "out",
    };
  }
  if (rounded <= DISTANCE_RED_MAX_CM) {
    return {
      cm: safeCm,
      rounded,
      screenValue: `${rounded} cm`,
      screenStatus: "TOO CLOSE",
      zone: "too-close",
    };
  }
  if (rounded <= DISTANCE_ORANGE_MAX_CM) {
    return {
      cm: safeCm,
      rounded,
      screenValue: `${rounded} cm`,
      screenStatus: "OBJECT NEAR",
      zone: "near",
    };
  }
  if (rounded <= DISTANCE_CAUTION_MAX_CM) {
    return {
      cm: safeCm,
      rounded,
      screenValue: `${rounded} cm`,
      screenStatus: "CAUTION",
      zone: "caution",
    };
  }
  return {
    cm: safeCm,
    rounded,
    screenValue: `${rounded} cm`,
    screenStatus: "CLEAR",
    zone: "clear",
  };
}
