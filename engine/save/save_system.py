"""SaveSystem: minimal persistent storage for a game built with this engine.

The one genuinely load-bearing gap a complete small game runs into that
none of the existing subsystems cover: "remember the player's best score
between runs." Everything else in the engine (scenes, prefabs, project
config) persists *design-time* data; nothing persisted *player* data.

Deliberately tiny: one JSON dict per project, loaded once, held in memory,
written to disk on `save()`. No slots, no versioning/migration, no
per-object serialization beyond what a script explicitly puts in the dict
itself. That's the honest v1 scope, matching the "extremely minimal but
real" bar every other subsystem in this engine was built to -- a
beginner's first game needs "remember the high score and which level was
unlocked," not a save-slot browser with screenshots and metadata.

File location
--------------
Saved to `<project>/saves/save.json` for a project run from source (the
editor's Play mode), or next to the built executable for a shipped game
(see `_default_save_root`) -- a player's save data must live somewhere
that survives closing the game, which for a frozen build is emphatically
NOT inside the executable's own temporary extraction directory (the same
reasoning `editor/launch.py`'s `_default_project_root` already documents
for the editor's own default project location).
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger("ape.save")

SAVE_FILE_NAME: str = "save.json"


def default_save_directory(project_root: Path | str) -> Path:
    """Where save data lives for a given project.

    Args:
        project_root: The project's own root folder (contains
            `project.ape`). Used directly when running from source.

    A frozen build passes its own executable's directory as
    `project_root` is meaningless (there is no `project.ape` next to a
    shipped `.exe`) -- callers building a player use
    `SaveSystem.for_shipped_game()` instead, which resolves this
    relative to the running executable rather than bundled project data.
    """
    return Path(project_root) / "saves"


class SaveSystem:
    """Loads, holds, and persists one project's save data.

    Attributes:
        data: The current save data. Read and write through this dict
            directly (`save.data["best_score"] = 100`) -- there is no
            typed schema, since the engine cannot know in advance what
            any given game wants to remember.
    """

    def __init__(self, save_directory: Path | str) -> None:
        self.save_directory = Path(save_directory)
        self.data: dict[str, Any] = {}
        self._loaded = False

    @classmethod
    def for_project(cls, project_root: Path | str) -> "SaveSystem":
        """A SaveSystem for a project running from source (editor Play mode)."""
        return cls(default_save_directory(project_root))

    @classmethod
    def for_shipped_game(cls) -> "SaveSystem":
        """A SaveSystem for a built, standalone game.

        Resolves next to the running executable (or the current working
        directory when not frozen, e.g. testing a build's save behavior
        by running `engine/player.py` directly) -- never inside a
        PyInstaller `--onefile` build's temporary extraction directory,
        which is wiped when the game closes.
        """
        if getattr(sys, "frozen", False):
            base = Path(sys.executable).resolve().parent
        else:
            base = Path.cwd()
        return cls(base / "saves")

    # --- Loading / saving ------------------------------------------------------

    def load(self) -> dict[str, Any]:
        """Load save data from disk, if a save file exists.

        Missing or corrupt save data is never fatal: a first-time player
        has no save file yet (returns `{}`), and a save file damaged by,
        say, the game being force-quit mid-write should not stop the game
        from starting -- it should start fresh, matching how every other
        "load user data" path in this engine degrades (a broken
        `project.ape` or `.scene` file is reported, not raised as an
        unhandled crash).
        """
        path = self.save_directory / SAVE_FILE_NAME
        self._loaded = True
        if not path.is_file():
            self.data = {}
            return self.data
        try:
            self.data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Could not read save data at %s: %s", path, exc)
            self.data = {}
        return self.data

    def save(self) -> bool:
        """Write the current data to disk. Returns True on success.

        Never raises: a failed save (disk full, permissions) is a poor
        moment to crash a running game. The caller can check the return
        value if it wants to surface that to the player.
        """
        path = self.save_directory / SAVE_FILE_NAME
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8"
            )
        except OSError as exc:
            logger.warning("Could not write save data to %s: %s", path, exc)
            return False
        return True

    # --- Convenience accessors ---------------------------------------------------

    def get(self, key: str, default: Any = None) -> Any:
        """Read one value, loading from disk first if this is the first access."""
        if not self._loaded:
            self.load()
        return self.data.get(key, default)

    def set(self, key: str, value: Any, autosave: bool = True) -> None:
        """Write one value, saving to disk immediately by default.

        Autosaving on every `set` (rather than requiring an explicit
        `save()` call) is the deliberate default: a beginner's script that
        updates `best_score` right before a scene transition, crash, or
        alt-F4 should not lose that update because it forgot a separate
        save step. Pass `autosave=False` to batch several changes before
        one `save()` call.
        """
        if not self._loaded:
            self.load()
        self.data[key] = value
        if autosave:
            self.save()

    def clear(self) -> None:
        """Erase all save data, in memory and on disk."""
        self.data = {}
        self._loaded = True
        path = self.save_directory / SAVE_FILE_NAME
        if path.is_file():
            try:
                path.unlink()
            except OSError as exc:
                logger.warning("Could not delete save data at %s: %s", path, exc)

    def delete(self, key: str, autosave: bool = True) -> None:
        """Remove one key entirely.

        Distinct from `set(key, None)` on purpose: `get(key, default)`
        only falls back to `default` when the key is **absent**, standard
        `dict.get` semantics -- a key explicitly stored as `None` is a
        real, present value and `get` returns that `None` verbatim. Using
        `set(key, None)` to mean "no current value, use the default next
        time" is exactly the mistake that produced a very real crash
        while building a game with this engine: a script cleared its
        in-progress state with `set("_current_lives", None)`, and the next
        launch's `get("_current_lives", STARTING_LIVES)` faithfully
        returned the stored `None` instead of falling back to
        `STARTING_LIVES`, and a later `self.lives -= 1` failed outright.
        `delete` is what that script actually needed.
        """
        if not self._loaded:
            self.load()
        self.data.pop(key, None)
        if autosave:
            self.save()

    def __repr__(self) -> str:
        return f"<SaveSystem '{self.save_directory}' keys={list(self.data)}>"
