"""Manage CyberPi user slots over BLE raw REPL."""

import argparse
import asyncio
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from bleak.exc import BleakError

from . import ble_proto as ble
from . import program_slots as slots
from . import upload_snapshot as snapshot


async def discover(address):
    found = await ble.BleakScanner.discover(timeout=8, return_adv=True)
    matches = []
    for device, adv in found.values():
        name = ble.advertisement_name(device, adv)
        if name.startswith("Makeblock_") and (
            not address or device.address.casefold() == address.casefold()
        ):
            matches.append((name, device.address))
    if len(matches) != 1:
        raise ValueError(
            f"Found {len(matches)} matching robots. Use --device with an exact identifier from ble_scan"
        )
    return matches[0]


def identify(address):
    name, address = asyncio.run(discover(address))
    os.environ.update(MBOT_BLE_NAME=name, MBOT_BLE_ADDRESS=address)
    values = snapshot.live(list(snapshot.FIELDS.values()))
    device = dict(zip(snapshot.FIELDS, values, strict=True), name=name, address=address)
    print(
        name,
        address,
        "firmware",
        device["firmware"],
        "configured file",
        device["run_file_name"],
    )
    if device["firmware"] != slots.FIRMWARE or device["shield"] != "mbot2":
        raise ValueError("Unsupported firmware or shield")
    return device


def execute(args):
    if args.command in ("upload", "restore"):
        destination = slots.slot_path(args.slot)
        print(f"Program {args.slot} → {destination} via raw REPL")
        if args.slot != 2:
            print(
                "Menu mapping inferred from filenames. Only Program 2 has been tested."
            )
    if args.command == "upload":
        data = slots.source(args.path)
        print(f"{len(data)} source bytes")
        if args.dry_run:
            print(
                f"Offline dry run. Device {args.device or 'unspecified'}, firmware (requires {slots.FIRMWARE}), occupancy and capacity unchecked. No transfer or launch."
            )
            return
    device = identify(args.device)
    if args.command in ("programs", "backup"):
        if args.command == "backup" and args.output.exists():
            raise ValueError("Backup output must be a new directory")
        print(
            "Entering raw REPL may affect startup. Cold boot disconnected after inspection.",
            flush=True,
        )
        if args.command == "backup":
            slots.backup(args.output, device)
            print("Verified backup", args.output)
        else:
            files = snapshot.inventory()
            for name in sorted(
                snapshot.SLOTS
                | {n for n in files if n.startswith("_xx_") and n.endswith(".py")}
            ):
                print(name, f"{files[name]} bytes" if name in files else "missing")
            print("CyberOS slot selection unverified")
        return
    if args.command == "restore":
        data = slots.load_backup(args.path, device, destination)
        if data is None:
            raise ValueError("Original file absent. Deletion unsupported")
        print(f"{len(data)} backup bytes")
    if len(data) > slots.MAX_SOURCE:
        raise ValueError("Program exceeds transfer limit")
    print(
        "Raw REPL verification affects startup. Repeat the disconnected cold boot check.",
        flush=True,
    )
    if args.command == "upload" and not args.backup:
        print("Skipping recovery backup. Checking target slot only.", flush=True)
        slots.replace(args.slot, None, data, overwrite=args.overwrite)
    else:
        folder = (
            Path.home()
            / ".mbot2-backups"
            / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        )
        files = slots.backup(folder, device)
        print("Recovery backup", folder, flush=True)
        name = destination.removeprefix("/flash/")
        original = files.get(name)
        if original is None:
            raise ValueError("Slot file missing. Refusing to create it")
        if len(original) > slots.MAX_SOURCE:
            raise ValueError("Current program exceeds restore limit")
        slots.check_replacement(original, args.overwrite)
        slots.replace(args.slot, original, data)
    print(
        f"Transfer complete. Read-back verified ({len(data)} bytes). BLE disconnected."
    )
    print(
        f"Selection and launch untested. Power-cycle, then select and run Program {args.slot} in CyberOS."
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--device",
        default=os.getenv("MBOT_BLE_ADDRESS"),
        help="exact BLE address or peripheral ID",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("programs").add_argument("action", choices=["list"])
    commands.add_parser("backup").add_argument("--output", type=Path, required=True)
    for name in ("upload", "restore"):
        sub = commands.add_parser(name)
        sub.add_argument("path", type=Path)
        sub.add_argument("--slot", type=int, choices=range(1, 9), required=True)
        sub.add_argument("--overwrite", action="store_true")
        if name == "upload":
            sub.add_argument(
                "--backup",
                action="store_true",
                help="save a verified flash backup first",
            )
            sub.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    try:
        execute(args)
    except (
        ValueError,
        RuntimeError,
        OSError,
        BleakError,
        KeyError,
        TypeError,
        SyntaxError,
        subprocess.TimeoutExpired,
    ) as error:
        print(f"mbot: {error}", file=sys.stderr)
        return 1

    return 0
