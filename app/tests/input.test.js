import test from "node:test";
import assert from "node:assert/strict";
import { bindInputs } from "../ui/input.js";

function setup(t, browser = {}) {
  globalThis.window = browser;
  t.after(() => delete globalThis.window);
  const elements = {};
  function $(id) {
    return elements[id] ??= {
      hidden: id === "tiltBtn",
      style: {}, dataset: {},
      classList: { add() {}, remove() {}, toggle() {} },
      addEventListener(name, fn) { this[name] = fn; },
      setAttribute(name, value) { this[name] = value; },
      getBoundingClientRect: () => ({ left: 0, top: 0, width: 240 }),
      offsetWidth: 100,
    };
  }
  const calls = [];
  const controller = {
    update: (source) => calls.push(source),
    release: () => calls.push("release"),
    emergencyStop: () => calls.push("stop"),
  };
  const inputs = bindInputs({ $, controller, log() {}, isReady: () => true });
  const pointer = { pointerId: 1, clientX: 120, clientY: 0, preventDefault() {} };
  $("speedSlider").value = 80;
  return { $, inputs, pointer, calls };
}

test("switching away from a held joystick releases drive and ignores further moves", (t) => {
  const { $, pointer, calls } = setup(t);
  $("stick").pointerdown(pointer);
  assert.equal($("driveSpeed").textContent, "80 RPM peak");
  assert.equal($("driveArrow").opacity, "1");
  $("speedSlider").value = 40;
  $("speedSlider").input();
  assert.equal($("driveSpeed").textContent, "40 RPM peak");
  $("tiltMode").click();
  assert.equal($("driveSpeed").hidden, true);
  $("stick").pointermove(pointer);
  assert.deepEqual(calls, ["stick", "release"]);
  assert.equal($("stick").hidden, true);
  assert.equal($("tiltBtn").hidden, false);
  assert.equal($("tiltMode")["aria-pressed"], "true");
  $("stickMode").click();
  assert.equal($("stick").hidden, false);
  assert.equal($("tiltBtn").hidden, true);
});

for (const end of ["pointerup", "pointercancel", "lostpointercapture", "stop"]) {
  test(end + " clears the shared readout and releases the joystick once", (t) => {
    const { $, inputs, pointer, calls } = setup(t);
    const stick = $("stick");
    stick.pointerdown(pointer);
    if (end === "stop") inputs.emergencyStop();
    else stick[end](pointer);
    stick.pointermove(pointer);
    stick.pointerup(pointer);
    assert.deepEqual(calls, ["stick", end === "stop" ? "stop" : "release"]);
    assert.equal($("driveSpeed").hidden, true);
    assert.equal($("driveArrow").opacity, "0");
    assert.equal($("stickKnob").style.transform, "");
  });
}

test("neutral and steady tilt survive quiet orientation, lost samples stop motion", (t) => {
  t.mock.timers.enable({ apis: ["setInterval", "Date"] });
  t.mock.method(performance, "now", () => Date.now());
  globalThis.screen = {};
  globalThis.DeviceOrientationEvent = {};
  t.after(() => {
    delete globalThis.screen;
    delete globalThis.DeviceOrientationEvent;
  });
  const listeners = {};
  const { $, pointer, calls } = setup(t, {
    DeviceOrientationEvent, isSecureContext: true,
    addEventListener(name, fn) { listeners[name] = fn; },
    removeEventListener(name) { delete listeners[name]; },
  });
  $("tiltBtn").pointerdown(pointer);
  listeners.deviceorientation({ beta: 0, gamma: 0 });
  t.mock.timers.tick(2000);
  listeners.deviceorientation({ beta: -30, gamma: 0 });
  for (let i = 0; i < 5; i++) {
    listeners.devicemotion({ accelerationIncludingGravity: { x: 0, y: -5, z: 8.5 } });
    t.mock.timers.tick(400);
  }
  assert.deepEqual(calls, ["tilt", "tilt"]);
  t.mock.timers.tick(600);
  assert.equal(calls.at(-1), "release");
  assert.deepEqual(listeners, {});
});
