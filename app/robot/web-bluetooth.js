const NAME_PREFIX = "Makeblock";
const CHUNK_SIZE = 20;
// ---------------------------------------------------------------------------
const SERVICE_UUID = "0000ffe1-0000-1000-8000-00805f9b34fb";
const NOTIFY_UUID = "0000ffe2-0000-1000-8000-00805f9b34fb";
const WRITE_UUID = "0000ffe3-0000-1000-8000-00805f9b34fb";

export function webBluetooth(log) {
  let device, gatt, writeChar, notifyChar, onNotification, onDisconnected;
  async function connect(data, lost) {
    if (!navigator.bluetooth)
      throw Error(
        "Web Bluetooth unavailable. Use Chrome over HTTPS or localhost.",
      );
    onNotification = (event) => {
      const value = event.target.value;
      if (!value || value.byteLength === 0) return;
      const bytes = new Uint8Array(
        value.buffer,
        value.byteOffset,
        value.byteLength,
      );
      data(bytes);
    };
    onDisconnected = lost;
    log(
      `Requesting device with name prefix '${NAME_PREFIX}' (no service filter on advertisement)…`,
    );
    device = await navigator.bluetooth.requestDevice({
      filters: [{ namePrefix: NAME_PREFIX }],
      optionalServices: [SERVICE_UUID],
    });
    device.addEventListener("gattserverdisconnected", onDisconnected);
    log(`Found ${device.name}, connecting…`);
    gatt = await device.gatt.connect();
    log("Connected, discovering service FFE1…");
    const service = await gatt.getPrimaryService(SERVICE_UUID);
    writeChar = await service.getCharacteristic(WRITE_UUID);
    notifyChar = await service.getCharacteristic(NOTIFY_UUID);
    log(
      `writeWithoutResponse=${!!(writeChar.properties && writeChar.properties.writeWithoutResponse)}`,
    );
    notifyChar.addEventListener("characteristicvaluechanged", onNotification);
    await notifyChar.startNotifications();
    log("Notifications enabled on FFE2 (CCCD written)", "log-ok");

    return device.name;
  }
  async function writeChunked(bytes) {
    if (!writeChar || !gatt || !gatt.connected)
      throw new Error("not connected");
    const useNoResp = !!(
      writeChar.properties && writeChar.properties.writeWithoutResponse
    );
    for (let off = 0; off < bytes.length; off += CHUNK_SIZE) {
      const chunk = bytes.slice(off, off + CHUNK_SIZE);
      if (
        useNoResp &&
        typeof writeChar.writeValueWithoutResponse === "function"
      ) {
        await writeChar.writeValueWithoutResponse(chunk);
      } else {
        await writeChar.writeValue(chunk);
      }
    }
  }

  function disconnect() {
    notifyChar?.removeEventListener(
      "characteristicvaluechanged",
      onNotification,
    );
    device?.removeEventListener("gattserverdisconnected", onDisconnected);
    if (device?.gatt.connected) device.gatt.disconnect();
  }
  return {
    connect,
    disconnect,
    write: writeChunked,
    raw: () => ({ device, gatt, writeChar, notifyChar }),
  };
}
