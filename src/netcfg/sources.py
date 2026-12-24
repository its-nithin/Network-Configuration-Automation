"""Where running configurations come from: live devices over SSH, or files."""

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from netmiko import ConnectHandler
from netmiko.exceptions import NetmikoBaseException
from paramiko.ssh_exception import SSHException

from netcfg.configtext import is_complete
from netcfg.inventory import Device


class SourceError(Exception):
    """A running configuration could not be read."""


class ConfigSource(Protocol):
    def fetch(self, device: Device) -> str: ...


@dataclass(frozen=True)
class FileSource:
    """Read <directory>/<device>.cfg. Used for the offline demo and for tests."""

    directory: Path

    def fetch(self, device: Device) -> str:
        path = self.directory / f"{device.name}.cfg"
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise SourceError(f"cannot read {path}: {exc.strerror}") from exc
        return _checked(text)


@dataclass(frozen=True)
class NetmikoSource:
    """Read the running configuration from a device over SSH."""

    username: str
    password: str = field(repr=False)
    enable_secret: str = field(default="", repr=False)
    verify_host_keys: bool = True

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> "NetmikoSource":
        username, password = env.get("NETCFG_USERNAME"), env.get("NETCFG_PASSWORD")
        if not username or not password:
            raise SourceError("set NETCFG_USERNAME and NETCFG_PASSWORD (see .env.example)")
        return cls(
            username=username,
            password=password,
            enable_secret=env.get("NETCFG_ENABLE_SECRET", ""),
            verify_host_keys=env.get("NETCFG_INSECURE_HOST_KEYS", "").lower() != "true",
        )

    def fetch(self, device: Device) -> str:
        try:
            with ConnectHandler(
                device_type=device.device_type,
                host=device.host,
                username=self.username,
                password=self.password,
                secret=self.enable_secret,
                # Netmiko accepts unknown host keys by default, which would hand the
                # password to anyone able to impersonate the device.
                ssh_strict=self.verify_host_keys,
                system_host_keys=self.verify_host_keys,
            ) as connection:
                connection.enable()
                text = connection.send_command("show running-config", read_timeout=60)
        except (NetmikoBaseException, SSHException, OSError, ValueError) as exc:
            raise SourceError(_reason(exc)) from exc
        return _checked(str(text))


def _reason(exc: Exception) -> str:
    """Shorten Netmiko's long messages without losing the cause.

    Some start with a heading such as "A paramiko SSHException occurred during
    connection creation:" and give the actual cause on a later line.
    """
    lines = [line.strip() for line in str(exc).splitlines() if line.strip()]
    if not lines:
        return type(exc).__name__
    return " ".join(lines[:2]) if lines[0].endswith(":") else lines[0]


def _checked(text: str) -> str:
    if not is_complete(text):
        raise SourceError("running configuration is empty or cut off (no final 'end')")
    return text
