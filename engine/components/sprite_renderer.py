"""SpriteRenderer component: makes a GameObject visible.

Holds *data only* -- which texture, what tint, which sorting layer. It does
no drawing itself; `RenderSystem` collects all SpriteRenderers each frame
and issues the actual draw calls. This separation is what allows sorting
across the whole scene (a component that drew itself during `update` could
only ever draw in hierarchy order) and keeps components free of any
backend dependency.

Beginner affordance: a SpriteRenderer with no sprite assigned draws a solid
colored rectangle of `size` instead of nothing. A new user who adds an
object sees it immediately, before importing any art -- and can build and
test a whole prototype with colored boxes, which is how many experienced
developers work anyway.
"""

from __future__ import annotations

from typing import Any, Optional

from engine.components.component import Component
from engine.components.registry import component_registry
from engine.math.vector2 import Vector2
from engine.rendering.color import Color
from engine.rendering.renderer import Texture


@component_registry.register
class SpriteRenderer(Component):
    """Draws a texture (or a placeholder rectangle) at its GameObject's position.

    Attributes:
        sprite_path: Project-relative path to the image, e.g.
            "assets/player.png". This -- not the Texture object -- is what
            gets serialized, so scene files stay portable and readable.
        color: Tint multiplied into the sprite. White means unmodified.
            Also the fill color for the no-sprite placeholder.
        size: Placeholder rectangle size in world units, used only when no
            sprite is assigned.
        flip_x: Mirror horizontally. Common for character facing direction.
        flip_y: Mirror vertically.
        sorting_layer: Coarse draw order. Lower numbers draw first (behind).
        order_in_layer: Fine draw order within the same sorting layer.
        visible: If False, this renderer is skipped without detaching it.
    """

    serialized_fields = (
        "sprite_path",
        "color",
        "size",
        "flip_x",
        "flip_y",
        "sorting_layer",
        "order_in_layer",
        "visible",
    )

    def __init__(
        self,
        sprite_path: str = "",
        color: Color | None = None,
        size: Vector2 | None = None,
        sorting_layer: int = 0,
        order_in_layer: int = 0,
    ) -> None:
        super().__init__()
        self.sprite_path: str = sprite_path
        self.color: Color = color if color is not None else Color.white()
        self.size: Vector2 = size if size is not None else Vector2.one()
        self.flip_x: bool = False
        self.flip_y: bool = False
        self.sorting_layer: int = sorting_layer
        self.order_in_layer: int = order_in_layer
        self.visible: bool = True

        #: Resolved by the RenderSystem via the ResourceManager. Not
        #: serialized -- it is derived state rebuilt on load.
        self.texture: Optional[Texture] = None
        #: Tracks which path `texture` was loaded from, so the RenderSystem
        #: knows to reload when an AI agent or the Inspector changes
        #: `sprite_path` at runtime.
        self._loaded_path: str = ""

    @property
    def has_sprite(self) -> bool:
        """Whether a texture is currently loaded and ready to draw."""
        return self.texture is not None

    @property
    def sort_key(self) -> tuple[int, int]:
        """The tuple used to order this renderer against others."""
        return (self.sorting_layer, self.order_in_layer)

    def needs_reload(self) -> bool:
        """Whether `sprite_path` changed since the texture was last loaded."""
        return self.sprite_path != self._loaded_path

    def mark_loaded(self, texture: Optional[Texture]) -> None:
        """Record the result of a load attempt.

        Called by the RenderSystem. A failed load stores None, and the path
        is still marked as attempted so the engine does not retry a missing
        file every single frame.
        """
        self.texture = texture
        self._loaded_path = self.sprite_path

    # --- Serialization overrides -------------------------------------------

    def to_dict(self) -> dict[str, Any]:
        data = super().to_dict()
        data["properties"]["color"] = self.color.to_list()
        data["properties"]["size"] = self.size.to_list()
        return data

    def set_property(self, name: str, value: Any) -> None:
        if name == "color":
            self.color = Color.from_any(value)
            return
        super().set_property(name, value)

    def __repr__(self) -> str:
        source = self.sprite_path or "<no sprite>"
        return f"<SpriteRenderer '{source}' layer={self.sorting_layer}>"
