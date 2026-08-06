"""AI Pie Engine standalone player.

The entry point for a *built game*, as opposed to the editor
(`editor/launch.py`). Boots straight into a scene with no
Hierarchy/Inspector/Console -- just a running window. This module, not the
editor, is what `engine/packaging/build_player.py` bundles when exporting
a project, which is also why it never imports PySide6: a player has no
editor UI to draw, and skipping that import keeps a built game's
executable meaningfully smaller than the editor's.

Locating project data
----------------------
When frozen by PyInstaller, `build_player.py` bundles the project's
`project.ape`, `scenes/`, `assets/`, and `scripts/` under a `project_data/`
folder inside the executable, extracted at runtime to `sys._MEIPASS`. When
running unfrozen (e.g. `python -m engine.player <path>`, used to test a
project before exporting it), a project root is taken from the command
line, or the demo project as a last-resort default.
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import engine.components  # noqa: F401 -- registers built-in components
from engine.core.application import Application


def _project_root() -> Path:
    """Where this player's project data lives."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "project_data"  # type: ignore[attr-defined]
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    return Path(__file__).resolve().parent.parent / "projects" / "DemoProject"


def _pick_starting_scene(app: Application) -> None:
    """Load the project's configured starting scene, or a sensible fallback."""
    available = app.scenes.list_available_scenes()
    starting = app.config.settings.starting_scene

    if starting and starting in available:
        app.scenes.load_scene_by_name(starting)
        return
    if starting:
        logging.getLogger("ape.player").warning(
            "Configured starting scene '%s' not found; using the first available scene",
            starting,
        )
    if available:
        app.scenes.load_scene_by_name(sorted(available)[0])
    else:
        # No scene at all: still boot into something playable rather than
        # crashing, matching Application's own "create Untitled" fallback.
        app.scenes.create_scene("Untitled")


def main() -> int:
    """Run the player. Returns a process exit code."""
    logging.basicConfig(level=logging.INFO, format="[%(name)s] %(message)s")

    project_root = _project_root()
    app = Application(project_root, headless=False)
    _pick_starting_scene(app)
    app.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
