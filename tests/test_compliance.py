from pathlib import Path

import pytest

from netcfg.compliance import PolicyError, check, load_policy

ROOT = Path(__file__).parents[1]
POLICY = {rule.id: rule for rule in load_policy(ROOT / "policies/baseline.yml")}

# rule id -> (configuration that passes, configuration that fails)
CASES = {
    "SSH-01": ("management ssh\n   idle-timeout 10", "management ssh\n   idle-timeout 0"),
    "TELNET-01": ("management telnet\n   shutdown", "management telnet\n   no shutdown"),
    "API-01": (
        "management api http-commands\n   no shutdown",
        "management api http-commands\n   protocol http\n   no shutdown",
    ),
    "SNMP-01": ("snmp-server community abc ro", "snmp-server community abc view all rw"),
    "SNMP-02": ("snmp-server community abc ro", "snmp-server community public ro"),
    "NTP-01": ("ntp server 192.0.2.10 prefer", "ntp server 192.0.2.100"),
    "LOG-01": ("logging host 192.0.2.20", "logging console informational"),
    "AAA-01": ("aaa authorization exec default local", "no aaa root"),
    "PWD-01": (
        "username a privilege 15 secret sha512 x",
        "username a privilege 15 role network-admin nopassword",
    ),
    "PWD-02": ("username a secret sha512 x", "username a privilege 1 secret 5 x"),
}


def write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "policy.yml"
    path.write_text(text, encoding="utf-8")
    return path


def test_every_rule_in_the_policy_has_a_case():
    assert CASES.keys() == POLICY.keys()


@pytest.mark.parametrize("rule_id", CASES)
def test_rule_passes_and_fails(rule_id):
    good, bad = CASES[rule_id]
    assert check(good, [POLICY[rule_id]]) == []
    assert [v.rule.id for v in check(bad, [POLICY[rule_id]])] == [rule_id]


@pytest.mark.parametrize(
    ("rule_id", "line"),
    [
        ("AAA-01", "aaa authorization exec default none"),
        ("AAA-01", "aaa authorization exec default group tacacs+ none"),
        ("PWD-01", "aaa root nopassword"),
        ("PWD-02", "aaa root secret 5 x"),
        ("PWD-02", "enable password 5 x"),
        ("PWD-02", "enable password 0 x"),
        ("PWD-02", "enable secret 5 x"),
    ],
)
def test_less_obvious_violations_are_caught(rule_id, line):
    assert check(line, [POLICY[rule_id]])


@pytest.mark.parametrize("line", ["no aaa root", "aaa root secret sha512 x"])
def test_disabled_or_protected_root_account_is_fine(line):
    assert check(line, [POLICY["PWD-01"], POLICY["PWD-02"]]) == []


def test_strongly_hashed_enable_password_is_fine():
    assert check("enable password sha512 x", [POLICY["PWD-02"]]) == []


def test_required_setting_in_a_missing_section_is_a_violation():
    [violation] = check("hostname r1", [POLICY["SSH-01"]])
    assert "section not found" in violation.evidence[0]


def test_setting_in_the_wrong_section_does_not_count():
    config = "management console\n   idle-timeout 10\nmanagement ssh\n   shutdown"
    [violation] = check(config, [POLICY["SSH-01"]])
    assert violation.evidence == ("missing in 'management ssh'",)


def test_comments_do_not_count():
    assert check("! ntp server 192.0.2.10", [POLICY["NTP-01"]])


def test_every_matching_section_must_comply(tmp_path):
    path = write(
        tmp_path,
        "rules: [{id: A, title: t, severity: low, section: 'interface .*', require: '^mtu 9000$'}]",
    )
    config = "interface Ethernet1\n   mtu 9000\ninterface Ethernet2\n   shutdown"
    [violation] = check(config, load_policy(path))
    assert violation.evidence == ("missing in 'interface Ethernet2'",)


def test_evidence_hides_secrets():
    [violation] = check("snmp-server community HIDE rw", [POLICY["SNMP-01"]])
    assert violation.evidence == ("snmp-server community <redacted>",)


def test_most_severe_violations_come_first():
    order = [v.rule.severity for v in check("hostname r1", list(POLICY.values()))]
    assert order == sorted(order, key=["high", "medium", "low"].index)


RULE = "id: A, title: t, severity: low"


@pytest.mark.parametrize(
    ("text", "message"),
    [
        (f"rules: [{{{RULE}, require: x}}, {{{RULE}, require: x}}]", "more than once"),
        (f"rules: [{{{RULE}}}]", "exactly one"),
        (f"rules: [{{{RULE}, require: x, forbid: y}}]", "exactly one"),
        (f"rules: [{{{RULE}, require: '('}}]", "not a valid pattern"),
        (f"rules: [{{{RULE}, require: x, sektion: y}}]", "unknown key 'sektion'"),
        ("rules: [{id: A, title: t, severity: huge, require: x}]", "severity"),
        ("rules: [{title: t, severity: low, require: x}]", "'id'"),
        ("rules: [text]", "must be a mapping"),
        ("rules: []", "no rules"),
        ("", "no rules"),
        ("rules: [", "not valid YAML"),
    ],
)
def test_bad_policy_is_rejected(tmp_path, text, message):
    with pytest.raises(PolicyError, match=message):
        load_policy(write(tmp_path, text))


def test_missing_policy_is_rejected(tmp_path):
    with pytest.raises(PolicyError, match="cannot read"):
        load_policy(tmp_path / "nope.yml")
