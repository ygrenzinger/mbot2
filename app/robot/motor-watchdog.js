// Only the worker starts motors. Live commands replace a single pending
// request, so a failed worker cannot leave an unguarded drive path.
const worker = `
import time

def _motor_loop(s):
    previous = None
    s['tick'] = time.ticks_ms()
    s['alive'] = True
    try:
        while s is _motor_state:
            cmd = s['cmd']
            now = time.ticks_ms()
            s['tick'] = now
            if time.ticks_diff(now, s['link']) >= 4000:
                break
            if cmd is not None and time.ticks_diff(now, cmd[0]) >= 500:
                s['expired'] = True
                s['cmd'] = None
                cmd = None
            if cmd is not previous:
                if cmd is None:
                    cyberpi.mbot2.EM_stop('all')
                else:
                    cmd[1].drive_speed(cmd[2], cmd[3])
                previous = cmd
            time.sleep_ms(10)
    finally:
        s['alive'] = False
        if previous is not None or s['cmd'] is not None:
            cyberpi.mbot2.EM_stop('all')

def _motor_start(threads):
    global _motor_state
    _motor_state = dict(cmd=None, alive=False, expired=False, link=time.ticks_ms())
    threads.start_new_thread(_motor_loop, (_motor_state,))

def _motor_ping():
    s = _motor_state
    s['link'] = time.ticks_ms()
    return int(s['alive'] and not s['expired'] and time.ticks_diff(s['link'], s['tick']) < 500)

def _drive(m, left, right):
    s = _motor_state
    now = time.ticks_ms()
    old = s['cmd']
    if old is not None and time.ticks_diff(now, old[0]) >= 500:
        return
    if s['alive'] and not s['expired']:
        s['cmd'] = (now, m, left, right)

def _brake(m):
    _motor_state['cmd'] = None
    m.EM_stop('all')
    _motor_state['expired'] = False
`;

export async function installWatchdog(read) {
  for (let i = 0; i < worker.length; i += 160) {
    const chunk = JSON.stringify(worker.slice(i, i + 160));
    await read(`exec(${JSON.stringify(`_motor_src${i ? "+=" : "="}${chunk}`)})`);
  }
  await read("exec(_motor_src)");
  await read("_motor_start(_thread)");
  for (let i = 0; i < 10; i++) {
    if ((await read("_motor_ping()")) === 1) return;
    await new Promise((resolve) => setTimeout(resolve, 50));
  }
  throw Error("Motor watchdog startup failed");
}
