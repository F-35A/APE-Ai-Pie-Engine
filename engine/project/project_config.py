"""Project metadata (project.ape) loading and saving.

`project.ape` is the single source of project-level configuration:
engine version, project name, editor language, template, which optional
systems are enabled, and display settings. Per the approved design, it
intentionally holds NO runtime/gameplay data — only configuration that the
Editor, the AI Integration Layer's `ProjectContextProvider` (added in a
later phase), and future project-migration tooling all need to read.

File format: JSON (approved for v1 — human-readable and easy for an AI
agent to parse). Serialization is isolated in this module so a binary
format could be added later (e.g. `ProjectConfig.load_binary`) without
touching any code that consumes a `ProjectConfig` instance.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

ENGINE_VERSION: str = "0.1.0"
PROJECT_FILE_NAME: str = "project.ape"


@dataclass
class ProjectSystems:
    """Which optional engine systems are enabled for this project."""

    physics: bool = True
    tilemap: bool = False
    audio: bool = True
    ui: bool = True
    animation: bool = True

    def to_dict(self) -> dict[str, bool]:
        return {
            "physics": self.physics,
            "tilemap": self.tilemap,
            "audio": self.audio,
            "ui": self.ui,
            "animation": self.animation,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProjectSystems":
        return cls(
            physics=bool(data.get("physics", True)),
            tilemap=bool(data.get("tilemap", False)),
            audio=bool(data.get("audio", True)),
            ui=bool(data.get("ui", True)),
            animation=bool(data.get("animation", True)),
        )


@dataclass
class ProjectSettings:
    """Display / runtime configuration settings for this project.

    Attributes:
        resolution: Window size in pixels.
        pixel_perfect: Nearest-neighbour scaling for crisp pixel art.
        starting_scene: Name (no extension) of the scene a *built* game
            boots into -- the editor doesn't need this (it opens whatever
            scene was last open), but `engine/player.py` does, since a
            standalone build has no Hierarchy panel to pick one from.
            None means "the first scene found alphabetically", which is a
            reasonable default for a project with only one scene so far.
    """

    resolution: tuple[int, int] = (1280, 720)
    pixel_perfect: bool = False
    starting_scene: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "resolution": list(self.resolution),
            "pixel_perfect": self.pixel_perfect,
            "starting_scene": self.starting_scene,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProjectSettings":
        resolution = data.get("resolution", [1280, 720])
        return cls(
            resolution=(int(resolution[0]), int(resolution[1])),
            pixel_perfect=bool(data.get("pixel_perfect", False)),
            starting_scene=data.get("starting_scene"),
        )


@dataclass
class ProjectConfig:
    """In-memory representation of a project's `project.ape` file.

    Attributes:
        engine_version: Version of AI Pie Engine the project was created
            with/last saved by. Used for future migration logic.
        project_name: Display name of the project.
        language: Editor/localization locale, e.g. "en-US" or "ko-KR".
        template: The project template used at creation time
            (e.g. "Empty2D", "Platformer", "TopDown", "PixelArt",
            "VisualNovel", "Custom").
        systems: Which optional systems are enabled.
        settings: Display/runtime settings.
    """

    engine_version: str = ENGINE_VERSION
    project_name: str = "Untitled"
    language: str = "en-US"
    template: str = "Empty2D"
    systems: ProjectSystems = field(default_factory=ProjectSystems)
    settings: ProjectSettings = field(default_factory=ProjectSettings)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dict matching the project.ape JSON schema."""
        return {
            "engine_version": self.engine_version,
            "project_name": self.project_name,
            "language": self.language,
            "template": self.template,
            "systems": self.systems.to_dict(),
            "settings": self.settings.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProjectConfig":
        """Build a `ProjectConfig` from a parsed project.ape dict.

        Missing keys fall back to sane defaults rather than raising, so a
        hand-edited or partially-written project.ape doesn't hard-crash
        the editor or the AI context provider.
        """
        return cls(
            engine_version=data.get("engine_version", ENGINE_VERSION),
            project_name=data.get("project_name", "Untitled"),
            language=data.get("language", "en-US"),
            template=data.get("template", "Empty2D"),
            systems=ProjectSystems.from_dict(data.get("systems", {})),
            settings=ProjectSettings.from_dict(data.get("settings", {})),
        )

    @classmethod
    def load(cls, project_root: Path | str) -> "ProjectConfig":
        """Load `project.ape` from a project's root directory.

        Args:
            project_root: Path to the project directory (the one that
                directly contains `project.ape`, `scenes/`, `assets/`, etc.)

        Raises:
            FileNotFoundError: If no `project.ape` exists at that path.
            ValueError: If the file exists but is not valid JSON.
        """
        path = Path(project_root) / PROJECT_FILE_NAME
        if not path.is_file():
            raise FileNotFoundError(f"No {PROJECT_FILE_NAME} found at {path}")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid {PROJECT_FILE_NAME} at {path}: {exc}") from exc
        return cls.from_dict(data)

    def save(self, project_root: Path | str) -> Path:
        """Write this config to `project.ape` in `project_root`.

        Creates `project_root` if it does not already exist. Returns the
        path written to.
        """
        root = Path(project_root)
        root.mkdir(parents=True, exist_ok=True)
        path = root / PROJECT_FILE_NAME
        path.write_text(
            json.dumps(self.to_dict(), indent=4, ensure_ascii=False),
            encoding="utf-8",
        )
        return path
