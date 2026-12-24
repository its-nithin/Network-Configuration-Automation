import pytest

from netcfg.configtext import diff_configs, erased_settings, is_complete, redact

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
        "   vrrp 1 peer authentication text HIDE",
        "   exec /usr/bin/TerminAttr -cvaddr=192.0.2.9:9910 -cvauth=key,HIDE -taillogs",
        "   exec /usr/bin/TerminAttr -ingestauth=key,HIDE",
        "snmp-server vrf MGMT host 192.0.2.5 version 2c HIDE",
    ],
)
def test_secrets_are_redacted(line):
    assert "HIDE" not in redact(line)


@pytest.mark.parametrize(
    "line",
    [
        "key chain OSPF",
        "service password-encryption",
        "hostname r1",
        "aaa authentication login default local",
        "   exec /usr/bin/TerminAttr -cvauth=token,/tmp/token",
    ],
)
def test_ordinary_lines_are_untouched(line):
    assert redact(line) == line


@pytest.mark.parametrize(
    ("text", "expected"), [(BASE, True), ("hostname r1\n", False), ("", False)]
)
def test_is_complete(text, expected):
    assert is_complete(text) is expected


CANDIDATE = """\
hostname r1
username ann secret x
aaa authorization exec default local
ip routing
logging host 192.0.2.20
interface Ethernet1
end
"""


@pytest.mark.parametrize(
    "line",
    [
        "vlan 77",
        "vrf instance MGMT",
        "router bgp 65001",
        "ip access-list EDGE-IN",
        "ip route 0.0.0.0/0 192.0.2.1",
        "interface Vlan77",
        "no spanning-tree vlan-id 77",
        "username bob privilege 1",
    ],
)
def test_setting_the_candidate_does_not_have_counts_as_erased(line):
    diff = f"--- system:/running-config\n+++ session:/s\n hostname r1\n-{line}\n-   child\n-!\n"
    assert erased_settings(diff, CANDIDATE) == [line]


@pytest.mark.parametrize(
    "diff",
    [
        "",
        "-logging host 192.0.2.21",  # another logging host stays
        "-no ip routing\n+ip routing",
        " interface Ethernet1\n-   description old",
        "+vlan 77",
        "-aaa authorization commands all default local",  # known gap, see README
    ],
)
def test_ordinary_changes_do_not_count_as_erased(diff):
    assert erased_settings(diff, CANDIDATE) == []


def test_erased_settings_hide_secrets():
    assert erased_settings("-enable password sha512 HIDE", CANDIDATE) == [
        "enable password <redacted>"
    ]
