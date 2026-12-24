"""Check configurations against security rules."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from netcfg.configtext import normalize, redact

SEVERITIES = ("high", "medium", "low")
_KEYS = {"id", "title", "severity", "section", "require", "forbid"}


class PolicyError(Exception):
    """The policy file is missing or malformed."""


@dataclass(frozen=True)
class Rule:
    id: str
    title: str
    severity: str
    pattern: re.Pattern[str]
    required: bool  # True: a line must match. False: no line may match.
    section: re.Pattern[str] | None = None


@dataclass(frozen=True)
class Violation:
    rule: Rule
    evidence: tuple[str, ...]  # already redacted


def check(config: str, rules: Sequence[Rule]) -> list[Violation]:
    """Return the broken rules, most severe first."""
    sections = _sections(config)
    violations = [
        Violation(rule, tuple(redact(line) for line in evidence))
        for rule in rules
        if (evidence := _evidence(rule, sections))
    ]
    return sorted(violations, key=lambda v: (SEVERITIES.index(v.rule.severity), v.rule.id))


def _evidence(rule: Rule, sections: list[tuple[str, list[str]]]) -> list[str]:
    """Explain why the rule is broken. An empty list means it is not."""
    if rule.section is None:
        matches = [heading for heading, _ in sections if rule.pattern.search(heading)]
        if rule.required:
            return [] if matches else ["required line not found"]
        return matches

    selected = [(h, lines) for h, lines in sections if rule.section.fullmatch(h)]
    if rule.required:
        if not selected:
            return [f"section not found: {rule.section.pattern}"]
        return [
            f"missing in '{heading}'"
            for heading, lines in selected
            if not any(rule.pattern.search(line) for line in lines)
        ]
    return [
        f"{heading}: {line}"
        for heading, lines in selected
        for line in lines
        if rule.pattern.search(line)
    ]


def _sections(config: str) -> list[tuple[str, list[str]]]:
    """Split into (unindented line, the indented lines below it), without comments."""
    sections: list[tuple[str, list[str]]] = []
    for line in normalize(config):
        text = line.strip()
        if text.startswith("!"):
            continue
        if line[0].isspace() and sections:
            sections[-1][1].append(text)
        else:
            sections.append((text, []))
    return sections


def load_policy(path: Path) -> list[Rule]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise PolicyError(f"cannot read policy {path}: {exc.strerror}") from exc
    except yaml.YAMLError as exc:
        raise PolicyError(f"{path} is not valid YAML: {exc}") from exc

    entries = data.get("rules") if isinstance(data, dict) else None
    if not isinstance(entries, list) or not entries:
        raise PolicyError(f"no rules found in {path}")
    rules: list[Rule] = []
    for number, entry in enumerate(entries, start=1):
        rule = _rule(entry, f"rule {number}")
        if any(rule.id == other.id for other in rules):
            raise PolicyError(f"rule '{rule.id}' is defined more than once")
        rules.append(rule)
    return rules


def _rule(entry: Any, where: str) -> Rule:
    if not isinstance(entry, dict):
        raise PolicyError(f"{where} must be a mapping")
    # A misspelled key would otherwise quietly weaken a rule.
    for key in entry:
        if key not in _KEYS:
            raise PolicyError(f"{where}: unknown key '{key}'")
    for key, value in entry.items():
        if not isinstance(value, str) or not value:
            raise PolicyError(f"{where}: '{key}' must be text")
    for key in ("id", "title", "severity"):
        if key not in entry:
            raise PolicyError(f"{where}: '{key}' is missing")
    where = f"rule '{entry['id']}'"
    if entry["severity"] not in SEVERITIES:
        raise PolicyError(f"{where}: severity must be one of {', '.join(SEVERITIES)}")
    if ("require" in entry) == ("forbid" in entry):
        raise PolicyError(f"{where}: use exactly one of 'require' and 'forbid'")
    required = "require" in entry
    return Rule(
        id=entry["id"],
        title=entry["title"],
        severity=entry["severity"],
        pattern=_pattern(entry["require" if required else "forbid"], where),
        required=required,
        section=_pattern(entry["section"], where) if "section" in entry else None,
    )


def _pattern(text: str, where: str) -> re.Pattern[str]:
    try:
        return re.compile(text)
    except re.error as exc:
        raise PolicyError(f"{where}: '{text}' is not a valid pattern: {exc}") from exc
