import pytest
from netmiko.exceptions import NetmikoAuthenticationException, NetmikoTimeoutException

from netcfg import sources
from netcfg.inventory import Device
from netcfg.sources import NetmikoSource, SourceError

DEVICE = Device("r1", "192.0.2.1", "arista_eos")
ENV = {"NETCFG_USERNAME": "user", "NETCFG_PASSWORD": "fake-password"}


class FakeConnection:
    def __init__(self, output):
        self.output = output
        self.enabled = False

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def enable(self):
        self.enabled = True

    def send_command(self, command, read_timeout):
        assert self.enabled and command == "show running-config"
        return self.output


def use(monkeypatch, output):
    calls = []

    def connect(**kwargs):
        calls.append(kwargs)
        if isinstance(output, Exception):
            raise output
        return FakeConnection(output)

    monkeypatch.setattr(sources, "ConnectHandler", connect)
    return calls


def test_reads_config_and_checks_host_keys_by_default(monkeypatch):
    calls = use(monkeypatch, "hostname r1\nend")
    assert NetmikoSource.from_env(ENV).fetch(DEVICE) == "hostname r1\nend"
    assert calls[0]["ssh_strict"] is True
    assert calls[0]["system_host_keys"] is True


def test_host_key_checks_need_an_explicit_opt_out(monkeypatch):
    calls = use(monkeypatch, "hostname r1\nend")
    NetmikoSource.from_env({**ENV, "NETCFG_INSECURE_HOST_KEYS": "true"}).fetch(DEVICE)
    assert calls[0]["ssh_strict"] is False


@pytest.mark.parametrize(
    "output",
    [
        "hostname r1",
        NetmikoTimeoutException("timed out"),
        NetmikoAuthenticationException("denied"),
        OSError("unreachable"),
    ],
)
def test_failures_become_source_errors(monkeypatch, output):
    use(monkeypatch, output)
    with pytest.raises(SourceError):
        NetmikoSource.from_env(ENV).fetch(DEVICE)


def test_the_real_cause_of_a_connection_failure_is_kept(monkeypatch):
    message = "\nA paramiko SSHException occurred during connection creation:\n\nUnknown server\n\n"
    use(monkeypatch, NetmikoTimeoutException(message))
    with pytest.raises(SourceError, match="Unknown server"):
        NetmikoSource.from_env(ENV).fetch(DEVICE)


def test_missing_credentials_are_reported():
    with pytest.raises(SourceError, match="NETCFG_USERNAME"):
        NetmikoSource.from_env({})


def test_password_is_not_in_repr():
    assert "fake-password" not in repr(NetmikoSource.from_env(ENV))
