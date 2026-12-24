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
    r"\b(secret|password|passphrase|snmp-server community|snmp-server host \S+"
    r"|key-string|key(?! chain)|auth|priv)\s+.*"
)


def normalize(text: str) -> list[str]:
    lines = (line.rstrip() for line in text.splitlines())
    return [line for line in lines if line and not _VOLATILE.match(line)]


def is_complete(text: str) -> bool:
    """EOS and IOS finish a full running-config with 'end'; a cut-off read does not."""
    lines = normalize(text)
    return bool(lines) and lines[-1] == "end"


def redact(line: str) -> str:
    return _SENSITIVE.sub(r"\1 <redacted>", line)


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
