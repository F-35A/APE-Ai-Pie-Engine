"""Backend-agnostic rendering interface.

Per the approved design ("keep rendering abstraction independent so the
backend can be replaced later"), nothing outside `engine/rendering/`
imports pygame. Components like `SpriteRenderer` hold plain data; the
`RenderSystem` reads that data and issues calls against this abstract
`Renderer` interface. Swapping to an OpenGL/SDL3/moderngl backend later
means writing one new `Renderer` subclass -- no gameplay, component, or
editor code changes.

Coordinate spaces
-----------------
- **World space**: Y is UP, origin is wherever the game puts it. This is
  what user scripts and Transforms work in, and matches maths convention
  so `Vector2.rotated()` behaves as expected.
- **Screen space**: Y is DOWN, origin at the top-left pixel. This is what
  the backend wants.

`Camera` owns the conversion between the two. Renderer implementations
receive screen-space coordinates only and never do world math themselves.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Optional

from engine.math.vector2 import Vector2
from engine.rendering.color import Color


class Texture:
    """A loaded image, wrapping a backend-native handle.

    Gameplay code never touches `native_handle` -- only the Renderer that
    created it does. This keeps pygame Surfaces (or future GPU texture ids)
    from leaking into user-facing APIs.

    Attributes:
        native_handle: Backend-specific image object.
        width: Width in pixels.
        height: Height in pixels.
        source_path: Where the image was loaded from, if any. Used by the
            editor's Asset Browser and by scene serialization.
    """

    def __init__(
        self,
        native_handle: Any,
        width: int,
        height: int,
        source_path: Optional[Path] = None,
    ) -> None:
        self.native_handle = native_handle
        self.width = width
        self.height = height
        self.source_path = source_path

    @property
    def size(self) -> Vector2:
        """Image dimensions as a Vector2, in pixels."""
        return Vector2(float(self.width), float(self.height))

    def __repr__(self) -> str:
        name = self.source_path.name if self.source_path else "<generated>"
        return f"<Texture '{name}' {self.width}x{self.height}>"


class Renderer(ABC):
    """Abstract drawing surface.

    A frame is always: `begin_frame()` -> zero or more draw calls ->
    `end_frame()`. Implementations may batch internally between those calls.
    """

    @property
    @abstractmethod
    def size(self) -> tuple[int, int]:
        """Current output resolution in pixels, as (width, height)."""

    @abstractmethod
    def begin_frame(self, clear_color: Color) -> None:
        """Start a new frame, clearing the target to `clear_color`."""

    @abstractmethod
    def end_frame(self) -> None:
        """Finish the frame and present it to the display."""

    @abstractmethod
    def draw_texture(
        self,
        texture: Texture,
        screen_position: Vector2,
        scale: Vector2,
        rotation: float,
        tint: Color,
        flip_x: bool = False,
        flip_y: bool = False,
    ) -> None:
        """Draw a texture centered on `screen_position`.

        Args:
            texture: The image to draw.
            screen_position: Center point, in screen pixels (Y down).
            scale: Per-axis scale multiplier applied to the texture size.
            rotation: Clockwise rotation in degrees, in screen space.
            tint: Multiplied into the texture's colors; white means no tint.
            flip_x: Mirror horizontally.
            flip_y: Mirror vertically.
        """

    @abstractmethod
    def draw_rect(
        self,
        screen_position: Vector2,
        size: Vector2,
        color: Color,
        rotation: float = 0.0,
    ) -> None:
        """Draw a filled rectangle centered on `screen_position`.

        Used for `SpriteRenderer`s that have no texture assigned yet, so a
        beginner sees something on screen before importing any art.
        """

    @abstractmethod
    def load_texture(self, path: Path | str) -> Texture:
        """Load an image file into a backend-native Texture."""

    @abstractmethod
    def create_blank_texture(self, width: int, height: int, color: Color) -> Texture:
        """Create a solid-color texture, mainly for tests and placeholders."""

    @abstractmethod
    def cut_subimage(
        self, texture: Texture, x: int, y: int, width: int, height: int
    ) -> Texture:
        """Extract a rectangular region of `texture` as its own Texture.

        Used to slice a tileset source image into individual tile
        textures. The region must lie within `texture`'s bounds.
        """

    @abstractmethod
    def render_text_texture(self, text: str, font_size: int, color: Color) -> Texture:
        """Rasterize a line of text into its own Texture.

        Used by the UI `Text` component. Rendering to a texture once (and
        letting the caller cache it) rather than exposing a per-frame
        "draw string at position" call keeps text handled the same way as
        every other drawable in the engine: something with a width, a
        height, and a `native_handle` that `draw_texture` already knows
        how to place, rotate, and tint.
        """

    def shutdown(self) -> None:
        """Release backend resources. Optional for implementations."""
