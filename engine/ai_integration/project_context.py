"""ProjectContextProvider: what an AI agent needs to know about a project.

Produces a compact structured snapshot rather than dumping raw files.

Why a summary and not the raw scene JSON: a real scene file is mostly
defaults and uuids, and pasting it into a prompt wastes context on
information the agent cannot act on. What an agent actually needs is the
shape of the project -- which objects exist, what components they carry,
what is configurable -- plus the identifiers needed to address them.

`project.ape` is the primary source here, exactly as specified: engine
version, template, enabled systems, and settings all come from it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from engine.components.registry import ComponentRegistry, component_registry
from engine.project.project_config import ProjectConfig
from engine.scene.game_object import GameObject
from engine.scene.scene import Scene

#: Beyond this many objects, the scene tree is summarized instead of listed
#: in full. Large scenes would otherwise dominate the agent's context.
MAX_LISTED_OBJECTS: int = 200


class ProjectContextProvider:
    """Builds structured context describing a project and its active scene."""

    def __init__(
        self,
        project_root: Path | str,
        config: Optional[ProjectConfig] = None,
        registry: Optional[ComponentRegistry] = None,
    ) -> None:
        self.project_root = Path(project_root)
        self.config = config
        self.registry = registry or component_registry

    # --- Project level ---------------------------------------------------------

    def project_info(self) -> dict[str, Any]:
        """Project metadata, read from `project.ape`."""
        config = self.config
        if config is None:
            try:
                config = ProjectConfig.load(self.project_root)
            except (FileNotFoundError, ValueError):
                return {"error": "No readable project.ape", "path": str(self.project_root)}

        return {
            "project_name": config.project_name,
            "engine_version": config.engine_version,
            "template": config.template,
            "language": config.language,
            "systems": config.systems.to_dict(),
            "settings": config.settings.to_dict(),
        }

    def assets(self, limit: int = 100) -> dict[str, list[str]]:
        """Project-relative paths of available assets, grouped by kind.

        Relative paths so an agent can pass them straight back into
        `SetProperty` for a `sprite_path` without knowing the filesystem.
        """
        groups: dict[str, list[str]] = {"images": [], "audio": [], "other": []}
        assets_root = self.project_root / "assets"
        if not assets_root.is_dir():
            return groups

        for path in sorted(assets_root.rglob("*"))[:limit]:
            if not path.is_file():
                continue
            relative = str(path.relative_to(self.project_root)).replace("\\", "/")
            suffix = path.suffix.lower()
            if suffix in {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}:
                groups["images"].append(relative)
            elif suffix in {".wav", ".ogg", ".mp3", ".flac"}:
                groups["audio"].append(relative)
            else:
                groups["other"].append(relative)
        return groups

    def scripts(self) -> list[str]:
        """Script files present in the project."""
        scripts_root = self.project_root / "scripts"
        if not scripts_root.is_dir():
            return []
        return sorted(
            str(path.relative_to(self.project_root)).replace("\\", "/")
            for path in scripts_root.rglob("*.py")
            if not path.name.startswith("_")
        )

    def scenes(self) -> list[str]:
        """Names of the project's scene files."""
        scenes_root = self.project_root / "scenes"
        if not scenes_root.is_dir():
            return []
        return sorted(path.stem for path in scenes_root.glob("*.scene"))

    # --- Component catalogue ----------------------------------------------------

    def available_components(self) -> list[dict[str, Any]]:
        """Every registered component and the properties it exposes.

        This is what lets an agent know that `Rigidbody2D` has `mass` before
        trying to set it, instead of guessing property names and failing.
        User-written components appear here automatically, because they use
        the same `serialized_fields` reflection as everything else.
        """
        catalogue = []
        for name in self.registry.all_names():
            component_class = self.registry.get(name)
            try:
                instance = component_class()
                properties = {
                    field: type(value).__name__
                    for field, value in instance.list_properties().items()
                }
            except Exception:  # noqa: BLE001 -- user component constructors
                properties = {field: "unknown" for field in
                              getattr(component_class, "serialized_fields", ())}
            catalogue.append({
                "name": name,
                "properties": properties,
                "doc": (component_class.__doc__ or "").strip().split("\n")[0],
            })
        return catalogue

    # --- Scene level -------------------------------------------------------------

    def scene_tree(self, scene: Optional[Scene], include_properties: bool = False) -> dict[str, Any]:
        """The active scene as a nested structure.

        Args:
            scene: The scene to describe.
            include_properties: Include every component's property values.
                Off by default: property dumps are large and usually only
                one object's values are actually needed, which
                `GetProperties` provides on demand.
        """
        if scene is None:
            return {"scene": None, "objects": []}

        count = scene.object_count
        if count > MAX_LISTED_OBJECTS:
            return {
                "scene": scene.name,
                "object_count": count,
                "truncated": True,
                "note": (
                    f"Scene has {count} objects; listing the first "
                    f"{MAX_LISTED_OBJECTS} roots only"
                ),
                "objects": [
                    self._describe(obj, include_properties)
                    for obj in scene.root_objects[:MAX_LISTED_OBJECTS]
                ],
            }

        return {
            "scene": scene.name,
            "object_count": count,
            "objects": [self._describe(obj, include_properties) for obj in scene.root_objects],
        }

    def _describe(self, obj: GameObject, include_properties: bool) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "id": obj.object_id,
            "name": obj.name,
            "active": obj.active,
            "components": [],
            "children": [self._describe(c, include_properties) for c in obj.children],
        }
        for component in obj.components:
            if include_properties:
                entry["components"].append({
                    "type": type(component).__name__,
                    "enabled": component.enabled,
                    "properties": {
                        name: str(value)
                        for name, value in component.list_properties().items()
                    },
                })
            else:
                entry["components"].append(type(component).__name__)
        return entry

    # --- Full snapshot -------------------------------------------------------------

    def full_context(self, scene: Optional[Scene] = None) -> dict[str, Any]:
        """Everything an agent needs to start working on this project."""
        return {
            "project": self.project_info(),
            "scenes": self.scenes(),
            "active_scene": self.scene_tree(scene),
            "assets": self.assets(),
            "scripts": self.scripts(),
            "available_components": [entry["name"] for entry in self.available_components()],
        }

    def __repr__(self) -> str:
        return f"<ProjectContextProvider root='{self.project_root}'>"
