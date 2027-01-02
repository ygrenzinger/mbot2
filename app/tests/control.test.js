import test from "node:test";
import assert from "node:assert/strict";
import { createController } from "../application/controller.js";
import { wheels, tiltVector } from "../core/motion.js";
import { classifyDistance } from "../core/distance.js";
import { distancePresentation } from "../ui/distance.js";
import { createRobot } from "../robot/cyberpi-robot.js";
import { createSession } from "../robot/session.js";
import { scriptFrame, F3Parser } from "../robot/protocol.js";

test("wheel normalization and orientation smoothing", () => {
  assert.deepEqual(wheels({ x: 1, y: 1 }, 100), {
    left: 100,
    right: 14.3,
    active: true,
  });
  assert.deepEqual(
    tiltVector({ baseBeta: 0, baseGamma: 0, x: 0, y: 0 }, -30, 2, 0),
    { x: 0, y: 0.25 },
  );
});
test("distance boundaries, labels", () => {
  assert.deepEqual(
    [10, 11, 20, 21, 60, 61, 300].map(
      (cm) => distancePresentation(classifyDistance(cm)).stateClass,
    ),
    ["too-close", "near", "near", "caution", "caution", "clear", "out"],
  );
});
test("fragmented and corrupted frames", () => {
  const parser = new F3Parser();
  const frame = scriptFrame("é", 513, 1);
  assert.deepEqual(parser.feed(frame.slice(0, 5)), []);
  assert.equal(parser.feed(frame.slice(5))[0].raw, "é");
  frame[10] ^= 1;
  assert.deepEqual(parser.feed(frame), []);
});
async function fakeLink() {
  const sent = [];
  let receive, delay;
  const session = createSession(
    {
      connect(data) {
        receive = data;
      },
      disconnect() {},
      write(bytes) {
        if (bytes[4] === 40) sent.push(new F3Parser().feed(bytes)[0]);
        return delay;
      },
    },
    undefined,
    undefined,
    () => {},
  );
  await session.open();
  return {
    session,
    sent,
    receive,
    block(p) {
      delay = p;
    },
  };
}
test("out of order replies, timeout and teardown", async () => {
  const { session, receive } = await fakeLink();
  const one = session.query("a"),
    two = session.query("b");
  receive(scriptFrame("B", 2, 1));
  receive(scriptFrame("A", 1, 1));
  assert.deepEqual(await Promise.all([one, two]), ["A", "B"]);
  await assert.rejects(session.query("c", 1), /timeout/);
  const pending = session.query("d");
  session.close();
  await assert.rejects(pending, /disconnected/);
});
test("drive maps chassis-relative wheel speeds to EM1 and inverted EM2", async () => {
  const { session, sent } = await fakeLink();
  const robot = createRobot(session);
  for (const [direction, left, right, em1, em2] of [
    ["forward", 30, 30, 30, -30],
    ["backward", -30, -30, -30, 30],
    ["left pivot", -30, 30, -30, -30],
    ["right pivot", 30, -30, 30, 30],
    ["stop", 0, 0, 0, 0],
  ]) {
    await robot.drive({ left, right });
    assert.equal(
      sent.at(-1).raw,
      `_drive(cyberpi.mbot2, ${em1}, ${em2})`,
      direction,
    );
  }
  session.close();
});
test("stop precedes telemetry and cancels unsent motion", async () => {
  const { session, sent, block } = await fakeLink();
  const robot = createRobot(session);
  await robot.drive({ left: 30, right: 10 });
  const gate = Promise.withResolvers();
  block(gate.promise);
  const tasks = [
    robot.beep(),
    robot.ledOff(),
    robot.drive({ left: 10, right: 30 }),
    robot.stop(),
  ];
  gate.resolve();
  await Promise.all(tasks);
  assert.deepEqual(
    sent.map((x) => x.raw),
    [
      "_drive(cyberpi.mbot2, 30, -10)",
      "cyberpi.audio.play('prompt-tone')",
      "_brake(cyberpi.mbot2)",
      "cyberpi.led.off('all')",
    ],
  );
});
function fixture(t) {
  t.mock.timers.enable({ apis: ["setInterval", "setTimeout", "Date"] });
  const events = [];
  const robot = {
    connect: async () => ({ battery: 60 }),
    readWallDetector: async () => 12,
    heartbeat: async () => {},
    getDistance: async () => 12,
    setModule() {},
    disconnect() {},
  };
  for (const key of ["drive", "stop", "startWallDetector", "stopWallDetector"])
    robot[key] = async () => {
      events.push(key);
    };
  const controller = createController(() => robot, undefined, {
    now: Date.now,
    setInterval,
    clearInterval,
    setTimeout,
    clearTimeout,
  });
  let state;
  controller.subscribe((s) => (state = s));
  return { controller, events, robot, state: () => state };
}
for (const reason of ["release", "hidden", "stall", "tab"]) {
  test("driving stops on " + reason, async (t) => {
    const { controller: c, events } = fixture(t);
    await c.connect();
    c.update("tilt", { x: 0, y: 1 });
    assert.ok(events.includes("drive"));
    if (reason === "release") c.release();
    else if (reason === "stall") t.mock.timers.tick(500);
    else c.activity(reason !== "hidden", reason !== "tab");
    assert.ok(events.includes("stop"));
    const count = events.length;
    t.mock.timers.tick(200);
    assert.ok(!events.slice(count).includes("drive"));
  });
}
test("sensor failure silences wall detector and marks stale", async (t) => {
  const { controller: c, events, robot, state } = fixture(t);
  await c.connect();
  assert.equal(state().wallDetector, false);
  await c.toggleWallDetector();
  assert.ok(events.includes("startWallDetector"));
  robot.readWallDetector = async () => {
    throw Error("offline");
  };
  t.mock.timers.tick(250);
  await Promise.resolve();
  assert.equal(state().distance.status, "stale");
  assert.ok(events.includes("stopWallDetector"));
});
test("no motion during initialization, late sensor result ignored across reconnect", async (t) => {
  const { controller: c, robot, state, events } = fixture(t);
  const gate = Promise.withResolvers();
  robot.getDistance = () => gate.promise;
  const connecting = c.connect();
  c.update("stick", { x: 1, y: 0 });
  assert.deepEqual(events, []);
  await connecting;
  c.linkLost();
  robot.getDistance = async () => 70;
  await c.connect();
  gate.resolve(3);
  await Promise.resolve();
  assert.equal(state().distance.info.cm, 70);
  assert.ok(!events.includes("startWallDetector"));
});

test("wall detector requires opt-in and stops on pause and disconnect", async (t) => {
  const { controller: c, state, events } = fixture(t);
  await c.connect();
  assert.equal(state().wallDetector, false);
  await c.toggleWallDetector();
  assert.equal(state().wallDetector, true);
  await c.toggleWallDetector();
  assert.equal(state().wallDetector, false);
  await c.toggleWallDetector();
  c.activity(false, true);
  assert.equal(state().wallDetector, false);
  await Promise.resolve();
  c.activity(true, true);
  await c.toggleWallDetector();
  await c.disconnect();
  await c.connect();
  assert.equal(state().wallDetector, false);
  assert.equal(events.filter((x) => x === "stopWallDetector").length, 3);
});
test("duplicate clicks and late startup cannot revive a paused wall detector", async (t) => {
  const { controller: c, robot, state } = fixture(t);
  const gate = Promise.withResolvers();
  let starts = 0;
  robot.startWallDetector = () => {
    starts++;
    return gate.promise;
  };
  await c.connect();
  const task = c.toggleWallDetector();
  await c.toggleWallDetector();
  assert.equal(starts, 1);
  c.activity(true, false);
  gate.resolve();
  await task;
  assert.equal(state().wallDetector, false);
});
test("unsupported worker leaves wall detector off", async (t) => {
  const { controller: c, robot, state } = fixture(t);
  robot.startWallDetector = async () => {
    throw Error("unsupported");
  };
  await c.connect();
  await c.toggleWallDetector();
  assert.equal(state().wallDetectorPending, false);
  assert.equal(state().wallDetector, false);
});

test("500 ms heartbeats disconnect after three consecutive failures", async (t) => {
  const { controller, robot, state } = fixture(t);
  let count = 0;
  robot.heartbeat = async () => {
    if (++count !== 3) throw Error("timeout");
  };
  await controller.connect();
  for (let i = 1; i <= 6; i++) {
    t.mock.timers.tick(500);
    await new Promise(setImmediate);
    assert.equal(count, i);
    assert.equal(state().status, i < 6 ? "ready" : "disconnected");
  }
  t.mock.timers.tick(500);
  assert.equal(count, 6);
});

test("a short browser delay does not release a steady tilt", async (t) => {
  const { controller, events } = fixture(t);
  await controller.connect();
  controller.update("tilt", { x: 0, y: 1 });
  await new Promise(setImmediate);
  t.mock.timers.tick(400);
  assert.deepEqual(events, ["drive", "drive"]);
  controller.release();
  assert.equal(events.at(-1), "stop");
});
