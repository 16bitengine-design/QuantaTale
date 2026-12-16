"""Hard stop on anything that uploads or posts. Reads ``documentaries/publishing-lock.json``."""

from __future__ import annotations

import json
from pathlib import Path

LOCK_PATH = Path(__file__).resolve().parents[2] / "documentaries" / "publishing-lock.json"


class PublishingLockedError(RuntimeError):
    pass


def is_locked(path: str | Path | None = None) -> bool:
    """Locked unless the file exists, parses, and says ``locked: false``. Any doubt means locked."""
    try:
        return json.loads(Path(path or LOCK_PATH).read_text(encoding="utf-8")).get("locked") is not False
    except (OSError, ValueError, AttributeError):
        return True


def assert_unlocked(action: str = "publishing") -> None:
    if is_locked():
        raise PublishingLockedError(f"{action} is locked: nothing is posted until the owner confirms the project runs as required.")
