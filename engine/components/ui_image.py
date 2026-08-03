"""UIImage component: a colored or textured rectangle in UI space.

The UI counterpart to `SpriteRenderer` -- same placeholder-rectangle
affordance (no sprite assigned yet still shows something), same
project-relative `sprite_path`, same lazy-load-and-cache pattern -- just
positioned by a `RectTransform` in screen pixels instead of a world
`Transform`.
"""

from __future__ import annotations

from typing import Optional

from engine.components.component import Component
from engine.components.registry import component_registry
from engine.rendering.color import Color
from engine.rendering.renderer import Texture


@component_registry.register
class UIImage(Component):
    """Draws a colored or textured rectangle within its RectTransform.

    Attributes:
        sprite_path: Project-relative image path. Empty draws a solid
            `color` rectangle -- the same "no art required yet" fallback
            `SpriteRenderer` gives world sprites.
        color: Tint (or fill color, with no sprite assigned).
        visible: If False, skipped without detaching the component.
    """

    serialized_fields = ("sprite_path", "color", "visible")

    def __init__(self, sprite_path: str = "", color: Color | None = None) -> None:
        super().__init__()
        self.sprite_path: str = sprite_path
        self.color: Color = color if color is not None else Color.white()
        self.visible: bool = True

        self.texture: Optional[Texture] = None
        self._loaded_path: str = ""

    def needs_reload(self) -> bool:
        """Whether the texture needs re-resolving (path changed, or unset)."""
        return self.sprite_path != self._loaded_path

    def mark_loaded(self, texture: Optional[Texture]) -> None:
        """Record the result of a load attempt. Called by RenderSystem."""
        self.texture = texture
        self._loaded_path = self.sprite_path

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
        return f"<UIImage '{self.sprite_path or '<none>'}'>"
