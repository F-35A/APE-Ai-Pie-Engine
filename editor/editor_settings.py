"""Per-project editor preferences (theme, language, window state).

Stored in `<project>/settings/editor.json`, deliberately **not** in
`project.ape`. The approved rule is that `project.ape` holds project-level
configuration only -- things that define the game. Which theme a developer
prefers is not part of the game, and putting it there would mean every
teammate's theme choice showing up as a diff in the project file.

`project.ape`'s `language` remains the project's own setting and is used as
the initial editor language; once a user picks a language in the View menu,
that choice is theirs and lives here.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("ape.editor")

SETTINGS_FILE_NAME = "editor.json"


@dataclass
class EditorSettings:
    """Editor preferences for one project.

    Attributes:
        theme: "light", "gray", or "dark".
        language: Locale code, or None to follow `project.ape`.
    """

    theme: str = "dark"
    language: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {"theme": self.theme, "language": self.language}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "EditorSettings":
        return cls(
            theme=str(data.get("theme", "dark")),
            language=data.get("language"),
        )

    @staticmethod
    def path_for(project_root: Path | str) -> Path:
        """Where settings live for a given project."""
        return Path(project_root) / "settings" / SETTINGS_FILE_NAME

    @classmethod
    def load(cls, project_root: Path | str) -> "EditorSettings":
        """Load settings, returning defaults if absent or unreadable.

        Corrupt preferences must never block the editor from opening --
        the worst case is the user re-picks a theme.
        """
        path = cls.path_for(project_root)
        if not path.is_file():
            return cls()
        try:
            return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Could not read editor settings: %s", exc)
            return cls()

    def save(self, project_root: Path | str) -> Optional[Path]:
        """Write settings, returning the path, or None if it failed.

        Failing to save a preference is not worth interrupting the user
        over, so this reports rather than raises.
        """
        path = self.path_for(project_root)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(self.to_dict(), indent=4, ensure_ascii=False),
                encoding="utf-8",
            )
        except OSError as exc:
            logger.warning("Could not save editor settings: %s", exc)
            return None
        return path
