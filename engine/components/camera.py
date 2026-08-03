"""Camera component: defines what part of the world is visible.

Orthographic only (this is a 2D engine). `orthographic_size` is the
half-height of the visible area in **world units**, matching Unity's
convention -- so a camera with `orthographic_size = 5` shows 10 world
units vertically, regardless of the window resolution. Width follows from
the window's aspect ratio.

Why half-height and not pixels: it makes the game resolution-independent
by default. A beginner who builds their game in a 1280x720 window and then
runs it at 1920x1080 sees the same amount of the world, just sharper --
rather than everything suddenly being tiny.

The Camera also owns world <-> screen conversion, since it is the only
object that knows both the view rectangle and the output size. World space
is Y-up; screen space is Y-down with the origin at the top-left.
"""

from __future__ import annotations

from typing import Optional

from engine.components.component import Component
from engine.components.registry import component_registry
from engine.math.vector2 import Vector2
from engine.rendering.color import Color


@component_registry.register
class Camera(Component):
    """Defines the visible region of the world and converts between spaces.

    Attributes:
        orthographic_size: Half the visible world height, in world units.
        background_color: Color the screen is cleared to each frame.
        depth: Render order when multiple cameras exist. Higher draws later.
        active: Whether this camera should be considered for rendering.
    """

    serialized_fields = ("orthographic_size", "background_color", "depth")

    def __init__(
        self,
        orthographic_size: float = 5.0,
        background_color: Color | None = None,
        depth: int = 0,
    ) -> None:
        super().__init__()
        self.orthographic_size: float = orthographic_size
        self.background_color: Color = (
            background_color if background_color is not None else Color.editor_background()
        )
        self.depth: int = depth
        #: Set by the RenderSystem each frame so conversions know the output size.
        self._viewport_size: tuple[int, int] = (1280, 720)

    # --- Viewport ----------------------------------------------------------

    def set_viewport_size(self, width: int, height: int) -> None:
        """Tell this camera the current output resolution, in pixels."""
        self._viewport_size = (max(1, width), max(1, height))

    @property
    def viewport_size(self) -> tuple[int, int]:
        """Current output resolution in pixels, as (width, height)."""
        return self._viewport_size

    @property
    def pixels_per_unit(self) -> float:
        """How many screen pixels one world unit occupies."""
        _, height = self._viewport_size
        return (height / 2.0) / self.orthographic_size if self.orthographic_size else 1.0

    @property
    def world_size(self) -> Vector2:
        """The visible area in world units, as (width, height)."""
        width, height = self._viewport_size
        visible_height = self.orthographic_size * 2.0
        aspect = width / height
        return Vector2(visible_height * aspect, visible_height)

    @property
    def world_center(self) -> Vector2:
        """The camera's position in world space."""
        if self.transform is None:
            return Vector2.zero()
        return self.transform.world_position

    # --- Coordinate conversion ---------------------------------------------

    def world_to_screen(self, world_point: Vector2) -> Vector2:
        """Convert a world-space point to screen pixels (Y down, top-left origin)."""
        width, height = self._viewport_size
        offset = world_point - self.world_center
        scale = self.pixels_per_unit
        return Vector2(
            width / 2.0 + offset.x * scale,
            height / 2.0 - offset.y * scale,  # flip Y: world is up, screen is down
        )

    def screen_to_world(self, screen_point: Vector2) -> Vector2:
        """Convert a screen-pixel point back to world space.

        Used for mouse picking in the editor's Scene View and for
        click-to-world logic in gameplay code.
        """
        width, height = self._viewport_size
        scale = self.pixels_per_unit
        if scale == 0:
            return self.world_center
        return Vector2(
            self.world_center.x + (screen_point.x - width / 2.0) / scale,
            self.world_center.y - (screen_point.y - height / 2.0) / scale,
        )

    def is_visible(self, world_point: Vector2, margin: float = 0.0) -> bool:
        """Whether a world point falls inside the visible area.

        `margin` extends the test area outward in world units, so sprites
        whose center is just off-screen but whose body is partly visible
        are not incorrectly culled.
        """
        half = self.world_size * 0.5
        center = self.world_center
        return (
            abs(world_point.x - center.x) <= half.x + margin
            and abs(world_point.y - center.y) <= half.y + margin
        )

    # --- Serialization override --------------------------------------------

    def to_dict(self) -> dict:
        data = super().to_dict()
        data["properties"]["background_color"] = self.background_color.to_list()
        return data

    def set_property(self, name: str, value) -> None:
        if name == "background_color":
            self.background_color = Color.from_any(value)
            return
        super().set_property(name, value)

    def __repr__(self) -> str:
        return f"<Camera size={self.orthographic_size} depth={self.depth}>"
