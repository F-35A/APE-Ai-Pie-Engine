"""Tilemap component: stores which tile is painted at each grid cell.

Holds *data only* -- a sparse mapping of cell coordinates to tile indices
-- following the same split used everywhere else in the engine
(`SpriteRenderer` holds data, `RenderSystem` draws; `Collider2D` holds
shape, `PhysicsWorld` simulates). `TilemapRenderer` draws it,
`TilemapCollider2D` derives collision from it.

Storage is a sparse dict rather than a 2D array, since real levels are
mostly empty space -- a dense array sized to the map's extent would waste
memory proportional to the *bounding box* of painted tiles, not the number
actually painted.

Serialization stores tiles as a flat `[[x, y, tile_index], ...]` list
rather than `{"x,y": index}` string keys, because JSON object keys must be
strings anyway (forcing an encode/decode step) and a flat list is both
simpler to diff by hand and trivial for an AI agent to construct or read
without parsing packed key strings.
"""

from __future__ import annotations

from typing import Any, Iterator, Optional, Tuple

from engine.components.component import Component
from engine.components.registry import component_registry

Cell = Tuple[int, int]


@component_registry.register
class Tilemap(Component):
    """A sparse grid of painted tile indices.

    Attributes:
        tileset_path: Project-relative path to the source tileset image.
        tile_width / tile_height: Tile size in source pixels, used when
            slicing `tileset_path`.
    """

    serialized_fields = ("tileset_path", "tile_width", "tile_height")

    def __init__(
        self,
        tileset_path: str = "",
        tile_width: int = 32,
        tile_height: int = 32,
    ) -> None:
        super().__init__()
        self.tileset_path: str = tileset_path
        self.tile_width: int = tile_width
        self.tile_height: int = tile_height
        self._cells: dict[Cell, int] = {}

    # --- Editing -------------------------------------------------------------

    def set_tile(self, cell: Cell, tile_index: int) -> None:
        """Paint `tile_index` at `cell`, replacing whatever was there."""
        self._cells[cell] = tile_index

    def erase_tile(self, cell: Cell) -> None:
        """Remove any tile at `cell`. A no-op if the cell was already empty."""
        self._cells.pop(cell, None)

    def get_tile(self, cell: Cell) -> Optional[int]:
        """The tile index at `cell`, or None if empty."""
        return self._cells.get(cell)

    def clear(self) -> None:
        """Erase every painted tile."""
        self._cells.clear()

    def fill_rect(self, min_cell: Cell, max_cell: Cell, tile_index: int) -> None:
        """Paint every cell in the inclusive rectangle `min_cell..max_cell`.

        A convenience for building starter/test levels and for an AI agent
        laying down a ground strip without one `SetProperty`-style call per
        cell.
        """
        for x in range(min_cell[0], max_cell[0] + 1):
            for y in range(min_cell[1], max_cell[1] + 1):
                self._cells[(x, y)] = tile_index

    # --- Queries ---------------------------------------------------------------

    def __contains__(self, cell: Cell) -> bool:
        return cell in self._cells

    def __iter__(self) -> Iterator[Cell]:
        return iter(self._cells)

    def __len__(self) -> int:
        return len(self._cells)

    def items(self):
        """Every (cell, tile_index) pair currently painted."""
        return self._cells.items()

    @property
    def bounds(self) -> Optional[Tuple[Cell, Cell]]:
        """The (min_cell, max_cell) bounding box of painted tiles.

        Returns None for an empty tilemap, so callers (culling, collider
        bounds) can short-circuit instead of special-casing empty ranges.
        """
        if not self._cells:
            return None
        xs = [cell[0] for cell in self._cells]
        ys = [cell[1] for cell in self._cells]
        return (min(xs), min(ys)), (max(xs), max(ys))

    # --- Serialization -----------------------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data["properties"]["tiles"] = [
            [cell[0], cell[1], tile_index] for cell, tile_index in sorted(self._cells.items())
        ]
        return data

    def apply_dict(self, data: dict[str, Any]) -> None:
        super().apply_dict(data)
        self._cells.clear()
        for entry in data.get("properties", {}).get("tiles", []):
            x, y, tile_index = entry
            self._cells[(int(x), int(y))] = int(tile_index)

    def __repr__(self) -> str:
        return f"<Tilemap '{self.tileset_path}' {len(self._cells)} tiles>"
