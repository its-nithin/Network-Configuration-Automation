"""Command line interface.

Exit codes: 0 success, 1 at least one device failed, 2 wrong usage, 3 drift found.
"""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from netcfg.backup import save_backup
from netcfg.configtext import diff_configs
from netcfg.inventory import Device, InventoryError, load_inventory
from netcfg.sources import ConfigSource, FileSource, NetmikoSource, SourceError

OK, FAILED, DRIFT = 0, 1, 3


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        devices = _select(load_inventory(args.inventory), args.device)
        if args.command == "inventory":
            for device in devices:
                print(f"{device.name}\t{device.host}\t{device.device_type}")
            return OK
        source = FileSource(args.running_dir) if args.running_dir else NetmikoSource.from_env()
    except (InventoryError, SourceError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return FAILED
    if args.command == "backup":
        return _backup(devices, source, args.backup_dir)
    return _drift(devices, source, args.baseline_dir)


def entrypoint() -> None:
    sys.exit(main())


def _backup(devices: list[Device], source: ConfigSource, backup_dir: Path) -> int:
    status = OK
    for device in devices:
        try:
            path = save_backup(backup_dir, device.name, source.fetch(device))
        except (SourceError, OSError) as exc:
            print(f"{device.name}: FAILED: {exc}", file=sys.stderr)
            status = FAILED
        else:
            print(f"{device.name}: saved {path}")
    return status


def _drift(devices: list[Device], source: ConfigSource, baseline_dir: Path) -> int:
    failed = drifted = False
    for device in devices:
        try:
            baseline = (baseline_dir / f"{device.name}.cfg").read_text(encoding="utf-8")
            diff = diff_configs(baseline, source.fetch(device), device.name)
        except (SourceError, OSError) as exc:
            print(f"{device.name}: FAILED: {exc}", file=sys.stderr)
            failed = True
            continue
        print(f"{device.name}: {'DRIFT' if diff else 'in sync'}")
        if diff:
            drifted = True
            print("\n".join(diff))
    # A device that could not be checked matters more than drift found elsewhere.
    return FAILED if failed else DRIFT if drifted else OK


def _select(devices: list[Device], names: list[str] | None) -> list[Device]:
    if not names:
        return devices
    unknown = set(names) - {device.name for device in devices}
    if unknown:
        raise InventoryError(f"not in inventory: {', '.join(sorted(unknown))}")
    return [device for device in devices if device.name in names]


def _parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--inventory", type=Path, default=Path("inventory/hosts.yml"))
    common.add_argument("--device", action="append", help="limit to this device (repeatable)")

    reader = argparse.ArgumentParser(add_help=False)
    reader.add_argument(
        "--running-dir", type=Path, help="read <device>.cfg files from here instead of using SSH"
    )

    parser = argparse.ArgumentParser(prog="netcfg", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("inventory", parents=[common], help="list devices")
    backup = commands.add_parser("backup", parents=[common, reader], help="save running configs")
    backup.add_argument("--backup-dir", type=Path, default=Path("backups"))
    drift = commands.add_parser("drift", parents=[common, reader], help="compare with baselines")
    drift.add_argument("--baseline-dir", type=Path, default=Path("baselines"))
    return parser
