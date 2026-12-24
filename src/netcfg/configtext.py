"""Clean, compare and redact configuration text."""

import difflib
import re

# Lines that change on every read without the configuration changing.
_VOLATILE = re.compile(
    r"""^(
        !\ Command:.*                                  # EOS header
      | !\ Time:.*
      | Building\ configuration\.\.\.                  # IOS header
      | Current\ configuration\ :.*
      | !\ Last\ configuration\ change\ at.*
      | !\ NVRAM\ config\ last\ updated\ at.*
      | ntp\ clock-period\ .*
    )$""",
    re.VERBOSE,
)

# Everything after one of these words is hidden. Hiding the whole rest of the line
# is deliberate: vendors put a type number or algorithm before the actual secret.
_SENSITIVE = re.compile(
    r"\b(secret|password|passphrase|snmp-server community|snmp-server (?:vrf \S+ )?host \S+"
    r"|key-string|key(?! chain)|auth|priv|authentication text)\s+.*"
)
# CloudVision agent options, for example -cvauth=key,SECRET
_SENSITIVE_OPTION = re.compile(r"(auth=key,)\S+")


def normalize(text: str) -> list[str]:
    lines = (line.rstrip() for line in text.splitlines())
    return [line for line in lines if line and not _VOLATILE.match(line)]


def is_complete(text: str) -> bool:
    """EOS and IOS finish a full running-config with 'end'; a cut-off read does not."""
    lines = normalize(text)
    return bool(lines) and lines[-1] == "end"


def redact(line: str) -> str:
    return _SENSITIVE_OPTION.sub(r"\1<redacted>", _SENSITIVE.sub(r"\1 <redacted>", line))


def diff_configs(baseline: str, running: str, name: str) -> list[str]:
    """Return a redacted unified diff, or an empty list when there is no drift.

    Redaction happens after the comparison, so a changed secret still shows up as drift.
    """
    diff = difflib.unified_diff(
        normalize(baseline),
        normalize(running),
        fromfile=f"baseline/{name}",
        tofile=f"running/{name}",
        lineterm="",
    )
    return [redact(line) for line in diff]


def erased_settings(diff: str, candidate: str) -> list[str]:
    """List removed settings of a kind the candidate does not have at all, redacted.

    A deployment replaces everything, so whatever the template does not cover is lost. Replacing
    or dropping one of several NTP servers is an ordinary change. Losing the only VLAN is not.
    Only unindented lines count: a setting lost inside an interface that stays is not found.
    """
    kept = {_kind(line) for line in normalize(candidate)}
    removed = [line[1:] for line in diff.splitlines() if re.match(r"-[^-!\s]", line)]
    return [redact(line) for line in removed if _kind(line) not in kept]


def _kind(line: str) -> tuple[str, ...]:
    """The first two words, so "ntp server" or "vlan 77". "no" does not count."""
    return tuple(line.removeprefix("no ").split()[:2])
