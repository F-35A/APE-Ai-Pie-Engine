"""Scene: a container for a tree of GameObjects, saved as a JSON file.

A Scene owns the root-level GameObjects; children are reached through their
parents. Scene files live in a project's `scenes/` folder with a `.scene`
extension and JSON contents (approved format for v1), so they stay
human-readable and directly parseable by an AI agent.

Serialization is isolated to `to_dict`/`from_dict` plus `save`/`load`, so a
binary format could be added later as extra methods without touching any
gameplay or editor code that consumes a Scene.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterator, Optional, Type, TypeVar

from engine.components.component import Component
from engine.components.registry import ComponentRegistry, component_registry
from engine.scene.game_object import GameObject

T = TypeVar("T", bound=Component)

SCENE_FILE_EXTENSION: str = ".scene"
SCENE_FORMAT_VERSION: int = 1


class Scene:
    """A named collection of root GameObjects.

    Attributes:
        name: The scene's display name, also used as its filename stem.
        root_objects: Top-level GameObjects (those without a parent).
    """

    def __init__(self, name: str = "Untitled") -> None:
        self.name: str = name
        self.root_objects: list[GameObject] = []
        self._started: bool = False
        #: Set by Application so components (notably AudioSource) can reach
        #: the AudioSystem without constructor plumbing. None when a scene
        #: is used standalone, e.g. in tests.
        self.audio: Any = None

    # --- Object management -------------------------------------------------

    def create_object(
        self, name: str = "GameObject", parent: GameObject | None = None
    ) -> GameObject:
        """Create a GameObject and add it to this scene.

        Args:
            name: Display name for the new object.
            parent: If given, the new object becomes its child instead of a
                root object.
        """
        obj = GameObject(name)
        self.add_object(obj, parent)
        return obj

    def add_object(self, obj: GameObject, parent: GameObject | None = None) -> GameObject:
        """Add an existing GameObject to this scene."""
        obj.scene = self
        if parent is not None:
            parent.add_child(obj)
        elif obj not in self.root_objects:
            self.root_objects.append(obj)
        for descendant in obj.iter_hierarchy():
            descendant.scene = self
        return obj

    def remove_root_object(self, obj: GameObject) -> None:
        """Remove a root-level GameObject from this scene without destroying it."""
        if obj in self.root_objects:
            self.root_objects.remove(obj)

    def destroy_object(self, obj: GameObject) -> None:
        """Destroy a GameObject and everything under it."""
        obj.destroy()
        self.remove_root_object(obj)

    # --- Lookup ------------------------------------------------------------

    def iter_objects(self) -> Iterator[GameObject]:
        """Yield every GameObject in the scene, depth-first."""
        for root in self.root_objects:
            yield from root.iter_hierarchy()

    def find(self, name: str) -> Optional[GameObject]:
        """Find the first GameObject with the given name, or None."""
        for obj in self.iter_objects():
            if obj.name == name:
                return obj
        return None

    def find_all(self, name: str) -> list[GameObject]:
        """Find every GameObject with the given name."""
        return [obj for obj in self.iter_objects() if obj.name == name]

    def find_by_id(self, object_id: str) -> Optional[GameObject]:
        """Find a GameObject by its stable id.

        This is the lookup the AI Integration Layer uses, since ids are
        unique while names are not.
        """
        for obj in self.iter_objects():
            if obj.object_id == object_id:
                return obj
        return None

    def find_component(self, component_type: Type[T]) -> Optional[T]:
        """Find the first component of a given type anywhere in the scene."""
        for obj in self.iter_objects():
            found = obj.get_component(component_type)
            if found is not None:
                return found
        return None

    def find_components(self, component_type: Type[T]) -> list[T]:
        """Find every component of a given type anywhere in the scene."""
        results: list[T] = []
        for obj in self.iter_objects():
            results.extend(obj.get_components(component_type))
        return results

    @property
    def object_count(self) -> int:
        """Total number of GameObjects in the scene, including children."""
        return sum(1 for _ in self.iter_objects())

    # --- Lifecycle ---------------------------------------------------------

    def start(self) -> None:
        """Wake every component in the scene, then start every one of them.

        Two full passes, in this order, across *all* root objects: every
        `on_awake` runs before any `start` does. See `Component`'s module
        docstring for the real bug this ordering guarantee exists to
        prevent -- a "manager" object's own `start` running after another
        object's `update` had already called a method on it.
        """
        for root in list(self.root_objects):
            root.awake()
        for root in list(self.root_objects):
            root.start()
        self._started = True

    def update(self, delta_time: float) -> None:
        """Update every active GameObject in the scene."""
        for root in list(self.root_objects):
            root.update(delta_time)

    def fixed_update(self, fixed_delta_time: float) -> None:
        """Fixed-step update for every active GameObject in the scene."""
        for root in list(self.root_objects):
            root.fixed_update(fixed_delta_time)

    def destroy_all(self) -> None:
        """Destroy every GameObject in the scene."""
        for root in list(self.root_objects):
            root.destroy()
        self.root_objects.clear()
        self._started = False

    # --- Serialization -----------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Serialize the whole scene to a JSON-safe dict."""
        return {
            "format_version": SCENE_FORMAT_VERSION,
            "name": self.name,
            "objects": [obj.to_dict() for obj in self.root_objects],
        }

    @classmethod
    def from_dict(
        cls, data: dict[str, Any], registry: ComponentRegistry | None = None
    ) -> "Scene":
        """Rebuild a Scene from serialized data."""
        registry = registry or component_registry
        scene = cls(name=data.get("name", "Untitled"))
        for obj_data in data.get("objects", []):
            scene.add_object(GameObject.from_dict(obj_data, registry))
        return scene

    def save(self, path: Path | str) -> Path:
        """Write this scene to a `.scene` JSON file.

        If `path` is a directory, the file is named after the scene.
        Parent directories are created as needed.
        """
        target = Path(path)
        if target.is_dir() or target.suffix == "":
            target = target / f"{self.name}{SCENE_FILE_EXTENSION}"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(self.to_dict(), indent=4, ensure_ascii=False), encoding="utf-8"
        )
        return target

    @classmethod
    def load(
        cls, path: Path | str, registry: ComponentRegistry | None = None
    ) -> "Scene":
        """Load a scene from a `.scene` JSON file.

        Raises:
            FileNotFoundError: If the file does not exist.
            ValueError: If the file is not valid JSON.
        """
        target = Path(path)
        if not target.is_file():
            raise FileNotFoundError(f"No scene file at {target}")
        try:
            data = json.loads(target.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid scene file at {target}: {exc}") from exc
        return cls.from_dict(data, registry)

    def __repr__(self) -> str:
        return f"<Scene '{self.name}' ({self.object_count} objects)>"
