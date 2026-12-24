"""Write files that contain device secrets."""

import os
from pathlib import Path


def write_private(path: Path, text: str, *, replace: bool = False) -> None:
    """Write with LF line endings, readable only by the owner on a Linux drive.

    Windows drives ignore that limit, also when used from WSL. There the file gets the folder's
    permissions, so docs/LAB.md restricts the project folder instead.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = os.O_TRUNC if replace else os.O_EXCL
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | mode, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as file:
        file.write(text)
