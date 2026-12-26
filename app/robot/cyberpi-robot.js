function modCall(mod, fn, args) {
  if (mod === "mbot2") return `import mbot2;mbot2.${fn}(${args})`;
  return `${mod}.${fn}(${args})`;
}
function buildDistanceScreenScript(info) {
  return (
    "cyberpi.console.clear();cyberpi.console.set_font(24);" +
    `cyberpi.console.println(${JSON.stringify(info.screenValue)});` +
    "cyberpi.console.set_font(16);" +
    `cyberpi.console.println(${JSON.stringify(info.screenStatus)})`
  );
}
function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export function createRobot(session, log = () => {}) {
  let mod = "cyberpi.mbot2";
  const { send, queryValue } = session;
  const read = async (script, timeout) =>
    (await queryValue(script, timeout)).value;
  const getBattery = async () => {
    const value = await read("cyberpi.get_battery()");
    if (!Number.isFinite(value)) throw Error("Invalid battery response");
    return value;
  };
  function sendLed(r, g, b) {
    const script = `cyberpi.led.on(${r}, ${g}, ${b}, 'all')`;
    const task = send(script);
    log("LED " + script);
    return task;
  }
  function ledOff() {
    const task = send("cyberpi.led.off('all')");
    log("LED off");
    return task;
  }
  function beep() {
    const script = "cyberpi.audio.play('prompt-tone')";
    const task = send(script);
    log("Beep: " + script);
    return task;
  }
  function sendText(text) {
    const quoted = JSON.stringify(text);
    const script = `cyberpi.console.println(${quoted})`;
    const task = send(script);
    log("Screen: " + script);
    return task;
  }
  async function ping() {
    const samples = [];
    log("Ping x10 ('1+1', mode=1)…");
    try {
      for (let i = 0; i < 10; i++) {
        const { value, ms } = await queryValue("1+1", 2000);
        samples.push(ms);
        log(`  ping ${i + 1}: ret=${value} ${ms.toFixed(1)} ms`);
        await sleep(50);
      }
      const min = Math.min(...samples),
        max = Math.max(...samples);
      const avg = samples.reduce((a, b) => a + b, 0) / samples.length;
      log(
        `Ping summary: min ${min.toFixed(1)} ms, avg ${avg.toFixed(1)} ms, max ${max.toFixed(1)} ms`,
        "log-ok",
      );
    } catch (err) {
      log("Ping failed: " + err.message, "log-err");
    }
  }

  async function selfTest() {
    const tests = [
      ["1+1", "arithmetic"],
      ["cyberpi.get_firmware_version()", "firmware"],
      ["cyberpi.get_name()", "name"],
      ["cyberpi.get_shield()", "shield"],
      ["cyberpi.get_battery()", "battery"],
      [
        "__import__('mbot2').drive_speed is cyberpi.mbot2.drive_speed",
        "mbot2 module alias",
      ],
      ["__import__('mbot2').EM_stop is cyberpi.mbot2.EM_stop", "EM_stop alias"],
      ["'mbot2' in globals()", "mbot2 in live globals"],
      ["'import_cyberpi' in globals()", "import marker"],
    ];
    log("Self-test (mode=1 queries):");
    for (const [script, label] of tests) {
      try {
        const { value, ms } = await queryValue(script, 2000);
        log(
          `  [${label}] ${script} -> ${JSON.stringify(value)} (${ms.toFixed(0)} ms)`,
          "log-ok",
        );
      } catch (err) {
        log(`  [${label}] ${script} -> ERROR ${err.message}`, "log-err");
      }
    }
  }
  return {
    setModule(value) {
      mod = value;
    },
    async connect(lost) {
      const name = await session.open(lost);
      await send(modCall(mod, "motor_stop", "'all'"));
      await send(modCall(mod, "EM_stop", "'all'"));
      return { name, battery: await getBattery() };
    },
    disconnect: session.close,
    getBattery,
    getVolume: () => read("cyberpi.audio.get_vol()", 1500),
    getDistance: () => read("cyberpi.ultrasonic2.get(1)", 1500),
    // EM1 is the inverted physical right wheel.
    drive: ({ left, right }) =>
      send(modCall(mod, "drive_speed", [-right, left].join(", ")), 0, "drive"),
    stop: () => send(modCall(mod, "EM_stop", "'all'"), 0, "stop"),
    tone(freq, duration, volume) {
      const prefix =
        volume == null ? "" : "cyberpi.audio.set_vol(" + volume + ");";
      return send(
        prefix + "cyberpi.audio.play_tone(" + freq + ", " + duration + ")",
      );
    },
    silence: (volume) =>
      send(
        "cyberpi.audio.stop()" +
          (volume == null ? "" : ";cyberpi.audio.set_vol(" + volume + ")"),
      ),
    showDistance: (info) => send(buildDistanceScreenScript(info)),
    clearScreen: () => send("cyberpi.console.clear()"),
    sendLed,
    ledOff,
    beep,
    sendText,
    ping,
    selfTest,
  };
}
