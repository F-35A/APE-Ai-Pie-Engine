"""TilemapRenderer component: draws a sibling Tilemap.

Holds *presentation* settings only (sorting, tint, visibility) -- the same
split as `SpriteRenderer`. Actual drawing happens in `RenderSystem`, which
needs to see every drawable object in the scene together to sort and cull
correctly; a component that drew itself could only ever draw in isolation
from everything else on screen.
"""

from __future__ import annotations

from typing import Optional

from engine.components.component import Component
from engine.components.registry import component_registry
from engine.components.tilemap import Tilemap
from engine.rendering.color import Color
from engine.tilemap.tileset import Tileset


@component_registry.register
class TilemapRenderer(Component):
    """Draws the sibling `Tilemap` component.

    Attributes:
        color: Tint multiplied into every tile. White means unmodified.
        sorting_layer / order_in_layer: Same draw-order fields as
            `SpriteRenderer`, so a tilemap can be placed behind or in front
            of sprites explicitly (e.g. a "Foreground" tile layer with a
            higher sorting_layer than the player).
        visible: If False, skipped without detaching the component.
    """

    serialized_fields = ("color", "sorting_layer", "order_in_layer", "visible")

    def __init__(
        self,
        color: Color | None = None,
        sorting_layer: int = 0,
        order_in_layer: int = 0,
    ) -> None:
        super().__init__()
        self.color: Color = color if color is not None else Color.white()
        self.sorting_layer: int = sorting_layer
        self.order_in_layer: int = order_in_layer
        self.visible: bool = True

        #: Resolved lazily by RenderSystem via TilesetLoader. Not
        #: serialized; rebuilt from the Tilemap's `tileset_path` on load,
        #: same pattern as SpriteRenderer.texture.
        self.tileset: Optional[Tileset] = None
        self._loaded_tileset_path: str = ""

    @property
    def tilemap(self) -> Optional[Tilemap]:
        """The sibling Tilemap this renderer draws."""
        return self.get_component(Tilemap)

    def needs_reload(self, tilemap: Tilemap) -> bool:
        """Whether the tileset needs re-slicing (path changed, or unset)."""
        return tilemap.tileset_path != self._loaded_tileset_path

    def mark_loaded(self, tileset: Optional[Tileset], tileset_path: str) -> None:
        """Record the result of a tileset load attempt."""
        self.tileset = tileset
        self._loaded_tileset_path = tileset_path

    def to_dict(self):
        data = super().to_dict()
        data["properties"]["color"] = self.color.to_list()
        return data

    def set_property(self, name, value):
        if name == "color":
            self.color = Color.from_any(value)
            return
        super().set_property(name, value)

    def __repr__(self) -> str:
        return f"<TilemapRenderer layer={self.sorting_layer}>"
