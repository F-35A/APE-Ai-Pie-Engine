"""Base class for all Components.

A `Component` adds behavior and/or data to a `GameObject`. This mirrors
Unity's MonoBehaviour model: users subclass `Component` and override the
lifecycle hooks they care about.

    class PlayerController(Component):
        speed: float = 200.0
        serialized_fields = ("speed",)

        def start(self) -> None:
            self.rigidbody = self.get_component(Rigidbody2D)

        def update(self, delta_time: float) -> None:
            ...

Lifecycle order:
    on_add        -- immediately when attached to a GameObject
    on_awake      -- once, before any Start in the scene runs (see below)
    start         -- once, on the first frame the component is active
    update        -- every frame, variable delta_time
    fixed_update  -- every fixed physics step (default 60Hz)
    on_destroy    -- when the component or its GameObject is destroyed

Awake vs. Start -- why both exist
------------------------------------
`Scene.start()` runs `on_awake` on **every** component in the scene before
running `start` on **any** of them (Unity's same two-phase guarantee, kept
for the same reason Unity has it). A scene's root objects have no defined
processing order relative to each other, so a "manager" object that other
objects' `start`/`update` depend on being ready might not have run its own
`start` yet when they need it.

Concretely, this was found the hard way building a real game with this
engine: a GameManager component loaded persisted state (lives, score) in
`start`. On a level's first frame, a PlayerController object's `update`
(which lazily triggers its own `start` on first call) ran *before* the
GameManager object's own `start` had fired, called a method on
GameManager that correctly decremented `lives` -- and then, moments later
in that same frame, GameManager's own long-deferred `start` finally ran
and *overwrote* `lives` back to the fresh-run default, silently
discarding the damage that had just been applied. Moving the
state-loading into `on_awake` fixed it: every object's `on_awake` is
guaranteed to complete, scene-wide, before any object's `start` (and
therefore before any `update`) runs at all.

Use `on_awake` for "this must be ready before anything else in the scene
touches it" initialization (loading persisted state, caching a reference
other scripts will look up). Use `start` for everything else, including
anything that itself depends on *other* objects' `on_awake` having
already run (e.g. `get_component` on a sibling that sets itself up in
`on_awake`) -- that ordering (all Awake, then all Start) is exactly what
makes `start` safe for inter-object setup that `on_awake` is not.

Property reflection (`serialized_fields`, `get_property`, `set_property`)
exists on the base class rather than only in the editor, because three
separate consumers need it: scene serialization, the Inspector panel, and
the AI Integration Layer's `SetProperty` tool. Defining it once here means
a user-authored component automatically works in all three without extra
code -- and specifically, an AI agent can inspect and modify a component a
user wrote yesterday without the engine knowing anything about it in advance.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Optional, Type, TypeVar

from engine.math.vector2 import Vector2

if TYPE_CHECKING:  # avoids a circular import at runtime
    from engine.scene.game_object import GameObject

T = TypeVar("T", bound="Component")


class Component:
    """Base class for everything attachable to a `GameObject`.

    Attributes:
        game_object: The GameObject this component is attached to. Set by
            `GameObject.add_component`; None before attachment.
        enabled: If False, `update`/`fixed_update` are skipped for this
            component (but it stays attached and serialized).
    """

    #: Names of instance attributes saved to scene files, shown in the
    #: Inspector, and exposed to the AI Integration Layer. Subclasses
    #: override this. Keep it explicit rather than auto-detecting all
    #: attributes, so internal/cached state isn't accidentally persisted.
    serialized_fields: tuple[str, ...] = ()

    def __init__(self) -> None:
        self.game_object: Optional["GameObject"] = None
        self.enabled: bool = True
        self._started: bool = False
        self._awoken: bool = False

    # --- Lifecycle hooks (override in subclasses) ------------------------

    def on_add(self) -> None:
        """Called immediately after this component is attached."""

    def on_awake(self) -> None:
        """Called once, before any component's `start` runs in this scene.

        See the module docstring for why this exists and when to use it
        instead of `start`.
        """

    def start(self) -> None:
        """Called once, before this component's first `update`."""

    def update(self, delta_time: float) -> None:
        """Called every frame with seconds since the last frame."""

    def fixed_update(self, fixed_delta_time: float) -> None:
        """Called every fixed physics step (default 1/60s)."""

    def on_destroy(self) -> None:
        """Called when this component or its GameObject is destroyed."""

    # --- Physics hooks (override in subclasses) --------------------------
    #
    # Called by PhysicsWorld on every component of a colliding GameObject.
    # "Collision" means the two bodies physically pushed each other apart;
    # "trigger" means one collider has `is_trigger = True`, so overlap is
    # detected and reported but no physical response happens. Triggers are
    # how beginners build pickups, checkpoints, and damage zones.

    def on_collision_enter(self, collision: Any) -> None:
        """Called on the first fixed step two colliders touch."""

    def on_collision_stay(self, collision: Any) -> None:
        """Called every fixed step two colliders remain touching."""

    def on_collision_exit(self, collision: Any) -> None:
        """Called on the fixed step two colliders stop touching."""

    def on_trigger_enter(self, other: Any) -> None:
        """Called when a trigger overlap begins. `other` is the Collider2D."""

    def on_trigger_stay(self, other: Any) -> None:
        """Called every fixed step a trigger overlap continues."""

    def on_trigger_exit(self, other: Any) -> None:
        """Called when a trigger overlap ends."""

    # --- UI hook (override in subclasses) ---------------------------------

    def on_click(self) -> None:
        """Called by UISystem when a sibling Button is clicked."""

    # --- Convenience accessors -------------------------------------------

    @property
    def transform(self) -> Any:
        """Shortcut to this component's GameObject's Transform."""
        if self.game_object is None:
            return None
        return self.game_object.transform

    def get_component(self, component_type: Type[T]) -> Optional[T]:
        """Find a sibling component of the given type, like Unity's GetComponent."""
        if self.game_object is None:
            return None
        return self.game_object.get_component(component_type)

    def get_component_in_parent(self, component_type: Type[T]) -> Optional[T]:
        """Find a component on this object or an ancestor of it."""
        if self.game_object is None:
            return None
        return self.game_object.get_component_in_parent(component_type)

    # --- Property reflection (Inspector / serialization / AI layer) ------

    def get_property(self, name: str) -> Any:
        """Read a serialized property by name.

        Raises:
            AttributeError: If `name` is not one of `serialized_fields`.
                Restricting to declared fields (rather than any attribute)
                keeps the AI layer and Inspector from poking at internals.
        """
        if name not in self.serialized_fields:
            raise AttributeError(
                f"'{type(self).__name__}' has no serialized property '{name}'"
            )
        return getattr(self, name)

    def set_property(self, name: str, value: Any) -> None:
        """Write a serialized property by name, coercing to the declared type.

        Coercion uses the *current* value's type as the target, so
        `set_property("position", [3, 4])` on a Vector2 field produces a
        Vector2, and `set_property("speed", "5")` produces a float. This
        matters because JSON scene files and AI tool calls both deliver
        plain primitives, not engine types.
        """
        if name not in self.serialized_fields:
            raise AttributeError(
                f"'{type(self).__name__}' has no serialized property '{name}'"
            )
        current = getattr(self, name, None)
        setattr(self, name, self._coerce(value, current))

    @staticmethod
    def _coerce(value: Any, current: Any) -> Any:
        """Convert `value` to match the type of `current`, where sensible."""
        if isinstance(current, Vector2):
            return Vector2.from_any(value)
        if isinstance(current, bool):
            return bool(value)
        if isinstance(current, int) and not isinstance(current, bool):
            return int(value)
        if isinstance(current, float):
            return float(value)
        return value

    def list_properties(self) -> dict[str, Any]:
        """Return every serialized property as a name -> value dict."""
        return {name: getattr(self, name) for name in self.serialized_fields}

    # --- Serialization ----------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        """Serialize this component to a JSON-safe dict."""
        properties: dict[str, Any] = {}
        for name in self.serialized_fields:
            value = getattr(self, name)
            properties[name] = value.to_list() if isinstance(value, Vector2) else value
        return {
            "type": type(self).__name__,
            "enabled": self.enabled,
            "properties": properties,
        }

    def apply_dict(self, data: dict[str, Any]) -> None:
        """Populate this component from a serialized dict.

        Unknown property names are ignored rather than raising, so a scene
        file saved by a newer engine version (or a component whose fields
        were renamed) still loads instead of breaking the whole project.
        """
        self.enabled = bool(data.get("enabled", True))
        for name, value in data.get("properties", {}).items():
            if name in self.serialized_fields:
                self.set_property(name, value)

    def __repr__(self) -> str:
        owner = self.game_object.name if self.game_object else "<detached>"
        return f"<{type(self).__name__} on '{owner}'>"
