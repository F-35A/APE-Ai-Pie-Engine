"""Script hot-reload: detecting edits and rebinding live objects.

`ScriptLoader` handles importing. `ScriptManager` sits on top and answers
the harder question: *what happens to objects already in the scene when the
user saves a file?*

Without rebinding, a reloaded script would only take effect on the next
scene load -- the user edits `PlayerController.py`, saves, and nothing
changes, which reads as "hot reload is broken." So after reloading, the
manager walks the active scene, finds components whose class is now stale,
and swaps in instances of the recompiled class.

Serialized state carries across the swap; runtime-only state does not.
That boundary falls out of `serialized_fields` and is the honest one: the
engine knows those values are meant to persist, and cannot know whether an
arbitrary cached attribute is still valid against new code. `start()` runs
again on rebound components so they can rebuild what they need.

Change detection uses file modification times, polled on demand, rather
than an OS filesystem watcher. This adds no dependency and no background
thread, and the editor only needs to poll on window focus or on a timer.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from engine.components.component import Component
from engine.components.registry import ComponentRegistry, component_registry
from engine.core.events import EventBus
from engine.scene.scene import Scene
from engine.scripting.script_loader import ScriptLoader, ScriptLoadResult

logger = logging.getLogger("ape.scripting")


@dataclass
class ReloadReport:
    """What a hot-reload pass actually did.

    Attributes:
        changed_files: Script files detected as added or modified.
        removed_files: Script files that disappeared from disk.
        load_result: The load outcome, including any script errors.
        rebound_components: How many live components were swapped.
    """

    changed_files: list[Path] = field(default_factory=list)
    removed_files: list[Path] = field(default_factory=list)
    load_result: ScriptLoadResult = field(default_factory=ScriptLoadResult)
    rebound_components: int = 0

    @property
    def changed(self) -> bool:
        """Whether anything was reloaded at all."""
        return bool(self.changed_files or self.removed_files)

    def __str__(self) -> str:
        return (
            f"{len(self.changed_files)} changed, {len(self.removed_files)} removed, "
            f"{self.rebound_components} rebound, {len(self.load_result.errors)} error(s)"
        )


class ScriptManager:
    """Owns script loading, change detection, and live rebinding.

    Args:
        scripts_directory: Folder holding the project's user scripts.
        registry: Component registry to register into.
        events: EventBus used to announce reloads, so the editor's Console
            and Inspector can refresh without this module importing them.
    """

    def __init__(
        self,
        scripts_directory: Path | str,
        registry: Optional[ComponentRegistry] = None,
        events: Optional[EventBus] = None,
    ) -> None:
        self.registry = registry or component_registry
        self.events = events or EventBus()
        self.loader = ScriptLoader(scripts_directory, self.registry)
        self._modification_times: dict[Path, float] = {}
        self.last_errors: list = []

    @property
    def scripts_directory(self) -> Path:
        """The folder being watched."""
        return self.loader.scripts_directory

    # --- Initial load -------------------------------------------------------

    def load_all(self) -> ScriptLoadResult:
        """Load every script and start tracking modification times."""
        result = self.loader.load_all()
        self._modification_times = {
            path: self._mtime(path) for path in self.loader.discover()
        }
        self.last_errors = list(result.errors)
        self.events.emit("scripts_loaded", result)
        return result

    # --- Change detection ---------------------------------------------------

    @staticmethod
    def _mtime(path: Path) -> float:
        try:
            return path.stat().st_mtime
        except OSError:
            return 0.0

    def detect_changes(self) -> tuple[list[Path], list[Path]]:
        """Return (changed_or_new, removed) script files since the last check."""
        current = {path: self._mtime(path) for path in self.loader.discover()}

        changed = [
            path
            for path, mtime in current.items()
            if self._modification_times.get(path) != mtime
        ]
        removed = [path for path in self._modification_times if path not in current]

        return changed, removed

    def has_changes(self) -> bool:
        """Whether any script file was added, modified, or deleted."""
        changed, removed = self.detect_changes()
        return bool(changed or removed)

    # --- Reloading ----------------------------------------------------------

    def reload_changed(self, scene: Optional[Scene] = None) -> ReloadReport:
        """Reload edited scripts and rebind live components in `scene`.

        Safe to call every frame or on a timer: it does nothing and costs
        only a directory stat when no file has changed.
        """
        changed, removed = self.detect_changes()
        report = ReloadReport(changed_files=changed, removed_files=removed)

        if not report.changed:
            return report

        for path in removed:
            self.loader.unload_file(path)
            self._modification_times.pop(path, None)

        for path in changed:
            result = self.loader.reload_file(path)
            report.load_result.loaded_files.extend(result.loaded_files)
            report.load_result.registered_components.extend(result.registered_components)
            report.load_result.errors.extend(result.errors)
            self._modification_times[path] = self._mtime(path)

        if scene is not None:
            report.rebound_components = self.rebind_scene(scene)

        self.last_errors = list(report.load_result.errors)
        logger.info("Hot reload: %s", report)
        self.events.emit("scripts_reloaded", report)
        return report

    def reload_all(self, scene: Optional[Scene] = None) -> ReloadReport:
        """Force a reload of every script, regardless of modification time."""
        for path in list(self.loader.loaded_files):
            self.loader.unload_file(path)
        self._modification_times.clear()

        result = self.load_all()
        report = ReloadReport(changed_files=list(result.loaded_files), load_result=result)
        if scene is not None:
            report.rebound_components = self.rebind_scene(scene)
        return report

    # --- Live rebinding -----------------------------------------------------

    def rebind_scene(self, scene: Scene) -> int:
        """Swap stale component instances for freshly-loaded classes.

        Returns the number of components replaced.

        A component is stale when the registry now holds a *different*
        class object under its type name -- which is exactly what a reload
        produces. Serialized properties are carried over; runtime-only
        attributes are not, and `start()` is re-run so the component can
        rebuild them.
        """
        rebound = 0
        for game_object in list(scene.iter_objects()):
            for component in list(game_object.components):
                replacement = self._build_replacement(component)
                if replacement is None:
                    continue
                game_object.replace_component(component, replacement)
                rebound += 1
        return rebound

    def _build_replacement(self, component: Component) -> Optional[Component]:
        """Create an updated instance of `component`, or None if it is current."""
        type_name = type(component).__name__
        current_type = self.registry.try_get(type_name)

        if current_type is None or current_type is type(component):
            return None  # not a script component, or already up to date

        try:
            replacement = current_type()
        except Exception as exc:  # noqa: BLE001 -- user constructor can raise
            logger.warning("Could not rebuild '%s' after reload: %s", type_name, exc)
            return None

        # Carry over any property both the old and new versions declare.
        for name in type(component).serialized_fields:
            if name not in replacement.serialized_fields:
                continue  # field was removed in the edited script
            try:
                replacement.set_property(name, component.get_property(name))
            except (AttributeError, ValueError, TypeError):
                continue  # type changed incompatibly; keep the new default

        replacement.enabled = component.enabled
        return replacement

    def __repr__(self) -> str:
        return f"<ScriptManager watching='{self.scripts_directory}'>"
