from pathlib import Path

import pytest

from netcfg.inventory import Device, InventoryError, load_inventory

ROOT = Path(__file__).parents[1]


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "hosts.yml"
    path.write_text(text, encoding="utf-8")
    return path


def test_project_inventory_loads():
    assert load_inventory(ROOT / "inventory/hosts.yml")


def test_sample_inventory_loads():
    assert load_inventory(ROOT / "samples/inventory.yml") == [
        Device("core1", "172.20.20.11", "arista_eos"),
        Device("edge1", "172.20.20.12", "arista_eos"),
    ]


def test_child_group_beats_parent_and_host_beats_group(tmp_path):
    path = write(
        tmp_path,
        """
all:
  vars: {netmiko_device_type: from_all}
  children:
    site:
      vars: {netmiko_device_type: from_site}
      hosts:
        a: {ansible_host: 192.0.2.1}
        b: {ansible_host: 192.0.2.2, netmiko_device_type: from_host}
""",
    )
    assert [d.device_type for d in load_inventory(path)] == ["from_site", "from_host"]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("all: {hosts: {../evil: {ansible_host: x}}}", "unsupported host name"),
        ("all: {hosts: {a: {ansible_host: 192.0.2.1}}}", "netmiko_device_type"),
        ("all: {hosts: {a: {ansible_host: '{{ ip }}'}}}", "Jinja2"),
        ("all: {children: {x: {}, y: {children: {x: {}}}}}", "more than once"),
        ("all: {hosts: [a, b]}", "must be a mapping"),
        ("all: [", "not valid YAML"),
        ("", "no hosts found"),
    ],
)
def test_bad_inventory_is_rejected(tmp_path, text, message):
    with pytest.raises(InventoryError, match=message):
        load_inventory(write(tmp_path, text))
