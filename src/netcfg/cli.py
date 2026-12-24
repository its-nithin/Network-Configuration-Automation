"""Command line interface.

Exit codes: 0 success, 1 at least one device failed, 2 wrong usage,
3 drift, rule violations or erased settings found.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from netcfg.backup import save_backup
from netcfg.compliance import PolicyError, Rule, Violation, check, load_policy
from netcfg.configtext import diff_configs, erased_settings, redact
from netcfg.files import write_private
from netcfg.inventory import Device, InventoryError, load_inventory
from netcfg.render import RenderError, render
from netcfg.sources import ConfigSource, FileSource, NetmikoSource, SourceError

OK, FAILED, FINDINGS = 0, 1, 3


def main(argv: Sequence[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command == "approve" and not args.device:
        parser.error("name the devices to approve with --device")
    if args.command == "redact":
        for line in sys.stdin:
            print(redact(line.rstrip("\n")))
        return OK
    if args.command == "erased":
        return _erased(args.candidate)
    try:
        devices = _select(load_inventory(args.inventory), args.device)
        if args.command == "inventory":
            for device in devices:
                print(f"{device.name}\t{device.host}\t{device.device_type}")
            return OK
        if args.command == "render":
            return _render(devices, args)
        rules = load_policy(args.policy) if args.command == "compliance" else []
        source = FileSource(args.running_dir) if args.running_dir else NetmikoSource.from_env()
    except (InventoryError, PolicyError, SourceError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return FAILED
    if args.command == "backup":
        return _backup(devices, source, args.backup_dir)
    if args.command == "approve":
        return _approve(devices, source, args.baseline_dir)
    if args.command == "compliance":
        return _compliance(devices, source, rules, as_json=args.format == "json")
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


def _approve(devices: list[Device], source: ConfigSource, baseline_dir: Path) -> int:
    status = OK
    for device in devices:
        path = baseline_dir / f"{device.name}.cfg"
        try:
            write_private(path, source.fetch(device), replace=True)
        except (SourceError, OSError) as exc:
            print(f"{device.name}: FAILED: {exc}", file=sys.stderr)
            status = FAILED
        else:
            print(f"{device.name}: approved as {path}")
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
    return FAILED if failed else FINDINGS if drifted else OK


def _erased(candidate: Path) -> int:
    try:
        erased = erased_settings(sys.stdin.read(), candidate.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"error: cannot compare with {candidate}: {exc}", file=sys.stderr)
        return FAILED
    for line in erased:
        print(line)
    return FINDINGS if erased else OK


def _compliance(
    devices: list[Device], source: ConfigSource, rules: list[Rule], *, as_json: bool
) -> int:
    failed = violated = False
    report = []
    for device in devices:
        try:
            violations = check(source.fetch(device), rules)
        except SourceError as exc:
            print(f"{device.name}: FAILED: {exc}", file=sys.stderr)
            report.append({"device": device.name, "status": "error", "error": str(exc)})
            failed = True
            continue
        violated = violated or bool(violations)
        report.append(
            {
                "device": device.name,
                "status": "non_compliant" if violations else "compliant",
                "rules_checked": len(rules),
                "violations": [
                    {
                        "id": violation.rule.id,
                        "title": violation.rule.title,
                        "severity": violation.rule.severity,
                        "evidence": list(violation.evidence),
                    }
                    for violation in violations
                ],
            }
        )
        if not as_json:
            _print_violations(device.name, violations, len(rules))
    if as_json:
        print(json.dumps({"devices": report}, indent=2))
    return FAILED if failed else FINDINGS if violated else OK


def _print_violations(name: str, violations: list[Violation], total: int) -> None:
    if not violations:
        print(f"{name}: compliant ({total} rules checked)")
        return
    print(f"{name}: {len(violations)} of {total} rules failed")
    for violation in violations:
        rule = violation.rule
        print(f"  {rule.severity.upper():<6}  {rule.id}  {rule.title}")
        for line in violation.evidence:
            print(f"          {line}")


def _render(devices: list[Device], args: argparse.Namespace) -> int:
    configs: dict[str, str] = {}
    for device in devices:
        try:
            configs[device.name] = render(
                device, args.devices_dir, args.templates_dir, preview=args.preview
            )
        except RenderError as exc:
            print(f"{device.name}: FAILED: {exc}", file=sys.stderr)
    if len(configs) < len(devices):
        # A half-updated output folder could later be deployed by mistake.
        print("nothing was written", file=sys.stderr)
        return FAILED
    for name, text in configs.items():
        if args.preview:
            print(text)
            continue
        path = args.output_dir / f"{name}.cfg"
        try:
            write_private(path, text, replace=True)
        except OSError as exc:
            print(f"{name}: FAILED: {exc}", file=sys.stderr)
            return FAILED
        print(f"{name}: wrote {path}")
    return OK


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
    approve = commands.add_parser(
        "approve", parents=[common, reader], help="make the running config the new baseline"
    )
    approve.add_argument("--baseline-dir", type=Path, default=Path("baselines"))
    commands.add_parser("redact", help="hide secrets in text from standard input")
    erased = commands.add_parser(
        "erased", help="list settings a deployment would erase, given its diff on standard input"
    )
    erased.add_argument("--candidate", type=Path, required=True)
    compliance = commands.add_parser(
        "compliance", parents=[common, reader], help="check against security rules"
    )
    compliance.add_argument("--policy", type=Path, default=Path("policies/baseline.yml"))
    compliance.add_argument("--format", choices=["text", "json"], default="text")
    generate = commands.add_parser(
        "render", parents=[common], help="generate configurations from devices/ and templates/"
    )
    generate.add_argument("--devices-dir", type=Path, default=Path("devices"))
    generate.add_argument("--templates-dir", type=Path, default=Path("templates"))
    generate.add_argument("--output-dir", type=Path, default=Path("rendered"))
    generate.add_argument(
        "--preview", action="store_true", help="print without secrets, write nothing"
    )
    return parser
