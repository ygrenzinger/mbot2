import { tiltVector } from "../core/motion.js";
export function bindInputs({ $, controller, log, isReady }) {
  const STICK_DEADZONE = 0.12; // fraction of stick radius
  const TILT_FIRST_EVENT_MS = 1200;
  const tiltAvailable =
    typeof window.DeviceOrientationEvent !== "undefined" &&
    window.isSecureContext;
  const stickEl = $("stick");
  const stickKnob = $("stickKnob");
  const tiltBtn = $("tiltBtn");
  const tiltStatusEl = $("tiltStatus");
  const stickState = { pointerId: null, x: 0, y: 0 }; // x: right+, y: forward+
  const tiltState = {
    pointerId: null, // non-null only while Tilt button is held
    listening: false,
    watchdogTimer: null,
    calibrated: false,
    baseBeta: 0,
    baseGamma: 0,
    screenAngle: 0,
    listenStartAt: 0,
    lastEventAt: 0,
    lastStatusAt: 0,
    lastLogAt: 0,
    x: 0,
    y: 0,
  };
  function updateStickFromEvent(event) {
    const rect = stickEl.getBoundingClientRect();
    const radius = rect.width / 2;
    let dx = event.clientX - (rect.left + radius);
    let dy = event.clientY - (rect.top + radius);
    const dist = Math.hypot(dx, dy);
    if (dist > radius) {
      dx = (dx / dist) * radius;
      dy = (dy / dist) * radius;
    }
    stickKnob.style.transform = `translate(${dx}px, ${dy}px)`;
    const nx = dx / radius;
    const ny = -dy / radius; // screen y is down; forward is up
    const mag = Math.min(1, Math.hypot(nx, ny));
    if (mag <= STICK_DEADZONE) {
      stickState.x = 0;
      stickState.y = 0;
    } else {
      const scaled = (mag - STICK_DEADZONE) / (1 - STICK_DEADZONE);
      stickState.x = (nx / mag) * scaled;
      stickState.y = (ny / mag) * scaled;
    }

    controller.update("stick", stickState);
  }
  function resetStick() {
    stickState.pointerId = null;
    stickState.x = 0;
    stickState.y = 0;
    stickEl.classList.remove("active");
    stickKnob.style.transform = "";
  }

  function stopDriving() {
    resetStick();
    resetTilt();
    controller.release();
  }
  function emergencyStop() {
    resetStick();
    resetTilt();
    controller.emergencyStop();
  }
  function onStickPointerDown(event) {
    if (
      !isReady() ||
      stickState.pointerId !== null ||
      tiltState.pointerId !== null
    )
      return;
    event.preventDefault();
    stickState.pointerId = event.pointerId;
    stickEl.classList.add("active");
    try {
      stickEl.setPointerCapture(event.pointerId);
    } catch {}
    updateStickFromEvent(event);
  }

  function onStickPointerMove(event) {
    if (event.pointerId !== stickState.pointerId) return;
    event.preventDefault();
    updateStickFromEvent(event);
  }

  function onStickPointerEnd(event) {
    if (event.pointerId !== stickState.pointerId) return;
    resetStick();
    stopDriving(false);
  }

  stickEl.addEventListener("pointerdown", onStickPointerDown);
  stickEl.addEventListener("pointermove", onStickPointerMove);
  stickEl.addEventListener("pointerup", onStickPointerEnd);
  stickEl.addEventListener("pointercancel", onStickPointerEnd);
  stickEl.addEventListener("lostpointercapture", onStickPointerEnd);
  stickEl.addEventListener("contextmenu", (e) => e.preventDefault());

  // ---------------------------------------------------------------------------
  // Tilt driving: hold the Tilt button while tilting the phone.
  // beta/gamma deltas from the press-down pose -> screen-aligned x/y -> stick.
  // ---------------------------------------------------------------------------
  function setTiltUi(state, text) {
    tiltStatusEl.textContent = text;
    tiltStatusEl.dataset.state = state;
    tiltBtn.classList.toggle(
      "active",
      state === "active" || state === "waiting",
    );
  }

  function syncTiltIdleUi() {
    if (!tiltAvailable) setTiltUi("error", "Tilt unavailable");
    else if (!isReady()) setTiltUi("off", "Connect first");
    else setTiltUi("idle", "Hold to drive");
  }

  function getScreenAngle() {
    let angle = 0;
    if (screen.orientation && typeof screen.orientation.angle === "number") {
      angle = screen.orientation.angle;
    } else if (typeof window.orientation === "number") {
      angle = window.orientation;
    }
    return ((angle % 360) + 360) % 360;
  }

  function resetTilt() {
    if (tiltState.watchdogTimer) {
      clearInterval(tiltState.watchdogTimer);
      tiltState.watchdogTimer = null;
    }
    if (tiltState.listening) {
      window.removeEventListener("deviceorientation", onDeviceOrientation);
      tiltState.listening = false;
    }
    const pid = tiltState.pointerId;
    tiltState.pointerId = null;
    tiltState.calibrated = false;
    tiltState.x = 0;
    tiltState.y = 0;
    tiltState.lastEventAt = 0;
    tiltState.listenStartAt = 0;
    tiltState.lastStatusAt = 0;
    tiltState.lastLogAt = 0;
    tiltBtn.classList.remove("active");
    if (pid !== null) {
      try {
        if (tiltBtn.hasPointerCapture && tiltBtn.hasPointerCapture(pid)) {
          tiltBtn.releasePointerCapture(pid);
        }
      } catch {}
    }
    syncTiltIdleUi();
  }

  function failTilt(message) {
    if (tiltState.pointerId === null) return;
    log("Tilt stopped: " + message, "log-err");
    stopDriving(false);
    setTiltUi("error", message);
  }

  function onDeviceOrientation(event) {
    if (tiltState.pointerId === null) return;
    const beta = event.beta;
    const gamma = event.gamma;
    if (
      typeof beta !== "number" ||
      typeof gamma !== "number" ||
      !Number.isFinite(beta) ||
      !Number.isFinite(gamma)
    ) {
      return;
    }
    const now = performance.now();
    tiltState.lastEventAt = now;
    const angle = getScreenAngle();

    if (!tiltState.calibrated || angle !== tiltState.screenAngle) {
      const orientationChanged = tiltState.calibrated;
      tiltState.baseBeta = beta;
      tiltState.baseGamma = gamma;
      tiltState.screenAngle = angle;
      tiltState.calibrated = true;
      tiltState.x = 0;
      tiltState.y = 0;
      setTiltUi("active", "Hold & tilt");
      log(
        `Tilt neutral calibrated at beta=${beta.toFixed(1)} gamma=${gamma.toFixed(1)} (screen ${angle}°)` +
          (orientationChanged ? " — screen orientation changed" : ""),
        "log-ok",
      );

      controller.update("tilt", tiltState);
      return;
    }
    Object.assign(tiltState, tiltVector(tiltState, beta, gamma, angle));
    controller.update("tilt", tiltState);
    if (now - tiltState.lastStatusAt >= 100) {
      tiltState.lastStatusAt = now;
      const fx = (tiltState.x >= 0 ? "+" : "") + tiltState.x.toFixed(2);
      const fy = (tiltState.y >= 0 ? "+" : "") + tiltState.y.toFixed(2);
      setTiltUi("active", `x ${fx} · y ${fy}`);
    }
    if ($("verboseChk").checked && now - tiltState.lastLogAt >= 500) {
      tiltState.lastLogAt = now;
      log(
        `tilt beta=${beta.toFixed(1)} gamma=${gamma.toFixed(1)} -> x=${tiltState.x.toFixed(2)} y=${tiltState.y.toFixed(2)}`,
      );
    }
  }

  function startTiltListening(pointerId) {
    if (tiltState.pointerId !== pointerId) return;
    tiltState.listening = true;
    tiltState.calibrated = false;
    tiltState.listenStartAt = performance.now();
    tiltState.lastEventAt = 0;
    tiltState.lastStatusAt = 0;
    tiltState.lastLogAt = 0;
    window.addEventListener("deviceorientation", onDeviceOrientation);
    tiltState.watchdogTimer = setInterval(() => {
      if (tiltState.pointerId !== pointerId) return;
      const now = performance.now();
      if (!tiltState.calibrated) {
        if (now - tiltState.listenStartAt > TILT_FIRST_EVENT_MS)
          failTilt("No orientation data");
      }
    }, 100);
  }

  function onTiltPointerDown(event) {
    if (
      !isReady() ||
      !tiltAvailable ||
      stickState.pointerId !== null ||
      tiltState.pointerId !== null
    )
      return;
    event.preventDefault();
    const pointerId = event.pointerId;
    tiltState.pointerId = pointerId;
    tiltState.calibrated = false;
    tiltState.x = 0;
    tiltState.y = 0;
    tiltBtn.classList.add("active");
    try {
      tiltBtn.setPointerCapture(pointerId);
    } catch {}
    setTiltUi("waiting", "Waiting for sensor…");

    const begin = () => {
      if (tiltState.pointerId !== pointerId || !isReady()) return;
      startTiltListening(pointerId);
    };

    if (typeof DeviceOrientationEvent.requestPermission === "function") {
      let permission;
      try {
        permission = DeviceOrientationEvent.requestPermission();
      } catch (err) {
        failTilt("Permission failed");
        log(
          "Tilt permission error: " + (err && err.message ? err.message : err),
          "log-err",
        );
        return;
      }
      Promise.resolve(permission)
        .then((result) => {
          if (tiltState.pointerId !== pointerId) return;
          if (result !== "granted") {
            failTilt("Permission denied");
            return;
          }
          begin();
        })
        .catch((err) => {
          if (tiltState.pointerId === pointerId) failTilt("Permission failed");
          log(
            "Tilt permission error: " +
              (err && err.message ? err.message : err),
            "log-err",
          );
        });
    } else {
      begin();
    }
  }

  function onTiltPointerEnd(event) {
    if (event.pointerId !== tiltState.pointerId) return;
    stopDriving(false);
  }

  tiltBtn.addEventListener("pointerdown", onTiltPointerDown);
  tiltBtn.addEventListener("pointerup", onTiltPointerEnd);
  tiltBtn.addEventListener("pointercancel", onTiltPointerEnd);
  tiltBtn.addEventListener("lostpointercapture", onTiltPointerEnd);
  tiltBtn.addEventListener("contextmenu", (e) => e.preventDefault());

  // ---------------------------------------------------------------------------

  return {
    setTiltUi,
    tiltAvailable,
    syncTiltIdleUi,
    resetStick,
    resetTilt,
    stopDriving,
    emergencyStop,
  };
}
