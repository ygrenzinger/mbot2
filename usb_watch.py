#!/usr/bin/env python3
"""Watch for USB-C port / serial device changes on macOS and log them.

Usage: python3 usb_watch.py [seconds]
Run this, then plug/unplug the mBot2. Changes are printed and logged.
"""
import glob
import re
import subprocess
import sys
import time

IGNORE = {
    "/dev/cu.Bluetooth-Incoming-Port",
    "/dev/tty.Bluetooth-Incoming-Port",
    "/dev/cu.debug-console",
    "/dev/tty.debug-console",
    "/dev/cu.wlan-debug",
    "/dev/tty.wlan-debug",
}

PORT_KEYS = (
    "IOAccessoryDetect",
    "Plug Event Count",
    "ConnectionCount",
    "IOAccessoryUSBConnectString",
    "IOAccessoryUSBConnectType",
    "PlugOrientation",
    "AccessoryMode",
    "IOAccessoryUSBActive",
    "IOAccessoryUSBSuperSpeedActive",
    "IOAccessoryPowerMode",
)


def serial_ports():
    ports = set()
    for pattern in ("/dev/cu.*", "/dev/tty.*"):
        ports.update(glob.glob(pattern))
    return sorted(ports - IGNORE)


def usb_ports():
    """Return {port_name: {prop: value}} from AppleHPMDevice."""
    try:
        out = subprocess.run(
            ["ioreg", "-c", "AppleHPMDevice", "-r", "-w0", "-l"],
            capture_output=True, text=True, timeout=5,
        ).stdout
    except Exception as exc:  # pragma: no cover
        return {"error": str(exc)}
    ports = {}
    cur = None
    for line in out.splitlines():
        m = re.search(r"\+-o (Port-USB-C@\d+)", line)
        if m:
            cur = m.group(1)
            ports[cur] = {}
            continue
        if cur is not None:
            for key in PORT_KEYS:
                m = re.search(rf'"{re.escape(key)}" = (.+)', line)
                if m:
                    ports[cur][key] = m.group(1).strip()
    return ports


def usb_devices():
    """Return a sorted list of attached USB device descriptions."""
    try:
        out = subprocess.run(
            ["ioreg", "-p", "IOUSB", "-l", "-w0"],
            capture_output=True, text=True, timeout=5,
        ).stdout
    except Exception as exc:  # pragma: no cover
        return [f"<error: {exc}>"]
    devices = []
    cur = None
    for line in out.splitlines():
        m = re.match(r"^[ \t|+`-]*\+-o ([^<]+)<", line)
        if m:
            name = m.group(1).strip()
            if name == "Root" or "USBXHCI" in name:
                cur = None
            else:
                cur = {"name": name}
                devices.append(cur)
            continue
        if cur is not None:
            for key in ("USB Product Name", "USB Vendor Name", "USB Serial Number",
                        "idVendor", "idProduct"):
                m = re.search(rf'"{key}" = (.+?)$', line)
                if m and key not in cur:
                    cur[key] = m.group(1).strip().strip('"')
    return [
        " | ".join(f"{k}={v}" for k, v in d.items() if k != "name") or d["name"]
        for d in devices
    ]


def snapshot():
    return {"ports": serial_ports(), "usb": usb_devices(), "typec": usb_ports()}


def fmt_ports(tc):
    return "; ".join(
        f"{name}: detect={p.get('IOAccessoryDetect')} plugs={p.get('Plug Event Count')} "
        f"connect={p.get('IOAccessoryUSBConnectString')} orient={p.get('PlugOrientation')}"
        for name, p in tc.items()
    )


def main():
    duration = float(sys.argv[1]) if len(sys.argv) > 1 else 120.0
    start = time.time()
    prev = snapshot()
    ts = time.strftime("%H:%M:%S")
    print(f"[{ts}] watching for {duration:.0f}s", flush=True)
    print(f"  serial ports: {prev['ports'] or 'none'}", flush=True)
    print(f"  usb devices : {prev['usb'] or 'none'}", flush=True)
    print(f"  usb-c ports : {fmt_ports(prev['typec'])}", flush=True)
    while time.time() - start < duration:
        time.sleep(0.3)
        cur = snapshot()
        if cur != prev:
            ts = time.strftime("%H:%M:%S")
            print(f"[{ts}] CHANGE DETECTED", flush=True)
            if cur["ports"] != prev["ports"]:
                added = set(cur["ports"]) - set(prev["ports"])
                removed = set(prev["ports"]) - set(cur["ports"])
                print(f"  serial ports added={sorted(added) or 'none'} "
                      f"removed={sorted(removed) or 'none'}", flush=True)
            if cur["usb"] != prev["usb"]:
                added = [x for x in cur["usb"] if x not in prev["usb"]]
                removed = [x for x in prev["usb"] if x not in cur["usb"]]
                print(f"  usb added  ={added or 'none'}", flush=True)
                print(f"  usb removed={removed or 'none'}", flush=True)
            if cur["typec"] != prev["typec"]:
                print(f"  usb-c ports: {fmt_ports(cur['typec'])}", flush=True)
            print(f"  serial ports now: {cur['ports'] or 'none'}", flush=True)
            prev = cur
    print(f"[{time.strftime('%H:%M:%S')}] done", flush=True)


if __name__ == "__main__":
    main()
