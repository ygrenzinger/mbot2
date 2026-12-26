// State shared with live-mode queries: generation, running, heartbeat, cm, samples.
export const worker = `

def wall_detector(s):
    audio = cyberpi.audio
    shown = None
    zone = 0
    second = sounding = False
    last = time.ticks_ms()
    try:
        volume = audio.get_vol()
        while s[1] and time.ticks_diff(time.ticks_ms(), s[2]) < 3000:
            start = time.ticks_ms()
            cm = cyberpi.ultrasonic2.get(1)
            if not isinstance(cm, (int, float)) or not 0 <= cm < 10000:
                break
            if not s[1]:
                break
            s[3] = cm
            s[4] += 1
            level = 0
            for i, limit in enumerate((60, 40, 20, 10)):
                if cm <= limit + (2 if zone > i else 0):
                    level = i + 1
            now = time.ticks_ms()
            elapsed = time.ticks_diff(now, last)
            if level != zone:
                if sounding:
                    audio.stop()
                sounding = second = False
                zone = level
                elapsed = 1000
                if not zone:
                    audio.set_vol(volume)
            if sounding and zone < 4 and elapsed >= 75:
                audio.stop()
                sounding = False
            gap = 800 if zone == 1 else max(300, min(800, int(300 + (cm-20)*25)))
            if zone == 3:
                gap = 150 if second else 250
            if zone and not sounding and elapsed >= gap:
                audio.set_vol(max(30, min(85, int(90-cm))))
                audio.play_tone(990 if zone >= 3 else 660)
                sounding = True
                last = now
                second = zone == 3 and not second
            value = int(cm + 0.5)
            if shown is None or (value != shown and time.ticks_diff(now, drawn) >= 500):
                cyberpi.console.clear()
                cyberpi.console.set_font(24)
                cyberpi.console.println(str(value) + " cm")
                shown = value
                drawn = now
            time.sleep_ms(max(1, 50-time.ticks_diff(time.ticks_ms(), start)))
    finally:
        try:
            if sounding:
                audio.stop()
            if zone:
                audio.set_vol(volume)
        finally:
            try:
                cyberpi.console.clear()
                cyberpi.console.set_font(16)
            finally:
                s[1] = False
                s[3] = -1

def _wall_read(key, stop=False):
    s = _wall_state
    if key != s[0] or s[3] == -1:
        return -1
    if stop:
        s[1] = False
    elif s[1]:
        s[2] = time.ticks_ms()
    return s[3]

def _wall_start(key, threads, run):
    global _wall_state
    if '_wall_state' in globals() and _wall_state[3] != -1:
        return
    _wall_state = [key, True, time.ticks_ms(), -2, 0]
    try:
        threads.start_new_thread(run, (_wall_state,))
    except:
        _wall_state[3] = -1
        raise
`;

export function wallDetectorCommands(read) {
  async function confirm(key, stop) {
    for (let i = 0; i < 10; i++) {
      const cm = await read(
        `_wall_read(${key},${stop ? "True" : "False"})`,
        700,
      );
      if (stop ? cm === -1 : Number.isFinite(cm) && cm >= 0) return;
      if (!stop && cm === -1) break;
      await new Promise((resolve) => setTimeout(resolve, 50));
    }
    throw Error(
      "Wall detector worker did not confirm " + (stop ? "shutdown" : "startup"),
    );
  }
  return {
    async startWallDetector(key, current) {
      // Short frames allow priority STOP writes between chunks.
      for (let i = 0; i < worker.length; i += 160) {
        if (!current()) return;
        const assignment = `_wall_src${i ? "+=" : "="}${JSON.stringify(worker.slice(i, i + 160))}`;
        await read(`exec(${JSON.stringify(assignment)})`, 1500);
      }
      if (!current()) return;
      await read("exec(_wall_src)", 3000);
      if (!current()) return;
      await read(`_wall_start(${key},_thread,wall_detector)`, 1500);
      if (current()) await confirm(key, false);
    },
    stopWallDetector: (key) => confirm(key, true),
    readWallDetector: (key) => read(`_wall_read(${key})`, 1000),
  };
}
