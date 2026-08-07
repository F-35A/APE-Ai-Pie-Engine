"""GameObject: the fundamental entity in a Scene.

A GameObject is a *container*. It has identity (id + name), an active flag,
a hierarchy position (parent + children), and a list of Components that
give it actual behavior. It has no gameplay logic of its own -- that always
lives in Components. This is the Unity model, kept deliberately intact.

    player = GameObject("Player")
    player.add_component(SpriteRenderer())
    player.add_component(Rigidbody2D())
    player.add_component(PlayerController())

Every GameObject is created with a `Transform` already attached, which
cannot be removed -- an object always has a position.
"""

from __future__ import annotations

import uuid
from typing import Any, Iterator, Optional, Type, TypeVar

from engine.components.component import Component
from engine.components.registry import ComponentRegistry, component_registry
from engine.components.transform import Transform

T = TypeVar("T", bound=Component)


class GameObject:
    """A named entity in a Scene, composed of Components.

    Attributes:
        name: Display name, shown in the Hierarchy panel. Not required to
            be unique -- `object_id` is the stable identifier.
        object_id: Stable unique identifier, persisted in scene files and
            used by the AI Integration Layer to target a specific object
            unambiguously even if two objects share a name.
        active: If False, this object and its children are skipped during
            update and render.
        parent: The GameObject containing this one, or None if it is a root.
        children: GameObjects contained by this one.
    """

    def __init__(self, name: str = "GameObject", object_id: str | None = None) -> None:
        self.name: str = name
        self.object_id: str = object_id or uuid.uuid4().hex
        self.active: bool = True
        self.parent: Optional["GameObject"] = None
        self.children: list["GameObject"] = []
        self.scene: Any = None  # set by Scene when added; typed loosely to avoid a cycle

        self._components: list[Component] = []
        self._destroyed: bool = False

        # Every GameObject always has a Transform.
        self.transform: Transform = Transform()
        self._attach(self.transform)

    # --- Active state -----------------------------------------------------

    @property
    def active_in_hierarchy(self) -> bool:
        """True only if this object and every ancestor is active."""
        if not self.active:
            return False
        if self.parent is None:
            return True
        return self.parent.active_in_hierarchy

    # --- Component management --------------------------------------------

    def add_component(self, component: Component) -> Component:
        """Attach a component instance to this GameObject.

        Raises:
            ValueError: If the component is already attached elsewhere, or
                if attempting to add a second Transform.
        """
        if component.game_object is not None:
            raise ValueError("Component is already attached to a GameObject")
        if isinstance(component, Transform):
            raise ValueError("A GameObject already has a Transform and cannot have another")
        self._attach(component)
        return component

    def _attach(self, component: Component) -> None:
        component.game_object = self
        self._components.append(component)
        component.on_add()

    def remove_component(self, component: Component) -> None:
        """Detach and destroy a component.

        Raises:
            ValueError: If asked to remove the Transform, which is required.
        """
        if isinstance(component, Transform):
            raise ValueError("Transform cannot be removed from a GameObject")
        if component not in self._components:
            return
        component.on_destroy()
        component.game_object = None
        self._components.remove(component)

    def remove_component_of_type(self, component_type: Type[Component]) -> bool:
        """Remove the first component matching `component_type`.

        Returns True if one was removed, False if none was found.
        """
        found = self.get_component(component_type)
        if found is None:
            return False
        self.remove_component(found)
        return True

    def replace_component(self, old: Component, new: Component) -> Component:
        """Swap `old` for `new` in place, keeping its position in the list.

        Used by script hot-reload: when a user edits a script, live
        instances of the old class are replaced with instances of the
        recompiled one. Order is preserved so draw/update order does not
        silently change when a user saves a file.

        Raises:
            ValueError: If `old` is not attached here, if `old` is the
                Transform, or if `new` is already attached elsewhere.
        """
        if isinstance(old, Transform):
            raise ValueError("Transform cannot be replaced")
        if old not in self._components:
            raise ValueError("That component is not attached to this GameObject")
        if new.game_object is not None:
            raise ValueError("The replacement component is already attached")

        index = self._components.index(old)
        old.on_destroy()
        old.game_object = None
        new.game_object = self
        self._components[index] = new
        new.on_add()
        return new

    def get_component(self, component_type: Type[T]) -> Optional[T]:
        """Return the first attached component of the given type, or None."""
        for component in self._components:
            if isinstance(component, component_type):
                return component
        return None

    def get_components(self, component_type: Type[T]) -> list[T]:
        """Return every attached component of the given type."""
        return [c for c in self._components if isinstance(c, component_type)]

    def get_component_in_children(self, component_type: Type[T]) -> Optional[T]:
        """Search this object then its descendants (depth-first) for a component."""
        found = self.get_component(component_type)
        if found is not None:
            return found
        for child in self.children:
            found = child.get_component_in_children(component_type)
            if found is not None:
                return found
        return None

    def get_component_in_parent(self, component_type: Type[T]) -> Optional[T]:
        """Search this object then its ancestors for a component.

        Used by child objects that need a setting defined on a parent --
        a Tilemap looking up its Grid's cell size, for instance -- without
        every child needing that reference wired in manually.
        """
        found = self.get_component(component_type)
        if found is not None:
            return found
        if self.parent is not None:
            return self.parent.get_component_in_parent(component_type)
        return None

    @property
    def components(self) -> tuple[Component, ...]:
        """All attached components, Transform first. Read-only view."""
        return tuple(self._components)

    # --- Hierarchy management ---------------------------------------------

    def add_child(self, child: "GameObject") -> None:
        """Make `child` a child of this GameObject.

        Raises:
            ValueError: If this would create a cycle (making an object a
                descendant of itself). Scene graphs must stay acyclic or
                world-space math would recurse forever.
        """
        if child is self:
            raise ValueError("A GameObject cannot be its own child")
        if child.is_ancestor_of(self):
            raise ValueError(
                f"Cannot parent '{self.name}' under its own descendant '{child.name}'"
            )
        if child.parent is not None:
            child.parent.children.remove(child)
        child.parent = self
        child.scene = self.scene
        self.children.append(child)

    def remove_child(self, child: "GameObject") -> None:
        """Detach `child`, making it a root object in the scene."""
        if child in self.children:
            self.children.remove(child)
            child.parent = None

    def set_parent(self, parent: Optional["GameObject"]) -> None:
        """Re-parent this object, or make it a root object if `parent` is None."""
        if parent is None:
            if self.parent is not None:
                self.parent.remove_child(self)
            return
        parent.add_child(self)

    def is_ancestor_of(self, other: "GameObject") -> bool:
        """True if `other` is this object or one of its descendants."""
        if other is self:
            return True
        return any(child.is_ancestor_of(other) for child in self.children)

    def find_child(self, name: str, recursive: bool = True) -> Optional["GameObject"]:
        """Find a descendant by name, depth-first. Returns None if not found."""
        for child in self.children:
            if child.name == name:
                return child
            if recursive:
                found = child.find_child(name, recursive=True)
                if found is not None:
                    return found
        return None

    def iter_hierarchy(self) -> Iterator["GameObject"]:
        """Yield this object and every descendant, depth-first."""
        yield self
        for child in self.children:
            yield from child.iter_hierarchy()

    # --- Lifecycle --------------------------------------------------------

    def awake(self) -> None:
        """Call `on_awake()` on any active component that hasn't woken yet.

        `Scene.start()` calls this across every root object *before*
        calling `start()` on any of them -- see `Component`'s module
        docstring for why that ordering matters. Also called lazily from
        `update()` for objects that didn't exist during that initial
        sweep (e.g. a prefab instantiated at runtime), so "my own
        `on_awake` before my own `start`" holds for every object
        regardless of when it was created, even though the *scene-wide*
        all-Awake-then-all-Start guarantee only applies to objects present
        when the scene first became active.
        """
        if not self.active_in_hierarchy:
            return
        for component in list(self._components):
            if component.enabled and not component._awoken:
                component._awoken = True
                component.on_awake()
        for child in list(self.children):
            child.awake()

    def start(self) -> None:
        """Call `start()` on any active component that hasn't started yet."""
        if not self.active_in_hierarchy:
            return
        for component in list(self._components):
            if component.enabled and not component._started:
                component._started = True
                component.start()
        for child in list(self.children):
            child.start()

    def update(self, delta_time: float) -> None:
        """Update this object's components, then its children."""
        if not self.active_in_hierarchy:
            return
        for component in list(self._components):
            if component.enabled:
                if not component._awoken:
                    component._awoken = True
                    component.on_awake()
                if not component._started:
                    component._started = True
                    component.start()
                component.update(delta_time)
        for child in list(self.children):
            child.update(delta_time)

    def fixed_update(self, fixed_delta_time: float) -> None:
        """Fixed-step update for this object's components, then its children."""
        if not self.active_in_hierarchy:
            return
        for component in list(self._components):
            if component.enabled:
                component.fixed_update(fixed_delta_time)
        for child in list(self.children):
            child.fixed_update(fixed_delta_time)

    def destroy(self) -> None:
        """Destroy this GameObject, its components, and all its children."""
        if self._destroyed:
            return
        self._destroyed = True
        for child in list(self.children):
            child.destroy()
        self.children.clear()
        for component in list(self._components):
            component.on_destroy()
            component.game_object = None
        self._components.clear()
        if self.parent is not None:
            self.parent.remove_child(self)
        if self.scene is not None:
            self.scene.remove_root_object(self)

    @property
    def destroyed(self) -> bool:
        """Whether this GameObject has been destroyed."""
        return self._destroyed

    # --- Serialization ----------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Serialize this GameObject and its subtree to a JSON-safe dict."""
        return {
            "id": self.object_id,
            "name": self.name,
            "active": self.active,
            "components": [c.to_dict() for c in self._components],
            "children": [c.to_dict() for c in self.children],
        }

    @classmethod
    def from_dict(
        cls,
        data: dict[str, Any],
        registry: ComponentRegistry | None = None,
    ) -> "GameObject":
        """Rebuild a GameObject (and its subtree) from serialized data.

        Components whose type is not registered are skipped with the rest
        of the object still loading. A missing user script shouldn't make
        an entire scene unopenable -- the editor Console reports it instead.
        """
        registry = registry or component_registry
        obj = cls(name=data.get("name", "GameObject"), object_id=data.get("id"))
        obj.active = bool(data.get("active", True))

        for component_data in data.get("components", []):
            type_name = component_data.get("type")
            if type_name == "Transform":
                obj.transform.apply_dict(component_data)
                continue
            component_type = registry.try_get(type_name)
            if component_type is None:
                continue
            component = component_type()
            obj.add_component(component)
            component.apply_dict(component_data)

        for child_data in data.get("children", []):
            obj.add_child(cls.from_dict(child_data, registry))

        return obj

    def __repr__(self) -> str:
        return f"<GameObject '{self.name}' ({len(self._components)} components)>"
