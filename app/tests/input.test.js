import test from "node:test";
import assert from "node:assert/strict";
import { bindInputs } from "../ui/input.js";

test("switching away from a held joystick releases drive and ignores further moves", (t) => {
  globalThis.window = {};
  t.after(() => delete globalThis.window);
  const elements = {};
  function $(id) {
    return elements[id] ??= {
      hidden: false,
      prepend() {},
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
  };
  bindInputs({ $, controller, isReady: () => true });
  const pointer = { pointerId: 1, clientX: 120, clientY: 0, preventDefault() {} };
  $("speedSlider").value = 80;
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
  assert.equal($("controlSlot").hidden, false);
  assert.equal($("tiltMode")["aria-pressed"], "true");
  $("stickMode").click();
  assert.equal($("stick").hidden, false);
  assert.equal($("controlSlot").hidden, true);
});
