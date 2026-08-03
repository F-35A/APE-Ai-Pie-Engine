"""RectTransform component: anchored screen-space position and size.

UI elements measure themselves against the Canvas's pixel rectangle using
anchors -- the same normalized (0-1, 0-1) system Unity uses -- rather than
absolute pixel coordinates. A button anchored to the bottom-right corner
stays in the bottom-right corner if the window is resized; a button placed
at a hard-coded pixel offset would not.

Scope note -- flat anchoring only
------------------------------------
Anchors are always measured against the **Canvas's** full screen rect, not
against a parent RectTransform's computed rect. Real UI systems support
nested layout (a panel's children anchor to the panel, not the screen),
which needs a parent-rect-aware layout pass. That is a natural, separate
addition; this "extremely minimal" v1 gives every UI element independent
placement on the canvas, which already covers HUDs, menus, and dialogue
boxes -- the common beginner cases -- without the added complexity of a
constraint-solving layout pass.
"""

from __future__ import annotations

from dataclasses import dataclass

from engine.components.component import Component
from engine.components.registry import component_registry
from engine.math.vector2 import Vector2


@dataclass
class ScreenRect:
    """A computed screen-space rectangle, in pixels (Y down, top-left origin)."""

    x: float
    y: float
    width: float
    height: float

    @property
    def center(self) -> Vector2:
        return Vector2(self.x + self.width / 2, self.y + self.height / 2)

    def contains(self, point: Vector2) -> bool:
        return (
            self.x <= point.x <= self.x + self.width
            and self.y <= point.y <= self.y + self.height
        )


@component_registry.register
class RectTransform(Component):
    """Anchored position and size for one UI element.

    Attributes:
        anchor_min / anchor_max: Normalized (0-1, 0-1) points on the
            Canvas defining the anchor region. Equal min/max anchors a
            fixed-size element to a point (e.g. both (1, 0) for the
            top-right corner); different min/max **stretches** the element
            to fill that fraction of the canvas (e.g. min (0,0) max (1,0)
            stretches full-width along the top).
        anchored_position: Pixel offset from the anchor point (or from the
            stretched rect's own position, for a stretched axis). **Offsets
            the element's center, not its corner** -- the pivot is always
            the element's own center in this v1 (no separate configurable
            pivot point). This trips up newcomers to any anchor-based UI
            system, Unity included, so it's worth a concrete example: to
            place a 200x30 box with its top-left corner 20px from the
            screen's top-left corner, using `ANCHOR_TOP_LEFT` (anchor at
            the corner), the position needed is `(20 + 200/2, 20 + 30/2)`
            = `(120, 35)` -- not `(20, 20)`, which would put the box's
            *center* there and push half of it off-screen.
        size: Pixel size. Ignored on any axis where the anchor stretches
            (min != max on that axis), since the stretched size is
            determined by the canvas rect instead.
    """

    serialized_fields = ("anchor_min", "anchor_max", "anchored_position", "size")

    def __init__(
        self,
        anchor_min: Vector2 | None = None,
        anchor_max: Vector2 | None = None,
        anchored_position: Vector2 | None = None,
        size: Vector2 | None = None,
    ) -> None:
        super().__init__()
        self.anchor_min: Vector2 = anchor_min if anchor_min is not None else Vector2(0.5, 0.5)
        self.anchor_max: Vector2 = anchor_max if anchor_max is not None else Vector2(0.5, 0.5)
        self.anchored_position: Vector2 = (
            anchored_position if anchored_position is not None else Vector2.zero()
        )
        self.size: Vector2 = size if size is not None else Vector2(100, 30)

    def compute_rect(self, canvas_width: float, canvas_height: float) -> ScreenRect:
        """Resolve this element's screen rect against a canvas of the given size."""
        anchor_left = self.anchor_min.x * canvas_width
        anchor_right = self.anchor_max.x * canvas_width
        anchor_top = self.anchor_min.y * canvas_height
        anchor_bottom = self.anchor_max.y * canvas_height

        if self.anchor_min.x == self.anchor_max.x:
            width = self.size.x
            x = anchor_left + self.anchored_position.x - width / 2
        else:
            x = anchor_left + self.anchored_position.x
            width = anchor_right - anchor_left

        if self.anchor_min.y == self.anchor_max.y:
            height = self.size.y
            y = anchor_top + self.anchored_position.y - height / 2
        else:
            y = anchor_top + self.anchored_position.y
            height = anchor_bottom - anchor_top

        return ScreenRect(x, y, width, height)

    def to_dict(self):
        data = super().to_dict()
        data["properties"]["anchor_min"] = self.anchor_min.to_list()
        data["properties"]["anchor_max"] = self.anchor_max.to_list()
        data["properties"]["anchored_position"] = self.anchored_position.to_list()
        data["properties"]["size"] = self.size.to_list()
        return data

    def __repr__(self) -> str:
        return f"<RectTransform size=({self.size.x}, {self.size.y})>"


# --- Anchor presets ------------------------------------------------------------
#
# Named points for the common cases, so a script can write
# `RectTransform(*ANCHOR_TOP_RIGHT)` instead of remembering that (1, 0) is
# the top-right in a Y-down screen space.

ANCHOR_TOP_LEFT = (Vector2(0, 0), Vector2(0, 0))
ANCHOR_TOP_CENTER = (Vector2(0.5, 0), Vector2(0.5, 0))
ANCHOR_TOP_RIGHT = (Vector2(1, 0), Vector2(1, 0))
ANCHOR_MIDDLE_LEFT = (Vector2(0, 0.5), Vector2(0, 0.5))
ANCHOR_CENTER = (Vector2(0.5, 0.5), Vector2(0.5, 0.5))
ANCHOR_MIDDLE_RIGHT = (Vector2(1, 0.5), Vector2(1, 0.5))
ANCHOR_BOTTOM_LEFT = (Vector2(0, 1), Vector2(0, 1))
ANCHOR_BOTTOM_CENTER = (Vector2(0.5, 1), Vector2(0.5, 1))
ANCHOR_BOTTOM_RIGHT = (Vector2(1, 1), Vector2(1, 1))
ANCHOR_STRETCH = (Vector2(0, 0), Vector2(1, 1))
ANCHOR_STRETCH_TOP = (Vector2(0, 0), Vector2(1, 0))
ANCHOR_STRETCH_BOTTOM = (Vector2(0, 1), Vector2(1, 1))
