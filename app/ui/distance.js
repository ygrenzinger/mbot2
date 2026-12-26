const DISTANCE_BAR_MAX_CM = 100;
export function distanceClosenessPct(cm) {
  // Proximity bar: full at 5 cm and below, empty at DISTANCE_BAR_MAX_CM and beyond.
  const t =
    (Math.min(DISTANCE_BAR_MAX_CM, Math.max(5, cm)) - 5) /
    (DISTANCE_BAR_MAX_CM - 5);
  return Math.round((1 - t) * 100);
}

const labels = {
  out: ["No object in range", "#8b98a5"],
  "too-close": ["Too close", "#dc2626"],
  near: ["Object near", "#f97316"],
  caution: ["Caution", "#eab308"],
  clear: ["Clear", "#22c55e"],
};
export function distancePresentation({ cm, rounded, zone }) {
  const [stateText, color] = labels[zone];
  const out = zone === "out";
  return {
    stateText,
    color,
    stateClass: zone,
    valueText: out ? "≥300" : String(rounded),
    fillPct: out ? 0 : distanceClosenessPct(cm),
    ariaNow: out ? 300 : cm,
  };
}
