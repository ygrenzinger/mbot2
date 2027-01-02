import test from "node:test";
import { execFileSync } from "node:child_process";
import { installWatchdog } from "../robot/motor-watchdog.js";

test("uploaded motor worker expires drive independently of link pings", async () => {
  const frames = [];
  await installWatchdog(async (code) => {
    frames.push(code);
    return 1;
  });
  execFileSync("python3", ["-c", `
import time, types
now = 0
events = []
m = types.SimpleNamespace(
    drive_speed=lambda l,r:events.append((now,l,r)),
    EM_stop=lambda which:events.append((now,which)))
cyberpi = types.SimpleNamespace(mbot2=m)
time.ticks_ms = lambda: now
time.ticks_diff = lambda a,b: a-b
def sleep(ms):
    global now
    now += ms
    if now == 10 or now == 410:
        _drive(m,30,-30)
    if now == 500:
        assert _motor_ping() == 1
    if now == 920:
        assert _motor_ping() == 0
        _drive(m,50,-50)
    if now == 950:
        _brake(m)
    if now == 960:
        _drive(m,20,-20)
time.sleep_ms = sleep
_thread = types.SimpleNamespace(start_new_thread=lambda fn,args:fn(*args))
${frames.join("\n")}
assert events == [(10,30,-30),(410,30,-30),(910,'all'),(950,'all'),(960,20,-20),(1460,'all')], events
assert _motor_ping() == 0
`]);
});
