const TURN_GAIN = 0.75; // slightly reduce pivot turn speed vs forward/back
const TILT_DEADZONE_DEG = 4; // neutral angular deadzone
const TILT_FULL_DEG = 28; // tilt from neutral for full stick deflection
const TILT_SMOOTHING = 0.25; // EMA factor per orientation event
function shapeTiltAxis(deg) {
  const a = Math.abs(deg);
  if (a <= TILT_DEADZONE_DEG) return 0;
  const t = Math.min(
    1,
    (a - TILT_DEADZONE_DEG) / (TILT_FULL_DEG - TILT_DEADZONE_DEG),
  );
  return Math.sign(deg) * t;
}

export function tiltVector(previous, beta, gamma, angle) {
  const tiltState = { ...previous };
  // Positive pitch: top edge lowered/away (push forward).
  // Positive roll: right edge lowered (steer right).
  const pitch = tiltState.baseBeta - beta;
  const roll = gamma - tiltState.baseGamma;
  const rad = (angle * Math.PI) / 180;
  const screenX = roll * Math.cos(rad) - pitch * Math.sin(rad);
  const screenY = roll * Math.sin(rad) + pitch * Math.cos(rad);
  const targetX = shapeTiltAxis(screenX);
  const targetY = shapeTiltAxis(screenY);
  if (!targetX && !targetY) return { x: 0, y: 0 };
  tiltState.x += (targetX - tiltState.x) * TILT_SMOOTHING;
  tiltState.y += (targetY - tiltState.y) * TILT_SMOOTHING;
  if (Math.abs(tiltState.x) < 0.002) tiltState.x = 0;
  if (Math.abs(tiltState.y) < 0.002) tiltState.y = 0;

  return { x: tiltState.x, y: tiltState.y };
}
export function wheels({ x, y }, maxRpm) {
  // Skid steer mixing (SPEC §12.3): left = y + turn, right = y - turn.
  const turn = x * TURN_GAIN;
  let left = y + turn;
  let right = y - turn;
  const peak = Math.max(Math.abs(left), Math.abs(right));
  if (peak > 1) {
    left /= peak;
    right /= peak;
  }
  const dead = 0.001;
  if (Math.abs(left) < dead && Math.abs(right) < dead)
    return { left: 0, right: 0, active: false };
  return {
    left: Math.round(left * maxRpm * 10) / 10,
    right: Math.round(right * maxRpm * 10) / 10,
    active: true,
  };
}
