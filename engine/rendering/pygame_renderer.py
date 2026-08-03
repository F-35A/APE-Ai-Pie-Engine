"""pygame-ce implementation of the `Renderer` interface.

This is the ONLY module in the engine that imports pygame for drawing.
Everything else talks to the abstract `Renderer`.

Performance note: `pygame.transform.rotozoom` is expensive, so transformed
sprites are cached by (texture id, scale, rotation, flip). Most 2D games
reuse a small number of distinct transforms per sprite, so this converts a
per-frame cost into a one-time one. The cache is bounded to avoid unbounded
growth if a game rotates a sprite continuously by tiny increments.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import pygame

from engine.math.vector2 import Vector2
from engine.rendering.color import Color
from engine.rendering.renderer import Renderer, Texture

#: Rotation is quantized to this many degrees for cache lookups. Half a
#: degree is far below visual perception at typical sprite sizes, but caps
#: the cache at 720 entries per sprite/scale combination instead of infinite.
ROTATION_CACHE_PRECISION: float = 0.5

MAX_TRANSFORM_CACHE_ENTRIES: int = 2048


class PygameRenderer(Renderer):
    """Renders via pygame-ce surfaces.

    Args:
        width: Output width in pixels.
        height: Output height in pixels.
        title: Window caption.
        headless: If True, render to an off-screen surface with no window.
            Used by tests and by any future CLI/CI invocation of
            `RunProject` from the AI Integration Layer.
        pixel_perfect: If True, use nearest-neighbour scaling so pixel art
            stays crisp instead of being smoothed. Comes from `project.ape`.
    """

    def __init__(
        self,
        width: int,
        height: int,
        title: str = "AI Pie Engine",
        headless: bool = False,
        pixel_perfect: bool = False,
    ) -> None:
        self.headless = headless
        self.pixel_perfect = pixel_perfect

        if not pygame.get_init():
            pygame.init()

        if headless:
            self._surface = pygame.Surface((width, height), pygame.SRCALPHA)
        else:
            self._surface = pygame.display.set_mode((width, height))
            pygame.display.set_caption(title)

        self._transform_cache: dict[tuple, pygame.Surface] = {}
        self._font_cache: dict[int, "pygame.font.Font"] = {}

    # --- Renderer interface ------------------------------------------------

    @property
    def size(self) -> tuple[int, int]:
        return self._surface.get_size()

    @property
    def surface(self) -> pygame.Surface:
        """The raw pygame surface. Only for the editor's Game View embed."""
        return self._surface

    def begin_frame(self, clear_color: Color) -> None:
        self._surface.fill(clear_color.to_tuple())

    def end_frame(self) -> None:
        if not self.headless:
            pygame.display.flip()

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
        surface: pygame.Surface = texture.native_handle
        transformed = self._get_transformed(surface, scale, rotation, flip_x, flip_y)

        if tint != Color.white():
            transformed = transformed.copy()
            transformed.fill(tint.to_tuple(), special_flags=pygame.BLEND_RGBA_MULT)

        rect = transformed.get_rect(center=(screen_position.x, screen_position.y))
        self._surface.blit(transformed, rect)

    def draw_rect(
        self,
        screen_position: Vector2,
        size: Vector2,
        color: Color,
        rotation: float = 0.0,
    ) -> None:
        width = max(1, int(abs(size.x)))
        height = max(1, int(abs(size.y)))

        if rotation == 0.0 and color.a == 255:
            # Fast path: no rotation and fully opaque, so blit directly.
            rect = pygame.Rect(0, 0, width, height)
            rect.center = (int(screen_position.x), int(screen_position.y))
            pygame.draw.rect(self._surface, color.to_tuple()[:3], rect)
            return

        block = pygame.Surface((width, height), pygame.SRCALPHA)
        block.fill(color.to_tuple())
        if rotation != 0.0:
            block = pygame.transform.rotate(block, -rotation)
        rect = block.get_rect(center=(screen_position.x, screen_position.y))
        self._surface.blit(block, rect)

    def load_texture(self, path: Path | str) -> Texture:
        """Load an image file.

        Raises:
            FileNotFoundError: If the file does not exist.
            ValueError: If the file exists but cannot be decoded as an image.
        """
        file_path = Path(path)
        if not file_path.is_file():
            raise FileNotFoundError(f"No image file at {file_path}")
        try:
            surface = pygame.image.load(str(file_path))
        except pygame.error as exc:
            raise ValueError(f"Could not load image {file_path}: {exc}") from exc

        surface = surface.convert_alpha() if not self.headless else surface
        return Texture(surface, surface.get_width(), surface.get_height(), file_path)

    def create_blank_texture(self, width: int, height: int, color: Color) -> Texture:
        surface = pygame.Surface((width, height), pygame.SRCALPHA)
        surface.fill(color.to_tuple())
        return Texture(surface, width, height, None)

    def cut_subimage(
        self, texture: Texture, x: int, y: int, width: int, height: int
    ) -> Texture:
        source: pygame.Surface = texture.native_handle
        rect = pygame.Rect(x, y, width, height).clip(source.get_rect())

        # A copy, not a `subsurface` view: a tileset image is typically
        # freed or reloaded independently of any one tile drawn from it,
        # and a subsurface would keep the whole sheet alive and break if
        # the parent surface is ever released.
        piece = pygame.Surface((width, height), pygame.SRCALPHA)
        if rect.width > 0 and rect.height > 0:
            piece.blit(source, (0, 0), rect)
        return Texture(piece, width, height, texture.source_path)

    def render_text_texture(self, text: str, font_size: int, color: Color) -> Texture:
        if not pygame.font.get_init():
            pygame.font.init()
        font = self._font_cache.get(font_size)
        if font is None:
            # No custom font asset support in v1 -- see the Text component's
            # docstring for the honest scope note. `None` selects pygame's
            # bundled default font, so text renders with zero font files
            # required, matching the engine's "no art required to start"
            # philosophy for every other placeholder-capable component.
            font = pygame.font.Font(None, font_size)
            self._font_cache[font_size] = font

        # A truly empty string measures as a zero-width surface that some
        # backends mishandle; render a single space instead so callers
        # always get a valid (if blank) texture rather than a special case.
        surface = font.render(text or " ", True, color.to_tuple()[:3])
        if color.a < 255:
            surface = surface.convert_alpha()
            surface.fill((255, 255, 255, color.a), special_flags=pygame.BLEND_RGBA_MULT)
        return Texture(surface, surface.get_width(), surface.get_height(), None)

    def shutdown(self) -> None:
        self._transform_cache.clear()

    # --- Internals ---------------------------------------------------------

    def _get_transformed(
        self,
        surface: pygame.Surface,
        scale: Vector2,
        rotation: float,
        flip_x: bool,
        flip_y: bool,
    ) -> pygame.Surface:
        """Return a scaled/rotated/flipped surface, using the cache."""
        if scale.x == 1.0 and scale.y == 1.0 and rotation == 0.0 and not flip_x and not flip_y:
            return surface

        quantized_rotation = (
            round(rotation / ROTATION_CACHE_PRECISION) * ROTATION_CACHE_PRECISION
        ) % 360.0
        key = (id(surface), round(scale.x, 3), round(scale.y, 3),
               quantized_rotation, flip_x, flip_y)

        cached = self._transform_cache.get(key)
        if cached is not None:
            return cached

        result = surface
        if flip_x or flip_y:
            result = pygame.transform.flip(result, flip_x, flip_y)

        if scale.x != 1.0 or scale.y != 1.0:
            target_width = max(1, int(abs(result.get_width() * scale.x)))
            target_height = max(1, int(abs(result.get_height() * scale.y)))
            if self.pixel_perfect:
                result = pygame.transform.scale(result, (target_width, target_height))
            else:
                result = pygame.transform.smoothscale(result, (target_width, target_height))

        if quantized_rotation != 0.0:
            # Negated: engine rotation is counter-clockwise in world space,
            # pygame's rotate is counter-clockwise in screen space (Y down),
            # which visually reads as the opposite direction.
            result = pygame.transform.rotate(result, quantized_rotation)

        if len(self._transform_cache) >= MAX_TRANSFORM_CACHE_ENTRIES:
            self._transform_cache.clear()
        self._transform_cache[key] = result
        return result
