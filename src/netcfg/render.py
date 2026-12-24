"""Generate full device configurations from data files and Jinja2 templates."""

import ipaddress
import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml
from jinja2 import (
    Environment,
    FileSystemLoader,
    StrictUndefined,
    TemplateError,
    TemplateNotFound,
    TemplateSyntaxError,
    Undefined,
    meta,
)

from netcfg.inventory import Device

_SHA512_HASH = re.compile(r"\$6\$[./A-Za-z0-9]{1,16}\$[./A-Za-z0-9]{86}")


class RenderError(Exception):
    """A configuration could not be generated."""


def render(
    device: Device,
    devices_dir: Path,
    templates_dir: Path,
    *,
    env: Mapping[str, str] = os.environ,
    preview: bool = False,
) -> str:
    """Return the full configuration. A preview needs no secrets and contains none."""
    own_path = devices_dir / f"{device.name}.yml"
    own = _load(own_path)
    values = _load(devices_dir / "common.yml") | own
    for key, value in {"hostname": device.name, "management_ip": _address(device)}.items():
        if key in values:
            raise RenderError(f"'{key}' comes from the inventory, remove it from {devices_dir}")
        values[key] = value

    def secret(name: str) -> str:
        return "<redacted>" if preview else _secret_hash(name, env)

    environment = Environment(
        loader=FileSystemLoader(templates_dir),
        undefined=StrictUndefined,
        finalize=_single_line,
        trim_blocks=True,
        lstrip_blocks=True,
        autoescape=False,  # noqa: S701 - the output is device configuration, not HTML
    )
    environment.filters["each"] = _list
    template_name = f"{device.device_type}.j2"
    try:
        source, _, _ = environment.loader.get_source(environment, template_name)
        used = meta.find_undeclared_variables(environment.parse(source))
        if unused := sorted(own.keys() - used):
            # Usually a misspelled override, which would otherwise be ignored.
            raise RenderError(f"{own_path}: {template_name} does not use '{unused[0]}'")
        text = environment.from_string(source).render(values, secret=secret)
    except TemplateNotFound as exc:
        raise RenderError(f"template not found: {templates_dir / str(exc)}") from exc
    except TemplateSyntaxError as exc:
        raise RenderError(f"{template_name} line {exc.lineno}: {exc.message}") from exc
    except TemplateError as exc:
        raise RenderError(f"{template_name}: {exc}") from exc
    return text.rstrip("\n") + "\n"


def _single_line(value: Any) -> Any:
    """Check every value on its way into the template."""
    if value is None or value == "":
        raise RenderError("a value used by the template is empty")
    # A line break would let one value add whole configuration lines of its own.
    if isinstance(value, str) and value.splitlines() != [value]:
        raise RenderError("a value used by the template contains a line break")
    return value


def _list(value: Any) -> list[Any]:
    """Template filter for loops. Looping over plain text would yield single letters."""
    if isinstance(value, Undefined):
        str(value)  # StrictUndefined raises its own message, naming the variable
    if not isinstance(value, list):
        raise RenderError(f"expected a list, got: {value!r}")
    return value


def _secret_hash(name: str, env: Mapping[str, str]) -> str:
    value = env.get(name)
    if not value:
        raise RenderError(f"{name} is not set (see .env.example)")
    # Do not include the value in the message: it may be the plain password.
    if not _SHA512_HASH.fullmatch(value):
        raise RenderError(
            f"{name} is not a SHA-512 hash. In .env, put it in single quotes, "
            "because $ is special there"
        )
    return value


def _address(device: Device) -> str:
    try:
        return str(ipaddress.ip_address(device.host))
    except ValueError as exc:
        raise RenderError(f"ansible_host '{device.host}' is not an IP address") from exc


def _load(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise RenderError(f"cannot read {path}: {exc.strerror}") from exc
    except yaml.YAMLError as exc:
        raise RenderError(f"{path} is not valid YAML: {exc}") from exc
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise RenderError(f"{path} must be a mapping")
    return data
