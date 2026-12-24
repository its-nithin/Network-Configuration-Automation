"""Store configuration backups on disk."""

import os
from datetime import UTC, datetime
from pathlib import Path


def save_backup(root: Path, device_name: str, text: str, now: datetime | None = None) -> Path:
    """Write a new timestamped file, never replacing an earlier backup."""
    stamp = (now or datetime.now(UTC)).strftime("%Y%m%dT%H%M%S.%fZ")
    directory = root / device_name
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / f"{stamp}.cfg"
    # Owner-only on Linux. On Windows the file inherits the folder's permissions.
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as file:
        file.write("\n".join(text.splitlines()) + "\n")
    return path
