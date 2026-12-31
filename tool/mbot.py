"""Manage CyberPi user slots over BLE raw REPL."""

import asyncio
import os
import secrets
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

import typer
from bleak.exc import BleakError
from rich.progress import Progress

from . import ble_proto as ble
from . import program_compat as compat
from . import program_slots as slots
from . import upload_snapshot as snapshot


async def scan_devices(address):
    found = await ble.BleakScanner.discover(timeout=8, return_adv=True)
    matches = []
    for device, adv in found.values():
        name = ble.advertisement_name(device, adv)
        if name.startswith("Makeblock_") and (
            not address or device.address.casefold() == address.casefold()
        ):
            matches.append((name, device.address))
    return matches


async def discover(address):
    matches = await scan_devices(address)
    if not matches:
        raise ValueError(
            "No matching robot. Check power, Bluetooth and other BLE connections."
        )
    if len(matches) != 1:
        raise ValueError(
            f"Found {len(matches)} matching robots. Use --device with an exact identifier from mbot scan"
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


app = typer.Typer(
    no_args_is_help=True, add_completion=False, pretty_exceptions_enable=False
)
Slot = Annotated[int, typer.Argument(min=1, max=8)]
SlotOption = Annotated[int | None, typer.Option("--slot", min=1, max=8)]


@app.callback()
def root(
    ctx: typer.Context,
    device: str | None = typer.Option(
        None, envvar="MBOT_BLE_ADDRESS", help="Exact identifier from mbot scan"
    ),
):
    """Manage CyberPi user slots over Bluetooth."""
    ctx.obj = device


@app.command()
def scan():
    """List nearby Makeblock robots."""
    matches = asyncio.run(scan_devices(None))
    for name, address in matches:
        print(name, address)
    if not matches:
        print("No Makeblock robots found. Check power and close other BLE apps.")


@app.command()
def status(ctx: typer.Context):
    """Show firmware, batteries, runtime mode and configured program."""
    device = identify(ctx.obj)
    for field in (
        "shield",
        "battery",
        "extra_battery",
        "mode",
        "run_script_type",
        "run_script_idx",
    ):
        print(field, device[field])


def connect(ctx):
    device = identify(ctx.obj)
    print(
        "Raw REPL may affect startup. Power-cycle disconnected before standalone use.",
        flush=True,
    )
    return device


@app.command()
def ls(ctx: typer.Context):
    """List slot sizes and uploaded project files."""
    connect(ctx)
    files = snapshot.inventory()
    for name in sorted(
        snapshot.SLOTS
        | {n for n in files if n.startswith("_xx_") and n.endswith(".py")}
    ):
        print(name, f"{files[name]} bytes" if name in files else "missing")


@app.command(hidden=True)
def programs(ctx: typer.Context, action: str):
    if action != "list":
        raise typer.BadParameter("Expected list")
    ls(ctx)


@app.command()
def backup(ctx: typer.Context, output: Annotated[Path, typer.Option()]):
    """Save a verified flash backup in a new directory."""
    if output.exists():
        raise ValueError("Backup output must be a new directory")
    slots.backup(output, connect(ctx))
    print("Verified backup", output)


@app.command()
def download(
    ctx: typer.Context,
    slot: Slot,
    output: Annotated[Path | None, typer.Option("--output", "-o")] = None,
):
    """Save a slot locally, defaulting to mainN.py."""
    remote = slots.slot_path(slot)
    output = output or Path(remote).relative_to("/flash")
    if output.exists():
        raise ValueError(f"{output} already exists. Choose another --output")
    connect(ctx)
    data = snapshot.read_raw(f"with open({remote!r}, 'rb') as f:\n    data = f.read()")
    with output.open("xb") as file:
        file.write(data)
    print(f"Saved {len(data)} bytes to {output}")


@app.command()
def clear(
    ctx: typer.Context, slot: Slot, yes: bool = typer.Option(False, "--yes", "-y")
):
    """Empty a slot after confirmation and verify the result."""
    connect(ctx)
    if not yes:
        typer.confirm(f"Erase Program {slot} without a backup?", abort=True)
    slots.replace(slot, None, b"", overwrite=True)
    print(f"Program {slot} verified empty")


@app.command()
def run(ctx: typer.Context, slot: Slot):
    """Experimentally execute a trusted short script via raw REPL."""
    path = slots.slot_path(slot)
    connect(ctx)
    token = secrets.token_hex(8)
    print(
        "Executing once. If disconnected or timed out the program may still be running.",
        flush=True,
    )
    snapshot.run(
        "repl_run",
        f"""with open({path!r}, 'r') as f:
    _mbot_code = f.read()
_mbot_result = 'empty'
if _mbot_code:
    _mbot_result = 'failed'
    try:
        exec(_mbot_code, {{'__name__': '__main__'}})
        _mbot_result = 'returned'
    finally:
        cyberpi.mbot2.EM_stop('all')
        cyberpi.mbot2.motor_stop('all')
_mbot_run_token = '{token}'""",
    )
    received, result = snapshot.live(["_mbot_run_token", "_mbot_result"])
    if received != token:
        raise RuntimeError("Execution unconfirmed")
    if result != "returned":
        raise RuntimeError(f"Program {slot} {result}")
    print(f"Program {slot} returned. Background work may continue.")


@app.command()
def stop(ctx: typer.Context):
    """Request motor and script stops. Power off if motion persists."""
    name, address = asyncio.run(discover(ctx.obj))
    os.environ.update(MBOT_BLE_NAME=name, MBOT_BLE_ADDRESS=address)
    print("Requesting stops. Power off if motion persists.", flush=True)
    snapshot.live(
        [
            "cyberpi.mbot2.EM_stop('all')",
            "cyberpi.mbot2.motor_stop('all')",
            "cyberpi.stop_all()",
        ]
    )
    print("Stop requests acknowledged. Check the robot.")


def target(slot, option):
    if (slot is None) == (option is None):
        raise typer.BadParameter("Supply one slot, either positional or --slot")
    return slot if slot is not None else option


@app.command()
def upload(
    ctx: typer.Context,
    path: Path,
    slot: Annotated[int | None, typer.Argument(min=1, max=8)] = None,
    slot_option: SlotOption = None,
    overwrite: bool = False,
    backup: bool = False,
    dry_run: bool = False,
):
    """Upload a .py file and verify its contents."""
    slot = target(slot, slot_option)
    data = slots.source(path)
    compat.check(data, str(path))
    print(f"{len(data)} source bytes → {slots.slot_path(slot)}")
    if dry_run:
        print(
            f"Offline dry run. Firmware (requires {slots.FIRMWARE}), occupancy and capacity unchecked. No transfer or launch."
        )
        return
    deploy(connect(ctx), slot, data, overwrite, backup)


@app.command()
def restore(
    ctx: typer.Context,
    path: Path,
    slot: Annotated[int | None, typer.Argument(min=1, max=8)] = None,
    slot_option: SlotOption = None,
    overwrite: bool = False,
):
    """Restore one slot from a verified device backup."""
    slot = target(slot, slot_option)
    destination = slots.slot_path(slot)
    device = connect(ctx)
    data = slots.load_backup(path, device, destination)
    if data is None:
        raise ValueError("Original file absent. Deletion unsupported")
    deploy(device, slot, data, overwrite, True)


def deploy(device, slot, data, overwrite, backup):
    destination = slots.slot_path(slot)
    if slot != 2:
        print("Menu mapping inferred from filenames. Only Program 2 has been tested.")
    if len(data) > slots.MAX_SOURCE:
        raise ValueError("Program exceeds transfer limit")
    original = None
    if not backup:
        print("Skipping recovery backup. Checking target slot only.", flush=True)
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
        slots.check_replacement(original, overwrite)
    with Progress(disable=not sys.stderr.isatty(), transient=True) as progress:
        task = progress.add_task("Staging bytes", total=len(data))
        slots.replace(
            slot,
            original,
            data,
            overwrite=overwrite,
            advance=lambda count: progress.advance(task, count),
        )
    print(
        f"Transfer complete. Read-back verified ({len(data)} bytes). BLE disconnected."
    )
    print(
        f"Selection and launch untested. Power-cycle, then select and run Program {slot} in CyberOS."
    )


def main(argv=None):
    try:
        app(args=argv, prog_name="mbot")
    except SystemExit as error:
        return error.code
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
