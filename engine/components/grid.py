"""Grid component: defines the cell size that Tilemaps on this object's
children measure against.

Matches Unity's convention: `Grid` sits on the parent GameObject, and one
or more `Tilemap` objects live underneath it as children, each finding
their cell size via `get_component_in_parent(Grid)` rather than storing
their own copy. That keeps multiple tile layers (ground, walls, decor) in
lock-step automatically -- resizing the Grid resizes every layer under it.

Cell coordinates are integers `(column, row)`. World-space conversion goes
through the Grid GameObject's own Transform, so a Grid can be moved,
scaled, or attached to a parent like anything else.
"""

from __future__ import annotations

from typing import Tuple

from engine.components.component import Component
from engine.components.registry import component_registry
from engine.math.vector2 import Vector2


@component_registry.register
class Grid(Component):
    """Defines the cell size for Tilemap children.

    Attributes:
        cell_size: World-space size of one cell, (width, height). Square
            cells (1, 1) suit a straight-down top-down or platformer view;
            a rectangular size like (1, 0.5) approximates the flattened
            look of an oblique/angled top-down view without a true
            isometric depth axis (see module docstring on TopDownAngled
            in `engine/project/templates.py` for the honest scope note).
    """

    serialized_fields = ("cell_size",)

    def __init__(self, cell_size: Vector2 | None = None) -> None:
        super().__init__()
        self.cell_size: Vector2 = cell_size if cell_size is not None else Vector2.one()

    def cell_to_world(self, cell: Tuple[int, int]) -> Vector2:
        """Center of a cell, in world space."""
        local = Vector2(
            (cell[0] + 0.5) * self.cell_size.x,
            (cell[1] + 0.5) * self.cell_size.y,
        )
        if self.transform is None:
            return local
        scale = self.transform.world_scale
        return self.transform.world_position + Vector2(
            local.x * scale.x, local.y * scale.y
        )

    def world_to_cell(self, world_point: Vector2) -> Tuple[int, int]:
        """The cell containing a world-space point."""
        if self.transform is None:
            local = world_point
        else:
            scale = self.transform.world_scale
            offset = world_point - self.transform.world_position
            local = Vector2(
                offset.x / scale.x if scale.x else 0.0,
                offset.y / scale.y if scale.y else 0.0,
            )
        import math

        return (
            math.floor(local.x / self.cell_size.x) if self.cell_size.x else 0,
            math.floor(local.y / self.cell_size.y) if self.cell_size.y else 0,
        )

    def cell_world_half_extents(self) -> Vector2:
        """Half the world-space size of one cell, scale included.

        Used by the tile collider and renderer to build each cell's
        bounding box without duplicating the scale math.
        """
        scale = self.transform.world_scale if self.transform else Vector2.one()
        return Vector2(
            abs(self.cell_size.x * scale.x) * 0.5,
            abs(self.cell_size.y * scale.y) * 0.5,
        )

    def to_dict(self):
        data = super().to_dict()
        data["properties"]["cell_size"] = self.cell_size.to_list()
        return data

    def set_property(self, name, value):
        if name == "cell_size":
            self.cell_size = Vector2.from_any(value)
            return
        super().set_property(name, value)

    def __repr__(self) -> str:
        return f"<Grid cell_size=({self.cell_size.x}, {self.cell_size.y})>"
