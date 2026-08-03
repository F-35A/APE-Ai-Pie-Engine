"""Rigidbody2D: makes a GameObject move under physics.

A GameObject with a Collider2D but no Rigidbody2D is **static** geometry --
walls, floors, platforms. Adding a Rigidbody2D makes it move.

No angular velocity in v1
-------------------------
Bodies have linear velocity only; collisions do not induce spin. This
pairs with the axis-aligned box decision in `collider2d.py`: torque without
rotated colliders would make sprites visibly spin while their hitboxes did
not, which is worse than no rotation at all. Users who want rotation can
still set `transform.rotation` from a script -- it just isn't simulated.

For platformers, top-down games, and arcade games -- the templates this
engine ships -- linear-only physics is what's wanted anyway. Simulated spin
mostly produces characters that fall over.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from engine.components.component import Component
from engine.components.registry import component_registry
from engine.math.vector2 import Vector2

#: Default downward acceleration, in world units per second squared.
#: Tuned for a world where 1 unit is roughly one character-width, which
#: makes ~20 feel right rather than the real-world 9.81.
DEFAULT_GRAVITY = Vector2(0.0, -20.0)


class BodyType(str, Enum):
    """How a Rigidbody2D participates in the simulation.

    Values are strings so scene files and AI tool calls read as
    `"dynamic"` rather than an opaque integer.
    """

    #: Moved by forces, gravity, and collisions. The normal choice.
    DYNAMIC = "dynamic"
    #: Moved only by script (via `velocity` or the Transform). Pushes
    #: dynamic bodies but is never pushed back. Used for moving platforms
    #: and elevators, which must not be shoved off course by the player.
    KINEMATIC = "kinematic"
    #: Never moves. Equivalent to a collider with no Rigidbody2D, but
    #: available explicitly so the Inspector can express it.
    STATIC = "static"

    @staticmethod
    def from_any(value: "BodyType | str") -> "BodyType":
        """Coerce a string or BodyType into a BodyType."""
        if isinstance(value, BodyType):
            return value
        try:
            return BodyType(str(value).lower())
        except ValueError as exc:
            raise ValueError(f"Unknown body type '{value}'") from exc


@component_registry.register
class Rigidbody2D(Component):
    """Gives a GameObject velocity, mass, and physical collision response.

    Attributes:
        body_type: Dynamic, kinematic, or static.
        velocity: Current linear velocity, in world units per second.
        mass: Mass in arbitrary units. Heavier bodies are pushed less.
        gravity_scale: Multiplier on world gravity. 0 disables gravity for
            this body -- the usual setting for top-down games.
        drag: Linear damping per second, 0 for none. Slows a body over time.
        freeze_x / freeze_y: Lock movement on an axis. Useful for
            side-scrollers and rail-based movement.
    """

    serialized_fields = (
        "body_type",
        "mass",
        "gravity_scale",
        "drag",
        "freeze_x",
        "freeze_y",
    )

    def __init__(
        self,
        body_type: BodyType | str = BodyType.DYNAMIC,
        mass: float = 1.0,
        gravity_scale: float = 1.0,
        drag: float = 0.0,
    ) -> None:
        super().__init__()
        self.body_type: BodyType = BodyType.from_any(body_type)
        self.mass: float = mass
        self.gravity_scale: float = gravity_scale
        self.drag: float = drag
        self.freeze_x: bool = False
        self.freeze_y: bool = False

        self.velocity: Vector2 = Vector2.zero()
        self._accumulated_force: Vector2 = Vector2.zero()

    # --- Mass ---------------------------------------------------------------

    @property
    def is_dynamic(self) -> bool:
        """Whether this body is moved by the simulation."""
        return self.body_type is BodyType.DYNAMIC

    @property
    def inverse_mass(self) -> float:
        """1/mass for dynamic bodies, 0 for everything else.

        Using inverse mass makes "infinitely heavy" (static and kinematic
        bodies) fall out as simply 0, which removes every special case and
        divide-by-zero check from the impulse solver.
        """
        if not self.is_dynamic or self.mass <= 0.0:
            return 0.0
        return 1.0 / self.mass

    # --- Forces -------------------------------------------------------------

    def add_force(self, force: Vector2) -> None:
        """Queue a force, applied on the next physics step.

        Forces are mass-dependent: the same force accelerates a heavy body
        less than a light one.
        """
        self._accumulated_force = self._accumulated_force + force

    def add_impulse(self, impulse: Vector2) -> None:
        """Apply an instantaneous change in momentum.

        This is what a jump should use: an impulse changes velocity
        immediately, rather than ramping up over the following frames.
        """
        if not self.is_dynamic:
            return
        self.velocity = self.velocity + impulse * self.inverse_mass

    def move_position(self, position: Vector2) -> None:
        """Teleport the body, clearing velocity.

        Use for respawns and level transitions, where carrying momentum
        across the jump would be wrong.
        """
        if self.transform is not None:
            self.transform.set_world_position(position)
        self.velocity = Vector2.zero()

    # --- Integration (called by PhysicsWorld) --------------------------------

    def integrate(self, gravity: Vector2, fixed_delta_time: float) -> None:
        """Advance velocity and position by one fixed step.

        Uses semi-implicit Euler (velocity updated before position), which
        is stable under gravity at fixed timesteps, unlike explicit Euler.

        Kinematic bodies skip gravity, forces, and drag, but **do** move by
        their velocity -- that is exactly what makes a moving platform or
        elevator work: driven entirely by script, unaffected by the world,
        yet still able to travel and push dynamic bodies.
        """
        if self.body_type is BodyType.STATIC:
            self._accumulated_force = Vector2.zero()
            return

        if self.is_dynamic:
            acceleration = (
                gravity * self.gravity_scale
                + self._accumulated_force * self.inverse_mass
            )
            self.velocity = self.velocity + acceleration * fixed_delta_time

            if self.drag > 0.0:
                damping = max(0.0, 1.0 - self.drag * fixed_delta_time)
                self.velocity = self.velocity * damping

        if self.freeze_x:
            self.velocity = Vector2(0.0, self.velocity.y)
        if self.freeze_y:
            self.velocity = Vector2(self.velocity.x, 0.0)

        if self.transform is not None:
            self.transform.set_world_position(
                self.transform.world_position + self.velocity * fixed_delta_time
            )

        self._accumulated_force = Vector2.zero()

    # --- Serialization -------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data["properties"]["body_type"] = self.body_type.value
        return data

    def set_property(self, name: str, value: Any) -> None:
        if name == "body_type":
            self.body_type = BodyType.from_any(value)
            return
        super().set_property(name, value)

    def __repr__(self) -> str:
        return f"<Rigidbody2D {self.body_type.value} mass={self.mass}>"
