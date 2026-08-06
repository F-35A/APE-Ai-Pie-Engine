"""Exports a project as a standalone player executable.

This is the "Build Game" feature: distinct from `ape.spec` (which
packages the *editor*), this bundles just the engine runtime plus one
project's own data behind `engine/player.py`, producing a single file a
player can double-click with no editor UI, no PySide6, and no visibility
into the project's other scenes or scripts beyond what's bundled.

Runs PyInstaller **in-process** via its public `PyInstaller.__main__.run`
entry point rather than shelling out to a `pyinstaller` subprocess. That
keeps the editor able to stream build progress into the Console panel via
a plain callback instead of parsing subprocess output, and surfaces
PyInstaller import errors (e.g. "not installed") as a normal Python
exception instead of a cryptic shell failure.

Same-OS limitation
--------------------
Exactly like packaging the editor itself (see `packaging/README.md`),
PyInstaller cannot cross-compile: building on Linux produces a Linux
binary, building on Windows produces a `.exe`. "Build Game" always
targets whichever OS the editor is currently running on.
"""

from __future__ import annotations

import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

#: engine/packaging/build_player.py -> repo root (two parents up from
#: engine/packaging/, since this file lives at <root>/engine/packaging/).
ENGINE_REPO_ROOT = Path(__file__).resolve().parent.parent.parent

#: Directories copied wholesale into the build's bundled project data.
#: Scripts are included deliberately -- see the module docstring in
#: engine/scripting/script_loader.py: a built game still hot-loads its
#: own scripts from disk at startup the same way the editor does, it's
#: just that "disk" is now the PyInstaller-extracted temp directory.
PROJECT_DATA_SUBDIRS = ("scenes", "assets", "scripts")


@dataclass
class BuildResult:
    """Outcome of a build attempt.

    Attributes:
        success: Whether a runnable executable was produced.
        message: Human-readable summary, or the reason for failure.
        output_path: Path to the built executable, if successful.
    """

    success: bool
    message: str
    output_path: Optional[Path] = None


def sanitize_executable_name(project_name: str) -> str:
    """Turn a project name into a safe executable filename stem.

    Strips anything that isn't a word character, space, or hyphen, then
    collapses spaces -- "My Game!! 2" becomes "MyGame2" -- so a project
    name containing punctuation a filesystem or PyInstaller might choke on
    still produces a valid, unsurprising output filename.
    """
    cleaned = re.sub(r"[^\w\- ]", "", project_name).strip()
    cleaned = re.sub(r"\s+", "", cleaned)
    return cleaned or "Game"


def build_player(
    project_root: Path | str,
    output_dir: Path | str,
    on_log: Optional[Callable[[str], None]] = None,
) -> BuildResult:
    """Build a standalone player executable for the project at `project_root`.

    Args:
        project_root: A project directory containing `project.ape`.
        output_dir: Where the built executable is placed. Created if
            missing. A `_build_temp` working directory is created
            alongside it during the build and removed afterward.
        on_log: Optional callback invoked with progress lines. The editor
            wires this to the Console panel; left as a plain callback
            (rather than baking in a Qt signal) so this module has no Qt
            dependency and stays usable from a script or the AI layer.

    Returns:
        A `BuildResult`. Never raises for ordinary failure modes (missing
        project, missing PyInstaller, build errors) -- those come back as
        `success=False` with an explanatory message, matching every other
        "never crash the editor over a user-facing operation" pattern in
        this engine.
    """

    def log(line: str) -> None:
        if on_log is not None:
            on_log(line)

    try:
        import PyInstaller.__main__
    except ImportError:
        return BuildResult(
            False, "PyInstaller is not installed. Install it with: pip install pyinstaller"
        )

    project_root = Path(project_root).resolve()
    output_dir = Path(output_dir).resolve()

    if not (project_root / "project.ape").is_file():
        return BuildResult(False, f"No project.ape found at {project_root}")

    from engine.project.project_config import ProjectConfig

    try:
        config = ProjectConfig.load(project_root)
    except (FileNotFoundError, ValueError) as exc:
        return BuildResult(False, f"Could not read project.ape: {exc}")

    exe_name = sanitize_executable_name(config.project_name)
    output_dir.mkdir(parents=True, exist_ok=True)
    work_dir = output_dir / "_build_temp"
    work_dir.mkdir(parents=True, exist_ok=True)

    try:
        datas = _collect_data_args(project_root)
    except FileNotFoundError as exc:
        shutil.rmtree(work_dir, ignore_errors=True)
        return BuildResult(False, str(exc))

    args = [
        str(ENGINE_REPO_ROOT / "engine" / "player.py"),
        "--name", exe_name,
        "--onefile",
        "--windowed",
        "--noconfirm",
        "--distpath", str(output_dir),
        "--workpath", str(work_dir / "build"),
        "--specpath", str(work_dir),
    ]
    for entry in datas:
        args += ["--add-data", entry]

    log(f"Building '{exe_name}' from '{project_root.name}' -> {output_dir}")
    log(f"Template: {config.template}, scenes bundled from {project_root / 'scenes'}")

    try:
        PyInstaller.__main__.run(args)
    except SystemExit as exc:
        if exc.code not in (0, None):
            shutil.rmtree(work_dir, ignore_errors=True)
            return BuildResult(False, f"PyInstaller exited with code {exc.code}")
    except Exception as exc:  # noqa: BLE001 -- PyInstaller's own failure modes vary
        shutil.rmtree(work_dir, ignore_errors=True)
        return BuildResult(False, f"Build failed: {type(exc).__name__}: {exc}")

    shutil.rmtree(work_dir, ignore_errors=True)

    suffix = ".exe" if sys.platform.startswith("win") else ""
    output_path = output_dir / f"{exe_name}{suffix}"
    if not output_path.is_file():
        return BuildResult(False, "Build finished but the output executable was not found")

    log(f"Build complete: {output_path}")
    return BuildResult(True, f"Built '{exe_name}'", output_path)


def _collect_data_args(project_root: Path) -> list[str]:
    """Build PyInstaller `--add-data SRC<sep>DEST` arguments for one project.

    Raises:
        FileNotFoundError: If a required project subfolder is missing --
            surfaced as a build failure rather than a silently incomplete
            executable missing its own scenes.
    """
    separator = ";" if sys.platform.startswith("win") else ":"
    entries = [f"{project_root / 'project.ape'}{separator}project_data"]

    for subdir in PROJECT_DATA_SUBDIRS:
        source = project_root / subdir
        if not source.is_dir():
            raise FileNotFoundError(f"Project is missing its '{subdir}' folder: {source}")
        entries.append(f"{source}{separator}project_data/{subdir}")

    locales = ENGINE_REPO_ROOT / "engine" / "localization" / "locales"
    if locales.is_dir():
        entries.append(f"{locales}{separator}engine/localization/locales")

    return entries
