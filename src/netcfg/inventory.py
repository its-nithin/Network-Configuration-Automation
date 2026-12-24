"""Load devices from the Ansible YAML inventory."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

# Names become file and directory names, so path separators must never get through.
_SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")


class InventoryError(Exception):
    """The inventory is missing, malformed, or uses an unsupported feature."""


@dataclass(frozen=True)
class Device:
    name: str
    host: str
    device_type: str


def load_inventory(path: Path) -> list[Device]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise InventoryError(f"cannot read inventory {path}: {exc.strerror}") from exc
    except yaml.YAMLError as exc:
        raise InventoryError(f"{path} is not valid YAML: {exc}") from exc

    # host -> [(group depth, group name, group vars)], and host -> its own vars
    group_vars: dict[str, list[tuple[int, str, dict[str, Any]]]] = {}
    host_vars: dict[str, dict[str, Any]] = {}
    seen_groups: set[str] = set()

    def walk(group: str, node: Any, parents: list[tuple[int, str, dict[str, Any]]]) -> None:
        if group in seen_groups:
            raise InventoryError(f"group '{group}' is defined more than once")
        seen_groups.add(group)
        node = _mapping(node, f"group '{group}'")
        chain = [*parents, (len(parents), group, _mapping(node.get("vars"), f"vars of '{group}'"))]
        for name, own in _mapping(node.get("hosts"), f"hosts of '{group}'").items():
            if not _SAFE_NAME.fullmatch(str(name)):
                raise InventoryError(f"unsupported host name '{name}'")
            group_vars.setdefault(name, []).extend(chain)
            host_vars.setdefault(name, {}).update(_mapping(own, f"host '{name}'"))
        for child, child_node in _mapping(node.get("children"), f"children of '{group}'").items():
            walk(child, child_node, chain)

    for group, node in _mapping(data, "inventory").items():
        walk(group, node, [])

    devices = []
    for name in sorted(host_vars):
        # Same precedence as Ansible: deeper groups win, then the host itself.
        merged: dict[str, Any] = {}
        for _, _, values in sorted(group_vars[name], key=lambda item: item[:2]):
            merged.update(values)
        merged.update(host_vars[name])
        devices.append(
            Device(
                name=name,
                host=_required(name, merged, "ansible_host"),
                device_type=_required(name, merged, "netmiko_device_type"),
            )
        )
    if not devices:
        raise InventoryError(f"no hosts found in {path}")
    return devices


def _mapping(value: Any, what: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise InventoryError(f"{what} must be a mapping")
    return value


def _required(name: str, values: dict[str, Any], key: str) -> str:
    value = values.get(key)
    if not isinstance(value, str) or not value:
        raise InventoryError(f"host '{name}' needs a text value for '{key}'")
    if "{{" in value:
        raise InventoryError(f"host '{name}': Jinja2 is not supported in '{key}'")
    return value
