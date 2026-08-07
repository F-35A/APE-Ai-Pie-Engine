"""SceneManager: owns the active Scene and handles loading and switching.

Exactly one Scene is active at a time in v1 (additive/multi-scene loading is
deliberately deferred -- it adds real complexity for beginners and isn't
needed for the first playable milestone).

The manager emits events on the shared `EventBus` rather than calling other
systems directly, so rendering, physics, the editor Hierarchy panel, and the
AI Integration Layer can all react to a scene change without SceneManager
importing any of them:

    "scene_loaded"    -- emitted with the new Scene, after it is active
    "scene_unloaded"  -- emitted with the old Scene, before it is discarded
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from engine.components.registry import ComponentRegistry, component_registry
from engine.core.events import EventBus
from engine.scene.scene import SCENE_FILE_EXTENSION, Scene


class SceneManager:
    """Tracks the currently active Scene and manages transitions.

    Args:
        events: The shared EventBus used to announce scene changes.
        scenes_directory: Folder containing this project's `.scene` files
            (normally `<project_root>/scenes`). Enables loading by name.
        registry: Component registry used when deserializing scenes.
    """

    def __init__(
        self,
        events: EventBus | None = None,
        scenes_directory: Path | str | None = None,
        registry: ComponentRegistry | None = None,
    ) -> None:
        self.events = events or EventBus()
        self.scenes_directory: Optional[Path] = (
            Path(scenes_directory) if scenes_directory is not None else None
        )
        self.registry = registry or component_registry
        self._active_scene: Optional[Scene] = None

    @property
    def active_scene(self) -> Optional[Scene]:
        """The currently loaded Scene, or None if nothing is loaded."""
        return self._active_scene

    def set_active_scene(self, scene: Scene) -> Scene:
        """Make `scene` the active scene, unloading any previous one.

        `scene_loaded` fires *before* `scene.start()`, not after -- cross-
        cutting references a component's `on_awake`/`start` might need
        (`scene.audio`, `scene.app`) are wired up by that event's
        subscribers (see `Application._on_scene_loaded`), and a component
        reaching for one during its own initialization must find it
        already there. Found the hard way: `AudioSource.start()` happened
        to survive the old order only because it reads `scene.audio`
        through `getattr(..., None)` rather than a direct attribute
        access: a component written the more natural way (`self
        .game_object.scene.app.save`) hit an `AttributeError` instead.
        """
        self.unload_active_scene()
        self._active_scene = scene
        self.events.emit("scene_loaded", scene)
        scene.start()
        return scene

    def create_scene(self, name: str = "Untitled", make_active: bool = True) -> Scene:
        """Create a new empty Scene, optionally making it active."""
        scene = Scene(name)
        if make_active:
            self.set_active_scene(scene)
        return scene

    def load_scene(self, path: Path | str) -> Scene:
        """Load a Scene from a file path and make it active."""
        scene = Scene.load(path, self.registry)
        return self.set_active_scene(scene)

    def load_scene_by_name(self, name: str) -> Scene:
        """Load a Scene by name from this project's `scenes/` folder.

        Raises:
            ValueError: If no scenes directory was configured.
            FileNotFoundError: If no matching scene file exists.
        """
        if self.scenes_directory is None:
            raise ValueError("SceneManager has no scenes_directory configured")
        path = self.scenes_directory / f"{name}{SCENE_FILE_EXTENSION}"
        return self.load_scene(path)

    def save_active_scene(self, path: Path | str | None = None) -> Path:
        """Save the active scene.

        Args:
            path: Where to save. If omitted, saves into the configured
                scenes directory using the scene's own name.

        Raises:
            ValueError: If there is no active scene, or no path could be
                determined.
        """
        if self._active_scene is None:
            raise ValueError("There is no active scene to save")
        if path is None:
            if self.scenes_directory is None:
                raise ValueError("No path given and no scenes_directory configured")
            path = self.scenes_directory
        return self._active_scene.save(path)

    def unload_active_scene(self) -> None:
        """Destroy and clear the active scene, if there is one."""
        if self._active_scene is None:
            return
        old_scene = self._active_scene
        self.events.emit("scene_unloaded", old_scene)
        old_scene.destroy_all()
        self._active_scene = None

    def list_available_scenes(self) -> list[str]:
        """Names of all `.scene` files in the configured scenes directory."""
        if self.scenes_directory is None or not self.scenes_directory.is_dir():
            return []
        return sorted(p.stem for p in self.scenes_directory.glob(f"*{SCENE_FILE_EXTENSION}"))

    # --- Frame hooks (called by Application) --------------------------------

    def update(self, delta_time: float) -> None:
        """Forward the variable-rate update to the active scene."""
        if self._active_scene is not None:
            self._active_scene.update(delta_time)

    def fixed_update(self, fixed_delta_time: float) -> None:
        """Forward the fixed-step update to the active scene."""
        if self._active_scene is not None:
            self._active_scene.fixed_update(fixed_delta_time)

    def __repr__(self) -> str:
        name = self._active_scene.name if self._active_scene else "none"
        return f"<SceneManager active='{name}'>"
