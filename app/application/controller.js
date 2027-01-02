import { driveController } from "./drive.js";
import { distanceMonitor } from "./distance.js";
const systemClock = {
  now: () => performance.now(),
  ...Object.fromEntries(
    ["setInterval", "clearInterval", "setTimeout", "clearTimeout"].map((k) => [
      k,
      globalThis[k].bind(globalThis),
    ]),
  ),
};

/** @param {() => ReturnType<import('../robot/cyberpi-robot.js').createRobot>} factory */
export function createController(factory, log = () => {}, clock = systemClock) {
  let state = {
    status: "disconnected",
    battery: null,
    name: "",
    wallDetector: false,
    wallDetectorPending: false,
    distance: null,
    source: null,
  };
  const listeners = new Set();
  function emit(patch) {
    state = Object.freeze({ ...state, ...patch });
    for (const listener of listeners) listener(state);
  }
  let robot,
    features,
    visible = true,
    control = true,
    mod = "cyberpi.mbot2",
    rpm = 80;
  const ready = () => state.status === "ready";
  const allowed = () => ready() && visible && control;
  function cleanup(current) {
    if (current !== robot || !current) return;
    const old = features;
    robot = features = null;
    current.disconnect();
    old?.dispose();
    emit({
      status: "disconnected",
      wallDetector: false,
      wallDetectorPending: false,
      battery: null,
      name: "",
      distance: null,
      tiltError: null,
      source: null,
      rate: null,
    });
  }
  function lost(current) {
    if (current !== robot) return;
    log(
      "Bluetooth link lost. Check that the robot has stopped.",
      "log-err",
    );
    cleanup(current);
  }
  function setup(current) {
    const writes = new Set();
    function track(task) {
      const result = Promise.resolve(task).catch((error) => {
        if (current === robot) log(error.message, "log-err");
      });
      writes.add(result);
      result.then(() => writes.delete(result));
      return result;
    }
    const options = { robot: current, clock, emit, log, track, allowed };
    const drive = driveController(options);
    drive.setMaxRpm(rpm);
    const distance = distanceMonitor(options);

    async function battery() {
      try {
        const value = await current.getBattery();
        if (current === robot && ready()) {
          emit({ battery: value });
          log("Battery: " + value + "%");
        }
      } catch (error) {
        log(error.message, "log-err");
      }
    }
    const timer = clock.setInterval(() => {
      if (visible && ready()) battery();
    }, 5000);
    let misses = 0;
    const heartbeat = clock.setInterval(async () => {
      if (!ready()) return;
      try {
        await current.heartbeat();
        misses = 0;
      } catch (error) {
        if (current !== robot || !ready()) return;
        log("Heartbeat failed: " + error.message, "log-err");
        if (++misses >= 3) await disconnect();
      }
    }, 500);
    function pause() {
      drive.release();
      distance.pause();
    }
    return {
      drive,
      distance,
      battery,
      track,
      pause,
      dispose() {
        clock.clearInterval(timer);
        clock.clearInterval(heartbeat);
        pause();
      },
      drain: () => Promise.all([...writes]),
    };
  }
  async function connect() {
    if (robot) return;
    const current = (robot = factory());
    emit({ status: "connecting" });
    try {
      current.setModule(mod);
      const info = await current.connect(() => lost(current));
      if (robot !== current) return;
      features = setup(current);
      emit({ ...info, status: "ready" });
      log("Handshake complete — GO, battery " + info.battery + "%", "log-ok");
      if (allowed()) features.distance.start();
    } catch (error) {
      if (robot === current) {
        log(error.message, "log-err");
        cleanup(current);
      }
    }
  }
  async function disconnect() {
    if (!ready()) return;
    const current = robot;
    emit({ status: "disconnecting" });
    features.pause();
    await Promise.race([
      features.drain(),
      new Promise((resolve) => clock.setTimeout(resolve, 300)),
    ]);
    cleanup(current);
  }
  return {
    connect,
    disconnect,
    subscribe(fn) {
      listeners.add(fn);
      fn(state);
      return () => listeners.delete(fn);
    },
    setModule(value) {
      mod = value;
      robot?.setModule(value);
    },
    setMaxRpm(value) {
      rpm = value;
      features?.drive.setMaxRpm(value);
    },
    update: (...args) => features?.drive.update(...args),
    release: () => features?.drive.release(),
    emergencyStop() {
      if (features) features.drive.release(true);
    },
    activity(shown, selected) {
      const before = allowed();
      visible = shown;
      control = selected;
      if (before && !allowed()) features.pause();
      else if (!before && allowed()) features.distance.start();
    },
    linkLost() {
      if (robot) lost(robot);
    },
    toggleWallDetector() {
      if (allowed()) return features.distance.toggleWallDetector();
    },
    readBattery: () => features?.battery(),
    ...Object.fromEntries(
      ["ping", "selfTest", "beep", "sendText", "sendLed", "ledOff"].map(
        (key) => [
          key,
          (...args) => {
            if (ready()) return features.track(robot[key](...args));
          },
        ],
      ),
    ),
  };
}
