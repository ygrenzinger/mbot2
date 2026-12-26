const onlineModeFrame = new Uint8Array([
  0xf3, 0xf6, 0x03, 0x00, 0x0d, 0x00, 0x01, 0x0e, 0xf4,
]);

function scriptFrame(script, idx, mode) {
  const scriptBytes = new TextEncoder().encode(script);
  const data = new Uint8Array(2 + scriptBytes.length);
  data[0] = scriptBytes.length & 0xff;
  data[1] = (scriptBytes.length >> 8) & 0xff;
  data.set(scriptBytes, 2);

  const datalen = data.length + 4;
  const hdrCheck = (((datalen >> 8) & 0xff) + (datalen & 0xff) + 0xf3) & 0xff;

  const out = new Uint8Array(datalen + 6);
  out[0] = 0xf3;
  out[1] = hdrCheck;
  out[2] = datalen & 0xff;
  out[3] = (datalen >> 8) & 0xff;
  out[4] = 0x28;
  out[5] = mode & 0xff;
  out[6] = idx & 0xff;
  out[7] = (idx >> 8) & 0xff;
  out.set(data, 8);

  let cksum = 0x28 + (mode & 0xff) + (idx & 0xff) + ((idx >> 8) & 0xff);
  for (let i = 0; i < data.length; i++) cksum += data[i];
  out[out.length - 2] = cksum & 0xff;
  out[out.length - 1] = 0xf4;
  return out;
}

function hexBytes(bytes) {
  return Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join(" ");
}

const textDecoder = new TextDecoder();

class F3Parser {
  constructor() {
    this.buf = [];
    this.receiving = false;
    this.datalen = 0;
  }

  feed(data) {
    const out = [];
    for (let i = 0; i < data.length; i++) {
      const r = this._feedByte(data[i]);
      if (r) out.push(r);
    }
    return out;
  }

  _feedByte(byte) {
    this.buf.push(byte);
    if (this.buf.length > 3) {
      const n = this.buf.length;
      const b3 = this.buf[n - 4],
        b2 = this.buf[n - 3];
      const b1 = this.buf[n - 2],
        b0 = this.buf[n - 1];
      if (b3 === 0xf3 && ((b0 + b1 + b3) & 0xff) === b2) {
        this.buf = [0xf3, b2, b1, b0];
        this.datalen = b1 + (b0 << 8);
        this.receiving = true;
      }
    }
    if (this.receiving) {
      const expected = this.datalen + 6;
      if (this.buf.length === expected && this.buf[0] === 0xf3) {
        const frame = this.buf;
        this.buf = [];
        this.receiving = false;
        this.datalen = 0;
        return this._parse(frame);
      }
      if (this.buf.length > 4096) {
        this.buf = [];
        this.receiving = false;
        this.datalen = 0;
      }
    } else if (this.buf.length > 64) {
      this.buf = this.buf.slice(-4);
    }
    return null;
  }

  _parse(frame) {
    if (frame.length < 8) return null;
    if (
      frame.at(-1) !== 0xf4 ||
      (frame.slice(4, -2).reduce((sum, b) => sum + b, 0) & 255) !== frame.at(-2)
    )
      return null;
    const type = frame[4];
    if (type === 0x28) {
      if (frame.length < 10) return null;
      const idx = frame[6] | (frame[7] << 8);
      const data = frame.slice(8, frame.length - 2);
      if (data.length < 2) return null;
      const payload = data.slice(2);
      const raw = textDecoder.decode(new Uint8Array(payload));
      return { type, idx, payload, raw };
    }
    return { type, idx: 0, payload: [], raw: "" };
  }
}
function parsePayload(raw) {
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}
export { onlineModeFrame, scriptFrame, F3Parser, parsePayload, hexBytes };
