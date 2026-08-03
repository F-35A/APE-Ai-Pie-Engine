"""Narrow-phase collision detection.

Supported shape pairs: box-box, circle-circle, box-circle, and
tilemap-vs-(box|circle). Each detector returns a `Contact` describing how
to separate the pair, or None if they do not overlap.

Contact convention
------------------
`normal` always points **from A toward B**, and `penetration` is always
positive. Fixing that convention in one place means the solver never has to
reason about argument order -- a classic source of "objects fly apart in
one direction but sink in the other" bugs.

Geometry vs. identity
----------------------
Box-box and box-circle overlap math is factored into pure functions
(`_box_vs_box_geometry`, `_box_vs_circle_geometry`) that take plain
center/extent values rather than `Collider2D` instances. `TilemapCollider2D`
reuses these same functions against individual solid cells -- it has no
`Collider2D` of its own per cell (spawning one per painted tile would flood
the Hierarchy), so the geometry has to work from raw numbers while the
resulting `Contact` still references the real `TilemapCollider2D` component
for identity, mass, friction, and restitution.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Optional

from engine.components.collider2d import BoxCollider2D, CircleCollider2D, Collider2D
from engine.components.tilemap_collider2d import TilemapCollider2D
from engine.math.vector2 import Vector2


@dataclass
class Contact:
    """A detected overlap between two colliders.

    Attributes:
        collider_a: The first collider.
        collider_b: The second collider.
        normal: Unit vector pointing from A toward B, along the axis of
            least penetration.
        penetration: How deeply the two overlap, in world units. Always > 0.
        point: Approximate world-space contact point, for effects and
            gameplay code that needs to know *where* a hit happened.
    """

    collider_a: Collider2D
    collider_b: Collider2D
    normal: Vector2
    penetration: float
    point: Vector2

    @property
    def pair_key(self) -> tuple[int, int]:
        """A stable identifier for this collider pair.

        Order-independent, so enter/stay/exit tracking sees A-B and B-A as
        the same ongoing contact rather than two separate ones.
        """
        first, second = id(self.collider_a), id(self.collider_b)
        return (first, second) if first < second else (second, first)

    def flipped(self) -> "Contact":
        """The same contact viewed from B's perspective."""
        return Contact(
            collider_a=self.collider_b,
            collider_b=self.collider_a,
            normal=-self.normal,
            penetration=self.penetration,
            point=self.point,
        )


class Collision:
    """What a component receives in `on_collision_enter` and friends.

    Attributes:
        collider: The *other* collider involved.
        game_object: The other GameObject, for convenience.
        normal: Direction pointing from this object toward the other.
        point: Approximate world-space contact point.
        relative_velocity: How fast the two were closing, for impact effects.
    """

    def __init__(
        self,
        collider: Collider2D,
        normal: Vector2,
        point: Vector2,
        relative_velocity: Vector2,
    ) -> None:
        self.collider = collider
        self.game_object = collider.game_object
        self.normal = normal
        self.point = point
        self.relative_velocity = relative_velocity

    @property
    def impact_speed(self) -> float:
        """Closing speed along the contact normal. Useful for damage."""
        return abs(self.relative_velocity.dot(self.normal))

    def __repr__(self) -> str:
        name = self.game_object.name if self.game_object else "<none>"
        return f"<Collision with '{name}'>"


@dataclass
class _Geometry:
    """Pure overlap result: normal (A -> B), penetration, contact point."""

    normal: Vector2
    penetration: float
    point: Vector2


def detect(a: Collider2D, b: Collider2D) -> Optional[Contact]:
    """Test two colliders, dispatching on their shapes.

    Returns None if they do not overlap or the shape pair is unsupported
    (e.g. two TilemapCollider2D objects -- both are static, so
    `PhysicsWorld` never asks about that pair in the first place).
    """
    if isinstance(a, TilemapCollider2D) and isinstance(b, BoxCollider2D):
        return _tilemap_vs_box(a, b)
    if isinstance(a, BoxCollider2D) and isinstance(b, TilemapCollider2D):
        contact = _tilemap_vs_box(b, a)
        return contact.flipped() if contact else None
    if isinstance(a, TilemapCollider2D) and isinstance(b, CircleCollider2D):
        return _tilemap_vs_circle(a, b)
    if isinstance(a, CircleCollider2D) and isinstance(b, TilemapCollider2D):
        contact = _tilemap_vs_circle(b, a)
        return contact.flipped() if contact else None

    if isinstance(a, BoxCollider2D) and isinstance(b, BoxCollider2D):
        return _box_box(a, b)
    if isinstance(a, CircleCollider2D) and isinstance(b, CircleCollider2D):
        return _circle_circle(a, b)
    if isinstance(a, BoxCollider2D) and isinstance(b, CircleCollider2D):
        return _box_circle(a, b)
    if isinstance(a, CircleCollider2D) and isinstance(b, BoxCollider2D):
        contact = _box_circle(b, a)
        return contact.flipped() if contact else None
    return None


# --- Pure geometry (no Collider2D dependency) --------------------------------


def _box_vs_box_geometry(
    center_a: Vector2, half_a: Vector2, center_b: Vector2, half_b: Vector2
) -> Optional[_Geometry]:
    """Axis-aligned box overlap, separating along the shallower axis."""
    delta = center_b - center_a
    combined = half_a + half_b

    overlap_x = combined.x - abs(delta.x)
    if overlap_x <= 0:
        return None
    overlap_y = combined.y - abs(delta.y)
    if overlap_y <= 0:
        return None

    # Push out along whichever axis needs the least movement, otherwise a
    # body walking along a floor would occasionally be ejected sideways.
    if overlap_x < overlap_y:
        normal = Vector2(1.0 if delta.x >= 0 else -1.0, 0.0)
        penetration = overlap_x
    else:
        normal = Vector2(0.0, 1.0 if delta.y >= 0 else -1.0)
        penetration = overlap_y

    point = (center_a + center_b) * 0.5
    return _Geometry(normal, penetration, point)


def _box_vs_circle_geometry(
    box_center: Vector2, box_half: Vector2, circle_center: Vector2, radius: float
) -> Optional[_Geometry]:
    """Box vs circle, via the closest point on the box to the circle center."""
    delta = circle_center - box_center
    closest = Vector2(
        max(-box_half.x, min(delta.x, box_half.x)),
        max(-box_half.y, min(delta.y, box_half.y)),
    )

    inside = closest.approximately(delta)
    if inside:
        # Circle center is within the box: push out the nearest face.
        if box_half.x - abs(delta.x) < box_half.y - abs(delta.y):
            closest = Vector2(box_half.x if delta.x >= 0 else -box_half.x, delta.y)
        else:
            closest = Vector2(delta.x, box_half.y if delta.y >= 0 else -box_half.y)

    offset = delta - closest
    distance_squared = offset.sqr_magnitude

    if not inside and distance_squared >= radius * radius:
        return None

    distance = math.sqrt(distance_squared)
    if distance == 0.0:
        normal = Vector2.up()
        penetration = radius
    else:
        normal = offset / distance
        penetration = radius - distance if not inside else radius + distance

    if inside:
        normal = -normal if normal.sqr_magnitude > 0 else Vector2.up()

    return _Geometry(normal, penetration, box_center + closest)


# --- Real-collider wrappers ---------------------------------------------------


def _box_box(a: BoxCollider2D, b: BoxCollider2D) -> Optional[Contact]:
    geometry = _box_vs_box_geometry(a.world_center, a.half_extents, b.world_center, b.half_extents)
    if geometry is None:
        return None
    return Contact(a, b, geometry.normal, geometry.penetration, geometry.point)


def _circle_circle(a: CircleCollider2D, b: CircleCollider2D) -> Optional[Contact]:
    """Circle overlap: compare center distance against summed radii."""
    delta = b.world_center - a.world_center
    radius_sum = a.world_radius + b.world_radius
    distance_squared = delta.sqr_magnitude

    if distance_squared >= radius_sum * radius_sum:
        return None

    distance = math.sqrt(distance_squared)
    if distance == 0.0:
        # Perfectly concentric: no meaningful direction exists, so pick one
        # deterministically rather than dividing by zero.
        normal = Vector2.right()
        penetration = radius_sum
    else:
        normal = delta / distance
        penetration = radius_sum - distance

    point = a.world_center + normal * a.world_radius
    return Contact(a, b, normal, penetration, point)


def _box_circle(box: BoxCollider2D, circle: CircleCollider2D) -> Optional[Contact]:
    geometry = _box_vs_circle_geometry(
        box.world_center, box.half_extents, circle.world_center, circle.world_radius
    )
    if geometry is None:
        return None
    return Contact(box, circle, geometry.normal, geometry.penetration, geometry.point)


# --- Tilemap wrappers ----------------------------------------------------------
#
# A TilemapCollider2D has no per-cell Collider2D of its own, so these pick
# the single most-deeply-penetrating solid cell and build a Contact whose
# collider_a is the TilemapCollider2D itself (see module docstring).


def _tilemap_vs_box(tilemap: TilemapCollider2D, box: BoxCollider2D) -> Optional[Contact]:
    best: Optional[_Geometry] = None
    for cell in tilemap.solid_cells_overlapping(box.bounds):
        cell_bounds = tilemap.cell_bounds(cell)
        geometry = _box_vs_box_geometry(
            cell_bounds.center, cell_bounds.half_extents, box.world_center, box.half_extents
        )
        if geometry is not None and (best is None or geometry.penetration > best.penetration):
            best = geometry
    if best is None:
        return None
    return Contact(tilemap, box, best.normal, best.penetration, best.point)


def _tilemap_vs_circle(
    tilemap: TilemapCollider2D, circle: CircleCollider2D
) -> Optional[Contact]:
    best: Optional[_Geometry] = None
    for cell in tilemap.solid_cells_overlapping(circle.bounds):
        cell_bounds = tilemap.cell_bounds(cell)
        geometry = _box_vs_circle_geometry(
            cell_bounds.center, cell_bounds.half_extents,
            circle.world_center, circle.world_radius,
        )
        if geometry is not None and (best is None or geometry.penetration > best.penetration):
            best = geometry
    if best is None:
        return None
    return Contact(tilemap, circle, best.normal, best.penetration, best.point)
