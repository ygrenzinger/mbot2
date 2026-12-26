import {
  onlineModeFrame,
  scriptFrame,
  F3Parser,
  parsePayload,
  hexBytes,
} from "./protocol.js";
function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

// One session per connection. Only the active frame may finish ahead of STOP.
export function createSession(
  transport,
  log = () => {},
  verbose = () => false,
  delay = sleep,
) {
  const parser = new F3Parser();
  let connected = false,
    closed = false,
    busy = false,
    queue = [];
  let nextIdx = 1;
  const pending = new Map(); // idx -> { resolve, reject, timer, script }
  function nextSeq() {
    const idx = nextIdx;
    nextIdx = nextIdx >= 0xffff ? 1 : nextIdx + 1;
    return idx;
  }

  async function pump() {
    if (busy) return;
    busy = true;
    while (queue.length) {
      const job = queue.shift();
      try {
        await transport.write(job.bytes);
        job.resolve();
      } catch (error) {
        job.reject(error);
      }
    }
    busy = false;
  }
  function enqueueBytes(bytes, kind, idx) {
    return new Promise((resolve, reject) => {
      if (!connected) return reject(Error("disconnected"));
      const job = { bytes, kind, idx, resolve, reject };
      if (kind === "stop") {
        queue = queue.filter((item) => {
          if (item.kind !== "drive") return true;
          item.resolve(false);
          return false;
        });
        queue.unshift(job);
      } else queue.push(job);
      pump();
    });
  }
  function sendScript(code, mode = 0, kind) {
    const idx = nextSeq();
    const frame = scriptFrame(code, idx, mode);
    if (verbose()) {
      log(
        `TX [idx=${idx} mode=${mode}] ${code} (${frame.length}B) ${hexBytes(frame)}`,
        "log-tx",
      );
    }

    return enqueueBytes(frame, kind);
  }
  function query(script, timeoutMs = 2000) {
    return new Promise((resolve, reject) => {
      if (!connected) {
        reject(new Error("not connected"));
        return;
      }
      const idx = nextSeq();
      const frame = scriptFrame(script, idx, 1);
      if (verbose()) {
        log(
          `TX [idx=${idx} mode=1] ${script} (${frame.length}B) ${hexBytes(frame)}`,
          "log-tx",
        );
      }
      const timer = setTimeout(() => {
        if (pending.has(idx)) {
          queue = queue.filter((job) => job.idx !== idx);
          pending.delete(idx);
          reject(new Error(`timeout after ${timeoutMs} ms (${script})`));
        }
      }, timeoutMs);
      pending.set(idx, { resolve, reject, timer, script });
      enqueueBytes(frame, "query", idx).catch((err) => {
        if (pending.has(idx)) {
          clearTimeout(timer);
          pending.delete(idx);
          reject(err);
        }
      });
    });
  }

  async function queryValue(script, timeoutMs = 2000) {
    const t0 = performance.now();
    const raw = await query(script, timeoutMs);
    const dt = performance.now() - t0;
    const parsed = parsePayload(raw);
    if (parsed && Object.prototype.hasOwnProperty.call(parsed, "err")) {
      throw new Error(`${parsed.err} (${script})`);
    }
    const value =
      parsed && Object.prototype.hasOwnProperty.call(parsed, "ret")
        ? parsed.ret
        : raw;
    return { value, raw, ms: dt };
  }

  function receive(bytes) {
    if (verbose()) log("RX raw: " + hexBytes(bytes), "log-rx");
    for (const r of parser.feed(bytes)) {
      if (r.type === 0x28) {
        log(`RX idx=${r.idx} ${r.raw}`, "log-rx");
        const p = pending.get(r.idx);
        if (p) {
          clearTimeout(p.timer);
          pending.delete(r.idx);
          p.resolve(r.raw);
        }
      } else {
        log(
          `RX frame type 0x${r.type.toString(16).padStart(2, "0")}`,
          "log-rx",
        );
      }
    }
  }

  function rejectAllPending(reason) {
    for (const p of pending.values()) {
      clearTimeout(p.timer);
      try {
        p.reject(new Error(reason));
      } catch {}
    }
    pending.clear();
  }

  async function open(lost) {
    const name = await transport.connect(receive, lost);
    if (closed) throw Error("closed");
    connected = true;
    await enqueueBytes(onlineModeFrame);
    await delay(500);
    return name;
  }
  function close() {
    closed = true;
    connected = false;
    rejectAllPending("disconnected");
    for (const item of queue.splice(0)) item.reject(Error("disconnected"));
    transport.disconnect();
  }
  return {
    open,
    close,
    send: sendScript,
    query,
    queryValue,
    raw: transport.raw,
  };
}
