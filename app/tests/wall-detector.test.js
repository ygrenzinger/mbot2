import test from "node:test";
import { execFileSync } from "node:child_process";
import { wallDetectorCommands } from "../robot/wall-detector.js";

test("uploaded worker handles hysteresis, timing, duplicate starts and heartbeat expiry", async () => {
  const frames = [];
  const commands = wallDetectorCommands(async (code) => frames.push(code));
  await commands.startWallDetector(123, () => true);
  execFileSync("python3", [
    "-c",
    `
import time, types
now = 0
tones = []
stops = []
volumes = []
def sleep(ms):
    global now
    now += ms
time.ticks_ms = lambda: now
time.ticks_diff = lambda a,b: a-b
time.sleep_ms = sleep
audio = types.SimpleNamespace(get_vol=lambda:37, set_vol=volumes.append,
    play_tone=lambda hz:tones.append((now,hz)),stop=lambda:stops.append(now))
def sample(index):
    if now == 50:
        _wall_start(456,_thread,wall_detector)
        assert _wall_state[0] == 123
    if now < 850: return 60 if now == 0 else 62
    if now < 900: return 63
    if now < 1350: return 25
    if now < 1650: return 15
    return 8
display = []
console = types.SimpleNamespace(clear=lambda:display.append((now,None)),
    set_font=lambda size:None, println=lambda text:display.append((now,text)))
cyberpi = types.SimpleNamespace(console=console,audio=audio,ultrasonic2=types.SimpleNamespace(get=sample))
_thread = types.SimpleNamespace(start_new_thread=lambda fn,args:fn(*args))
${frames.join("\n")}
assert tones == [(0,660),(800,660),(900,660),(1350,990),(1500,990),(1650,990)],tones
assert stops[-1] == now == 3000
assert display[-1] == (3000,None)
assert [x for x in display if x[1]] == [(0,"60 cm"),(500,"62 cm"),(1000,"25 cm"),(1500,"15 cm"),(2000,"8 cm")]
assert volumes[-1] == 37
assert _wall_state[4] == 60 and _wall_read(123) == -1
`,
  ]);
});
