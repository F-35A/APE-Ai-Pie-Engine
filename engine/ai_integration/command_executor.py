"""SceneCommandExecutor: the single gateway for all scene mutations.

This is the design decision approved in Phase 0. Every change to a scene --
whether it came from a human clicking in the Inspector or from an AI agent
calling a tool -- goes through this one object. Nothing else mutates
GameObjects or Components directly.

Three things fall out of that, and they are why the executor exists:

1. **The AI can never desync from the editor.** Both drive the same code,
   so what an agent changed is exactly what the Hierarchy shows.
2. **Undo works uniformly.** An AI's change is undone with the same Ctrl+Z
   as a manual one, because both recorded the same kind of history entry.
3. **Validation lives in one place.** Guards against dangling references,
   invalid component names, and unknown properties are written once
   instead of duplicated across UI handlers and tool handlers.

Every method returns a `CommandResult` rather than raising. An AI agent
needs a structured failure it can read and react to, and the editor needs
to show a Console message instead of a traceback -- neither wants an
exception. Exceptions here would also mean the editor could be crashed by
a malformed tool call.
"""

from __future__ import annotations

import logging
from pathlib import Path
from dataclasses import dataclass, field
from typing import Any, Optional

from engine.components.component import Component
from engine.components.registry import ComponentRegistry, component_registry
from engine.components.transform import Transform
from engine.core.events import EventBus
from engine.ai_integration.history import Actor, HistoryEntry, HistoryLog
from engine.scene.game_object import GameObject
from engine.scene.scene import Scene

logger = logging.getLogger("ape.commands")


@dataclass
class CommandResult:
    """The outcome of one command.

    Attributes:
        success: Whether the command applied.
        message: Human-readable summary, or the reason for failure.
        data: Structured payload, e.g. the id of a created object. This is
            what an AI agent reads to chain its next call.
    """

    success: bool
    message: str = ""
    data: dict[str, Any] = field(default_factory=dict)

    @staticmethod
    def ok(message: str = "", **data: Any) -> "CommandResult":
        """Build a successful result."""
        return CommandResult(True, message, data)

    @staticmethod
    def fail(message: str) -> "CommandResult":
        """Build a failed result."""
        return CommandResult(False, message, {})

    def __bool__(self) -> bool:
        return self.success

    def __str__(self) -> str:
        return ("OK: " if self.success else "FAILED: ") + self.message


class SceneCommandExecutor:
    """Applies validated, undoable changes to the active scene.

    Args:
        scene: The scene to operate on. Swap with `set_scene` on scene load.
        registry: Component registry used to resolve type names.
        events: EventBus used to notify the editor UI of changes, so panels
            refresh without the executor importing any Qt code.
        history: Undo/redo log. One is created if not supplied.
    """

    def __init__(
        self,
        scene: Optional[Scene] = None,
        registry: Optional[ComponentRegistry] = None,
        events: Optional[EventBus] = None,
        history: Optional[HistoryLog] = None,
    ) -> None:
        self.scene = scene
        self.registry = registry or component_registry
        self.events = events or EventBus()
        self.history = history or HistoryLog()

    def set_scene(self, scene: Optional[Scene]) -> None:
        """Point the executor at a different scene and reset undo state."""
        self.scene = scene
        self.history.clear()

    # --- Lookup helpers ------------------------------------------------------

    def find_object(self, identifier: str) -> Optional[GameObject]:
        """Resolve a GameObject by id, falling back to name.

        Ids are preferred and unambiguous. Name lookup exists because a
        human (or an AI reading a scene listing) naturally says "Player",
        and forcing a uuid for every reference would make the tool API
        painful to use.
        """
        if self.scene is None or not identifier:
            return None
        found = self.scene.find_by_id(identifier)
        return found if found is not None else self.scene.find(identifier)

    def describe_scene(self) -> dict[str, Any]:
        """A structured summary of the scene, for the AI and the Hierarchy."""
        if self.scene is None:
            return {"scene": None, "objects": []}
        return {
            "scene": self.scene.name,
            "object_count": self.scene.object_count,
            "objects": [self._describe_object(o) for o in self.scene.root_objects],
        }

    def _describe_object(self, obj: GameObject) -> dict[str, Any]:
        return {
            "id": obj.object_id,
            "name": obj.name,
            "active": obj.active,
            "components": [type(c).__name__ for c in obj.components],
            "children": [self._describe_object(c) for c in obj.children],
        }

    # --- Object commands -----------------------------------------------------

    def create_object(
        self,
        name: str = "GameObject",
        parent: Optional[str] = None,
        actor: Actor = Actor.HUMAN,
    ) -> CommandResult:
        """Create a GameObject, optionally as a child of another."""
        if self.scene is None:
            return CommandResult.fail("No scene is open")

        parent_object = None
        if parent:
            parent_object = self.find_object(parent)
            if parent_object is None:
                return CommandResult.fail(f"Parent '{parent}' not found")

        obj = self.scene.create_object(name, parent_object)

        def undo() -> None:
            self.scene.destroy_object(obj)
            self.events.emit("scene_changed")

        def redo() -> None:
            self.scene.add_object(obj, parent_object)
            self.events.emit("scene_changed")

        self._record(f"Create '{name}'", undo, redo, actor)
        self.events.emit("scene_changed")
        return CommandResult.ok(f"Created '{name}'", object_id=obj.object_id, name=name)

    def delete_object(
        self, identifier: str, actor: Actor = Actor.HUMAN
    ) -> CommandResult:
        """Delete a GameObject and everything under it."""
        obj = self.find_object(identifier)
        if obj is None:
            return CommandResult.fail(f"Object '{identifier}' not found")

        # Serialize before destroying so undo can rebuild the whole subtree,
        # components and children included.
        snapshot = obj.to_dict()
        parent = obj.parent
        name = obj.name

        self.scene.destroy_object(obj)

        def undo() -> None:
            restored = GameObject.from_dict(snapshot, self.registry)
            self.scene.add_object(restored, parent)
            self.events.emit("scene_changed")

        def redo() -> None:
            target = self.find_object(snapshot["id"])
            if target is not None:
                self.scene.destroy_object(target)
            self.events.emit("scene_changed")

        self._record(f"Delete '{name}'", undo, redo, actor)
        self.events.emit("scene_changed")
        return CommandResult.ok(f"Deleted '{name}'")

    def rename_object(
        self, identifier: str, new_name: str, actor: Actor = Actor.HUMAN
    ) -> CommandResult:
        """Rename a GameObject."""
        obj = self.find_object(identifier)
        if obj is None:
            return CommandResult.fail(f"Object '{identifier}' not found")
        if not new_name:
            return CommandResult.fail("Name cannot be empty")

        old_name = obj.name
        obj.name = new_name

        self._record(
            f"Rename '{old_name}' to '{new_name}'",
            lambda: setattr(obj, "name", old_name),
            lambda: setattr(obj, "name", new_name),
            actor,
        )
        self.events.emit("scene_changed")
        return CommandResult.ok(f"Renamed to '{new_name}'", object_id=obj.object_id)

    def set_parent(
        self, identifier: str, parent: Optional[str], actor: Actor = Actor.HUMAN
    ) -> CommandResult:
        """Re-parent a GameObject, or make it a root object."""
        obj = self.find_object(identifier)
        if obj is None:
            return CommandResult.fail(f"Object '{identifier}' not found")

        new_parent = self.find_object(parent) if parent else None
        if parent and new_parent is None:
            return CommandResult.fail(f"Parent '{parent}' not found")

        old_parent = obj.parent
        try:
            if new_parent is None:
                obj.set_parent(None)
                self.scene.add_object(obj)
            else:
                obj.set_parent(new_parent)
        except ValueError as exc:
            # The cycle guard in GameObject; surfaced as a clean failure.
            return CommandResult.fail(str(exc))

        def undo() -> None:
            obj.set_parent(old_parent)
            if old_parent is None:
                self.scene.add_object(obj)
            self.events.emit("scene_changed")

        def redo() -> None:
            obj.set_parent(new_parent)
            if new_parent is None:
                self.scene.add_object(obj)
            self.events.emit("scene_changed")

        self._record(f"Re-parent '{obj.name}'", undo, redo, actor)
        self.events.emit("scene_changed")
        return CommandResult.ok(f"Re-parented '{obj.name}'")

    # --- Prefab commands -------------------------------------------------------
    #
    # A prefab is a GameObject template saved to disk (see
    # engine/scene/prefab.py). These two commands are the save/stamp-out
    # pair every other prefab-aware surface (the editor's Hierarchy
    # context menu, the Project panel, and the AI tools) is built on.

    def create_prefab(
        self,
        identifier: str,
        prefabs_directory: Path,
        name: Optional[str] = None,
        actor: Actor = Actor.HUMAN,
    ) -> CommandResult:
        """Save a GameObject as a reusable prefab template.

        This does not modify the scene -- creating a prefab is a pure
        export, so there is nothing to undo.
        """
        obj = self.find_object(identifier)
        if obj is None:
            return CommandResult.fail(f"Object '{identifier}' not found")

        from engine.scene.prefab import save_prefab

        target_name = name or obj.name
        path = save_prefab(obj, Path(prefabs_directory) / f"{target_name}.prefab")
        self.events.emit("prefabs_changed")
        return CommandResult.ok(f"Saved prefab '{target_name}'", path=str(path))

    def instantiate_prefab(
        self,
        prefab_path: Path,
        parent: Optional[str] = None,
        actor: Actor = Actor.HUMAN,
    ) -> CommandResult:
        """Instantiate a new GameObject from a saved prefab file."""
        if self.scene is None:
            return CommandResult.fail("No scene is open")

        from engine.scene.prefab import load_prefab

        try:
            obj = load_prefab(prefab_path, self.registry)
        except (FileNotFoundError, ValueError) as exc:
            return CommandResult.fail(str(exc))

        parent_object = self.find_object(parent) if parent else None
        if parent and parent_object is None:
            return CommandResult.fail(f"Parent '{parent}' not found")

        self.scene.add_object(obj, parent_object)

        def undo() -> None:
            self.scene.destroy_object(obj)
            self.events.emit("scene_changed")

        def redo() -> None:
            self.scene.add_object(obj, parent_object)
            self.events.emit("scene_changed")

        self._record(f"Instantiate prefab '{obj.name}'", undo, redo, actor)
        self.events.emit("scene_changed")
        return CommandResult.ok(f"Instantiated '{obj.name}'", object_id=obj.object_id)

    def set_active(
        self, identifier: str, active: bool, actor: Actor = Actor.HUMAN
    ) -> CommandResult:
        """Enable or disable a GameObject."""
        obj = self.find_object(identifier)
        if obj is None:
            return CommandResult.fail(f"Object '{identifier}' not found")

        previous = obj.active
        obj.active = active

        self._record(
            f"{'Enable' if active else 'Disable'} '{obj.name}'",
            lambda: setattr(obj, "active", previous),
            lambda: setattr(obj, "active", active),
            actor,
        )
        self.events.emit("scene_changed")
        return CommandResult.ok(f"Set '{obj.name}' active={active}")

    # --- Component commands ---------------------------------------------------

    def add_component(
        self, identifier: str, component_type: str, actor: Actor = Actor.HUMAN
    ) -> CommandResult:
        """Attach a component by registered type name."""
        obj = self.find_object(identifier)
        if obj is None:
            return CommandResult.fail(f"Object '{identifier}' not found")

        component_class = self.registry.try_get(component_type)
        if component_class is None:
            available = ", ".join(self.registry.all_names()[:10])
            return CommandResult.fail(
                f"Unknown component '{component_type}'. Available include: {available}"
            )
        if component_class is Transform:
            return CommandResult.fail("Every GameObject already has a Transform")

        try:
            component = component_class()
            obj.add_component(component)
        except Exception as exc:  # noqa: BLE001 -- user component constructors
            return CommandResult.fail(f"Could not create '{component_type}': {exc}")

        self._record(
            f"Add {component_type} to '{obj.name}'",
            lambda: obj.remove_component(component),
            lambda: obj.add_component(component),
            actor,
        )
        self.events.emit("scene_changed")
        return CommandResult.ok(
            f"Added {component_type} to '{obj.name}'",
            object_id=obj.object_id,
            component=component_type,
        )

    def remove_component(
        self, identifier: str, component_type: str, actor: Actor = Actor.HUMAN
    ) -> CommandResult:
        """Remove the first component of a given type."""
        obj = self.find_object(identifier)
        if obj is None:
            return CommandResult.fail(f"Object '{identifier}' not found")
        if component_type == "Transform":
            return CommandResult.fail("Transform cannot be removed")

        component = self._find_component(obj, component_type)
        if component is None:
            return CommandResult.fail(
                f"'{obj.name}' has no {component_type} component"
            )

        snapshot = component.to_dict()
        obj.remove_component(component)

        def undo() -> None:
            restored = self.registry.create(component_type)
            obj.add_component(restored)
            restored.apply_dict(snapshot)
            self.events.emit("scene_changed")

        def redo() -> None:
            existing = self._find_component(obj, component_type)
            if existing is not None:
                obj.remove_component(existing)
            self.events.emit("scene_changed")

        self._record(f"Remove {component_type} from '{obj.name}'", undo, redo, actor)
        self.events.emit("scene_changed")
        return CommandResult.ok(f"Removed {component_type} from '{obj.name}'")

    def set_property(
        self,
        identifier: str,
        component_type: str,
        property_name: str,
        value: Any,
        actor: Actor = Actor.HUMAN,
    ) -> CommandResult:
        """Set a serialized property on a component."""
        obj = self.find_object(identifier)
        if obj is None:
            return CommandResult.fail(f"Object '{identifier}' not found")

        component = self._find_component(obj, component_type)
        if component is None:
            return CommandResult.fail(f"'{obj.name}' has no {component_type}")

        if property_name not in component.serialized_fields:
            available = ", ".join(component.serialized_fields) or "none"
            return CommandResult.fail(
                f"{component_type} has no property '{property_name}'. "
                f"Available: {available}"
            )

        previous = component.get_property(property_name)
        try:
            component.set_property(property_name, value)
        except (ValueError, TypeError) as exc:
            return CommandResult.fail(
                f"Could not set {component_type}.{property_name}: {exc}"
            )

        new_value = component.get_property(property_name)

        self._record(
            f"Set {component_type}.{property_name} on '{obj.name}'",
            lambda: component.set_property(property_name, previous),
            lambda: component.set_property(property_name, new_value),
            actor,
        )
        self.events.emit("scene_changed")
        return CommandResult.ok(
            f"Set {component_type}.{property_name}",
            object_id=obj.object_id,
            value=str(new_value),
        )

    def get_properties(
        self, identifier: str, component_type: str
    ) -> CommandResult:
        """Read every serialized property of a component.

        A read-only query, so nothing is recorded in history.
        """
        obj = self.find_object(identifier)
        if obj is None:
            return CommandResult.fail(f"Object '{identifier}' not found")
        component = self._find_component(obj, component_type)
        if component is None:
            return CommandResult.fail(f"'{obj.name}' has no {component_type}")

        return CommandResult.ok(
            f"{component_type} on '{obj.name}'",
            properties={
                name: str(value) for name, value in component.list_properties().items()
            },
        )

    @staticmethod
    def _find_component(obj: GameObject, component_type: str) -> Optional[Component]:
        for component in obj.components:
            if type(component).__name__ == component_type:
                return component
        return None

    # --- Undo / redo -----------------------------------------------------------

    def undo(self) -> CommandResult:
        """Reverse the most recent change, whoever made it."""
        entry = self.history.undo()
        if entry is None:
            return CommandResult.fail("Nothing to undo")
        self.events.emit("scene_changed")
        return CommandResult.ok(f"Undid: {entry.description}")

    def redo(self) -> CommandResult:
        """Re-apply the most recently undone change."""
        entry = self.history.redo()
        if entry is None:
            return CommandResult.fail("Nothing to redo")
        self.events.emit("scene_changed")
        return CommandResult.ok(f"Redid: {entry.description}")

    def _record(self, description, undo, redo, actor: Actor) -> None:
        self.history.record(HistoryEntry(description, undo, redo, actor))
        logger.debug("[%s] %s", actor.value, description)
        self.events.emit("command_executed", description, actor)

    def __repr__(self) -> str:
        name = self.scene.name if self.scene else "none"
        return f"<SceneCommandExecutor scene='{name}'>"
