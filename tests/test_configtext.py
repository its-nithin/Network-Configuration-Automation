import pytest

from netcfg.configtext import diff_configs, is_complete, redact

BASE = "hostname r1\nntp server 192.0.2.10\nend\n"


def test_timestamps_line_endings_and_trailing_spaces_are_not_drift():
    running = (
        "! Time: Thu Dec 24 09:00:00 2026\r\nhostname r1  \r\nntp server 192.0.2.10\r\nend\r\n"
    )
    assert diff_configs(BASE, running, "r1") == []


def test_changed_line_is_drift():
    diff = diff_configs(BASE, BASE.replace("192.0.2.10", "203.0.113.9"), "r1")
    assert "-ntp server 192.0.2.10" in diff
    assert "+ntp server 203.0.113.9" in diff


def test_changed_secret_is_reported_without_being_shown():
    diff = diff_configs("enable secret sha512 OLD\nend", "enable secret sha512 NEW\nend", "r1")
    assert "-enable secret <redacted>" in diff
    assert "+enable secret <redacted>" in diff
    assert "OLD" not in "".join(diff) and "NEW" not in "".join(diff)


@pytest.mark.parametrize(
    "line",
    [
        "username a privilege 15 secret 9 HIDE",
        "enable password HIDE",
        "snmp-server community HIDE rw",
        "snmp-server host 192.0.2.5 version 2c HIDE",
        "tacacs-server host 192.0.2.1 key 7 HIDE",
        "ntp authentication-key 1 md5 7 HIDE",
        "snmp-server user u g v3 auth sha HIDE priv aes 128 HIDE",
        "   neighbor 192.0.2.1 password 7 HIDE",
        "   key-string 7 HIDE",
    ],
)
def test_secrets_are_redacted(line):
    assert "HIDE" not in redact(line)


@pytest.mark.parametrize("line", ["key chain OSPF", "service password-encryption", "hostname r1"])
def test_ordinary_lines_are_untouched(line):
    assert redact(line) == line


@pytest.mark.parametrize(
    ("text", "expected"), [(BASE, True), ("hostname r1\n", False), ("", False)]
)
def test_is_complete(text, expected):
    assert is_complete(text) is expected
