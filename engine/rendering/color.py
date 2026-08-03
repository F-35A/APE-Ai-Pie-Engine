"""Color representation for rendering.

Kept in `rendering/` rather than `math/` because it is a presentation
concept, not a mathematical one -- physics and transforms never need it.

Colors are RGBA with 0-255 integer channels, matching what pygame-ce and
most image formats use natively, so no conversion is needed in the hot
rendering path.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Color:
    """An immutable RGBA color with 0-255 integer channels.

    Attributes:
        r: Red channel (0-255).
        g: Green channel (0-255).
        b: Blue channel (0-255).
        a: Alpha channel (0-255). 255 is fully opaque.
    """

    r: int = 255
    g: int = 255
    b: int = 255
    a: int = 255

    def to_tuple(self) -> tuple[int, int, int, int]:
        """Return as an (r, g, b, a) tuple for the rendering backend."""
        return (self.r, self.g, self.b, self.a)

    def to_list(self) -> list[int]:
        """Serialize to `[r, g, b, a]` for JSON scene files."""
        return [self.r, self.g, self.b, self.a]

    def with_alpha(self, alpha: int) -> "Color":
        """Return a copy with a different alpha channel."""
        return Color(self.r, self.g, self.b, alpha)

    @staticmethod
    def from_any(value: Any) -> "Color":
        """Build a Color from a list, tuple, dict, hex string, or Color.

        Accepts multiple shapes because scene JSON may be written by a
        human or an AI agent, and `[255, 0, 0]`, `"#FF0000"`, and
        `{"r": 255, "g": 0, "b": 0}` are all reasonable things to produce.
        """
        if isinstance(value, Color):
            return value
        if isinstance(value, str):
            text = value.lstrip("#")
            if len(text) == 6:
                return Color(int(text[0:2], 16), int(text[2:4], 16), int(text[4:6], 16))
            if len(text) == 8:
                return Color(
                    int(text[0:2], 16),
                    int(text[2:4], 16),
                    int(text[4:6], 16),
                    int(text[6:8], 16),
                )
            raise ValueError(f"Cannot interpret '{value}' as a hex color")
        if isinstance(value, dict):
            return Color(
                int(value.get("r", 255)),
                int(value.get("g", 255)),
                int(value.get("b", 255)),
                int(value.get("a", 255)),
            )
        if isinstance(value, (list, tuple)) and len(value) >= 3:
            alpha = int(value[3]) if len(value) >= 4 else 255
            return Color(int(value[0]), int(value[1]), int(value[2]), alpha)
        raise ValueError(f"Cannot interpret {value!r} as a Color")

    # --- Common presets ---------------------------------------------------

    @staticmethod
    def white() -> "Color":
        return Color(255, 255, 255)

    @staticmethod
    def black() -> "Color":
        return Color(0, 0, 0)

    @staticmethod
    def clear() -> "Color":
        return Color(0, 0, 0, 0)

    @staticmethod
    def red() -> "Color":
        return Color(220, 60, 60)

    @staticmethod
    def green() -> "Color":
        return Color(60, 200, 90)

    @staticmethod
    def blue() -> "Color":
        return Color(60, 120, 220)

    @staticmethod
    def editor_background() -> "Color":
        """The default scene background (dark blue-grey)."""
        return Color(30, 30, 40)
