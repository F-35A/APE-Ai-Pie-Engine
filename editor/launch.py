"""Editor entry point.

Installed as the `ape` console script, so the whole engine starts with one
command:

    ape                    # opens the last-used or default project
    ape path/to/MyGame     # opens a specific project

If the given folder has no `project.ape`, one is created with sensible
defaults rather than erroring: "the folder I pointed at becomes a project"
is the behavior a beginner expects.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from engine.project.project_config import PROJECT_FILE_NAME, ProjectConfig


def _default_project_root() -> Path:
    """Where to open when no project path is given on the command line.

    Two cases, because a PyInstaller-frozen build cannot write into its
    own bundle (it's extracted to a temp/read-only-ish location that
    doesn't persist between runs -- see the packaging notes in
    `packaging/README.md`):

    - **Frozen** (an actual `ape.exe`/`ape` binary a person downloaded):
      default to a project folder under the user's home directory, so the
      demo project a first-time user gets is somewhere that survives
      closing the app. `ensure_project` below creates it fresh if absent
      -- there is no bundled DemoProject template to seed it from, which
      keeps the frozen build's data bundle simple (locales only) at the
      cost of the very first run being a blank Empty2D project rather
      than the source tree's example-populated DemoProject.
    - **Running from source** (`python main.py`, `ape` via `pip install
      -e .`): unchanged from every earlier phase -- the repo's own
      `projects/DemoProject`, which already has example scripts.
    """
    if getattr(sys, "frozen", False):
        return Path.home() / "AI Pie Engine Projects" / "MyGame"
    return Path(__file__).resolve().parent.parent / "projects" / "DemoProject"


#: Used when no project is given on the command line.
DEFAULT_PROJECT = _default_project_root()


def ensure_project(project_root: Path) -> Path:
    """Make sure `project_root` is a valid project, creating it if needed."""
    project_root = project_root.expanduser().resolve()

    if not (project_root / PROJECT_FILE_NAME).is_file():
        config = ProjectConfig(project_name=project_root.name)
        config.save(project_root)
        for folder in ("scenes", "assets", "scripts", "settings"):
            (project_root / folder).mkdir(parents=True, exist_ok=True)
        logging.getLogger("ape").info("Created new project at %s", project_root)

    return project_root


def main(argv: list[str] | None = None) -> int:
    """Launch the editor. Returns a process exit code."""
    parser = argparse.ArgumentParser(
        prog="ape", description="AI Pie Engine editor"
    )
    parser.add_argument(
        "project",
        nargs="?",
        default=str(DEFAULT_PROJECT),
        help="Path to the project folder (created if it does not exist)",
    )
    parser.add_argument(
        "--verbose", action="store_true", help="Print debug logging to the terminal"
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="[%(name)s] %(message)s",
    )

    project_root = ensure_project(Path(args.project))

    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print(
            "PySide6 is required to run the editor.\n"
            "Install it with:  pip install PySide6",
            file=sys.stderr,
        )
        return 1

    from editor.main_window import EditorWindow

    app = QApplication(sys.argv[:1])
    app.setApplicationName("AI Pie Engine")

    window = EditorWindow(project_root)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
