"""UIText component: a line of rendered text in UI space.

Scope note -- no custom fonts in v1
--------------------------------------
Text always uses the backend's bundled default font (see
`Renderer.render_text_texture`). Custom font file loading is a natural
extension of `ResourceManager` (a `.ttf`/`.otf` asset type, same shape as
textures and audio clips) but is not implemented here -- a beginner's
first UI text should render with zero font files required, matching every
other placeholder-capable component in the engine.
"""

from __future__ import annotations

from enum import Enum
from typing import Optional

from engine.components.component import Component
from engine.components.registry import component_registry
from engine.rendering.color import Color
from engine.rendering.renderer import Texture


class TextAlign(str, Enum):
    """Horizontal alignment within the RectTransform."""

    LEFT = "left"
    CENTER = "center"
    RIGHT = "right"

    @staticmethod
    def from_any(value: "TextAlign | str") -> "TextAlign":
        if isinstance(value, TextAlign):
            return value
        try:
            return TextAlign(str(value).lower())
        except ValueError:
            return TextAlign.LEFT


@component_registry.register
class UIText(Component):
    """Draws a line of text within its RectTransform.

    Attributes:
        text: The string to display.
        font_size: Size in pixels.
        color: Text color.
        alignment: Horizontal alignment within the element's rect.
    """

    serialized_fields = ("text", "font_size", "color", "alignment")

    def __init__(
        self,
        text: str = "Text",
        font_size: int = 20,
        color: Color | None = None,
        alignment: TextAlign | str = TextAlign.LEFT,
    ) -> None:
        super().__init__()
        self.text: str = text
        self.font_size: int = font_size
        self.color: Color = color if color is not None else Color.white()
        self.alignment: TextAlign = TextAlign.from_any(alignment)

        #: Resolved by RenderSystem. Rebuilt whenever text/size/color change.
        self.texture: Optional[Texture] = None
        self._cache_key: tuple = ()

    def needs_reload(self) -> bool:
        """Whether the text texture needs re-rendering."""
        return self._cache_key != (self.text, self.font_size, self.color.to_tuple())

    def mark_loaded(self, texture: Optional[Texture]) -> None:
        """Record a freshly rendered texture. Called by RenderSystem."""
        self.texture = texture
        self._cache_key = (self.text, self.font_size, self.color.to_tuple())

    def to_dict(self):
        data = super().to_dict()
        data["properties"]["color"] = self.color.to_list()
        data["properties"]["alignment"] = self.alignment.value
        return data

    def set_property(self, name, value):
        if name == "color":
            self.color = Color.from_any(value)
            return
        if name == "alignment":
            self.alignment = TextAlign.from_any(value)
            return
        super().set_property(name, value)

    def __repr__(self) -> str:
        preview = self.text if len(self.text) <= 20 else self.text[:17] + "..."
        return f"<UIText '{preview}'>"
