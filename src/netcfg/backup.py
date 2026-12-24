"""Store configuration backups on disk."""

from datetime import UTC, datetime
from pathlib import Path

from netcfg.files import write_private


def save_backup(root: Path, device_name: str, text: str, now: datetime | None = None) -> Path:
    """Write a new timestamped file, never replacing an earlier backup."""
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%S.%fZ")
    path = root / device_name / f"{stamp}.cfg"
    write_private(path, "\n".join(text.splitlines()) + "\n")
    return path
