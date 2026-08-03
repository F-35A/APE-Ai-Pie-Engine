"""TilemapCollider2D: derives collision from a sibling Tilemap.

Per the design brief: "Create collision from tiles." Painted cells whose
tile is marked `solid` (the default) become collidable ground; erasing a
tile removes its collision along with its visual.

Scope note -- one contact per step
-----------------------------------
Rather than spawning a real BoxCollider2D GameObject per painted cell
(which would flood the Hierarchy and Inspector with thousands of objects
for a modest level), `TilemapCollider2D` is a single `Collider2D` that
represents the whole solid region. `PhysicsWorld` treats it as one static
body -- correct, since a tilemap has no `Rigidbody2D` and is meant to be
immovable -- and computes contact geometry against whichever solid cell
overlaps the other collider most deeply, one contact per (tilemap, other)
pair per step.

This is an "extremely minimal" v1 tradeoff, matching the engine's existing
axis-aligned-only, no-angular-velocity honesty: a body resting on flat tile
ground, running along it, and landing on it all work correctly, since
those cases only ever have one relevant contact at a time. A body wedged
into a concave corner between two different tile edges simultaneously is
not resolved with full accuracy. Multi-manifold tile collision can be
added later behind this same component without changing how it's placed
in a scene.
"""

from __future__ import annotations

from typing import Iterator, Optional, Tuple

from engine.components.collider2d import Bounds, Collider2D
from engine.components.grid import Grid
from engine.components.registry import component_registry
from engine.components.tilemap import Tilemap
from engine.math.vector2 import Vector2

Cell = Tuple[int, int]


@component_registry.register
class TilemapCollider2D(Collider2D):
    """Generates collision from the sibling Tilemap's painted cells."""

    def __init__(
        self,
        offset: Vector2 | None = None,
        is_trigger: bool = False,
        restitution: float = 0.0,
        friction: float = 0.2,
    ) -> None:
        super().__init__(offset, is_trigger, restitution, friction)

    @property
    def tilemap(self) -> Optional[Tilemap]:
        """The sibling Tilemap this collider reads from."""
        return self.get_component(Tilemap)

    @property
    def grid(self) -> Optional[Grid]:
        """The Grid this tilemap measures cells against."""
        if self.game_object is None:
            return None
        return self.game_object.get_component_in_parent(Grid)

    @property
    def bounds(self) -> Bounds:
        """Overall AABB of the painted region, for broad-phase rejection."""
        tilemap = self.tilemap
        grid = self.grid
        if tilemap is None or grid is None or tilemap.bounds is None:
            # An empty or misconfigured tilemap has no extent; center it on
            # this object's own position with zero size so it never
            # spuriously overlaps anything in the broad phase.
            return Bounds(self.world_center, Vector2.zero())

        (min_x, min_y), (max_x, max_y) = tilemap.bounds
        half = grid.cell_world_half_extents()
        min_corner = grid.cell_to_world((min_x, min_y)) - half
        max_corner = grid.cell_to_world((max_x, max_y)) + half
        center = (min_corner + max_corner) * 0.5
        extents = (max_corner - min_corner) * 0.5
        return Bounds(center, extents)

    def solid_cells_overlapping(self, area: Bounds) -> Iterator[Cell]:
        """Painted, solid cells whose bounds overlap `area`.

        Used by the physics narrow phase to find candidate cells for a
        specific colliding body, without scanning the whole tilemap.
        """
        tilemap = self.tilemap
        grid = self.grid
        if tilemap is None or grid is None or tilemap.bounds is None:
            return

        (map_min_x, map_min_y), (map_max_x, map_max_y) = tilemap.bounds
        view_min = grid.world_to_cell(area.min)
        view_max = grid.world_to_cell(area.max)

        min_x, max_x = max(view_min[0], map_min_x), min(view_max[0], map_max_x)
        min_y, max_y = max(view_min[1], map_min_y), min(view_max[1], map_max_y)

        for x in range(min_x, max_x + 1):
            for y in range(min_y, max_y + 1):
                if tilemap.get_tile((x, y)) is not None:
                    yield (x, y)

    def cell_bounds(self, cell: Cell) -> Bounds:
        """World-space AABB of a single cell."""
        grid = self.grid
        half = grid.cell_world_half_extents() if grid else Vector2(0.5, 0.5)
        center = grid.cell_to_world(cell) if grid else Vector2.zero()
        return Bounds(center, half)

    def __repr__(self) -> str:
        tilemap = self.tilemap
        count = len(tilemap) if tilemap else 0
        return f"<TilemapCollider2D {count} tiles>"
