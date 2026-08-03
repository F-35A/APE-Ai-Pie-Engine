"""2D collision shapes.

Two shapes in v1: axis-aligned boxes and circles. That covers the
overwhelming majority of 2D games (platformers, top-down, arcade) and keeps
the narrow-phase to three well-understood cases instead of a general convex
solver.

Rotation limitation
-------------------
`BoxCollider2D` is **axis-aligned**: a GameObject's rotation affects how its
sprite is drawn but not how its box collides. Supporting rotated boxes means
implementing SAT with contact manifolds, which roughly triples the physics
code and introduces a whole class of tunnelling and jitter bugs.

This is a deliberate v1 tradeoff, not an oversight: for the target games,
axis-aligned boxes are what you actually want (a rotating platformer player
whose hitbox spins is a bug, not a feature), and `CircleCollider2D` already
handles rotation correctly since a circle is rotationally symmetric. Rotated
boxes can be added later behind the same `Collider2D` interface without
touching gameplay code.
"""

from __future__ import annotations

from typing import Any, Optional

from engine.components.component import Component
from engine.components.registry import component_registry
from engine.math.vector2 import Vector2


class Bounds:
    """An axis-aligned bounding box in world space.

    Used for broad-phase rejection regardless of the underlying shape.
    """

    def __init__(self, center: Vector2, half_extents: Vector2) -> None:
        self.center = center
        self.half_extents = half_extents

    @property
    def min(self) -> Vector2:
        """Bottom-left corner."""
        return self.center - self.half_extents

    @property
    def max(self) -> Vector2:
        """Top-right corner."""
        return self.center + self.half_extents

    def overlaps(self, other: "Bounds") -> bool:
        """Whether two boxes overlap on both axes."""
        return (
            abs(self.center.x - other.center.x)
            <= self.half_extents.x + other.half_extents.x
            and abs(self.center.y - other.center.y)
            <= self.half_extents.y + other.half_extents.y
        )

    def contains(self, point: Vector2) -> bool:
        """Whether a world-space point falls inside this box."""
        return (
            abs(point.x - self.center.x) <= self.half_extents.x
            and abs(point.y - self.center.y) <= self.half_extents.y
        )

    def __repr__(self) -> str:
        return f"<Bounds center=({self.center.x:.2f}, {self.center.y:.2f})>"


class Collider2D(Component):
    """Base class for collision shapes.

    Attributes:
        offset: Local offset from the GameObject's position, in world units.
            Lets a collider sit somewhere other than the sprite's center --
            e.g. a character whose feet, not middle, should touch the ground.
        is_trigger: If True, overlaps are detected and reported but produce
            no physical response. Used for pickups, checkpoints, and zones.
        restitution: Bounciness, 0 (no bounce) to 1 (perfectly elastic).
        friction: Surface friction, 0 (ice) to 1 (grippy).
    """

    serialized_fields = ("offset", "is_trigger", "restitution", "friction")

    def __init__(
        self,
        offset: Vector2 | None = None,
        is_trigger: bool = False,
        restitution: float = 0.0,
        friction: float = 0.2,
    ) -> None:
        super().__init__()
        self.offset: Vector2 = offset if offset is not None else Vector2.zero()
        self.is_trigger: bool = is_trigger
        self.restitution: float = restitution
        self.friction: float = friction

    @property
    def world_center(self) -> Vector2:
        """This collider's center in world space, including its offset."""
        if self.transform is None:
            return self.offset
        scale = self.transform.world_scale
        return self.transform.world_position + Vector2(
            self.offset.x * scale.x, self.offset.y * scale.y
        )

    @property
    def bounds(self) -> Bounds:
        """Axis-aligned world bounds, used for broad-phase rejection."""
        raise NotImplementedError

    @property
    def rigidbody(self) -> Optional[Any]:
        """The Rigidbody2D on this GameObject, if any.

        A collider with no Rigidbody2D is treated as static geometry: other
        bodies collide with it, but it never moves. This is how walls,
        floors, and platforms are built -- no extra component required.
        """
        from engine.components.rigidbody2d import Rigidbody2D

        return self.get_component(Rigidbody2D)

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data["properties"]["offset"] = self.offset.to_list()
        return data


@component_registry.register
class BoxCollider2D(Collider2D):
    """An axis-aligned rectangular collider.

    Attributes:
        size: Width and height in world units, before the Transform's scale.
    """

    serialized_fields = Collider2D.serialized_fields + ("size",)

    def __init__(
        self,
        size: Vector2 | None = None,
        offset: Vector2 | None = None,
        is_trigger: bool = False,
        restitution: float = 0.0,
        friction: float = 0.2,
    ) -> None:
        super().__init__(offset, is_trigger, restitution, friction)
        self.size: Vector2 = size if size is not None else Vector2.one()

    @property
    def half_extents(self) -> Vector2:
        """Half the collider's world-space size, scale included."""
        scale = self.transform.world_scale if self.transform else Vector2.one()
        return Vector2(
            abs(self.size.x * scale.x) * 0.5, abs(self.size.y * scale.y) * 0.5
        )

    @property
    def bounds(self) -> Bounds:
        return Bounds(self.world_center, self.half_extents)

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data["properties"]["size"] = self.size.to_list()
        return data

    def __repr__(self) -> str:
        return f"<BoxCollider2D size=({self.size.x}, {self.size.y})>"


@component_registry.register
class CircleCollider2D(Collider2D):
    """A circular collider.

    Attributes:
        radius: Radius in world units, before the Transform's scale.
    """

    serialized_fields = Collider2D.serialized_fields + ("radius",)

    def __init__(
        self,
        radius: float = 0.5,
        offset: Vector2 | None = None,
        is_trigger: bool = False,
        restitution: float = 0.0,
        friction: float = 0.2,
    ) -> None:
        super().__init__(offset, is_trigger, restitution, friction)
        self.radius: float = radius

    @property
    def world_radius(self) -> float:
        """Radius in world units, scale included.

        Non-uniform scale uses the larger axis, since a true ellipse
        collider is out of scope for v1.
        """
        scale = self.transform.world_scale if self.transform else Vector2.one()
        return self.radius * max(abs(scale.x), abs(scale.y))

    @property
    def bounds(self) -> Bounds:
        radius = self.world_radius
        return Bounds(self.world_center, Vector2(radius, radius))

    def __repr__(self) -> str:
        return f"<CircleCollider2D radius={self.radius}>"
