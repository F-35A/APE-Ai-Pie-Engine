"""Canvas component: the root of a screen-space UI layer.

UI lives in its own coordinate system -- screen pixels, top-left origin,
Y down -- entirely separate from the world space Transform/Camera use.
That separation is deliberate and matches how every engine handles 2D UI:
a health bar must stay glued to the corner of the screen regardless of
where the camera pans in the world, which world-space coordinates cannot
give you for free.

Scope note: only screen-space-overlay is supported in v1 (UI drawn flat
over the whole screen, unaffected by any Camera). World-space canvases
(UI attached to a point in the game world, like a floating nameplate) are
a reasonable future addition behind this same component, not implemented
here.
"""

from __future__ import annotations

from engine.components.component import Component
from engine.components.registry import component_registry


@component_registry.register
class Canvas(Component):
    """Marks a GameObject as the root of a screen-space UI hierarchy.

    Attributes:
        sorting_order: When multiple Canvases exist, higher draws later
            (on top). Matches the sorting_order/sorting_layer convention
            used elsewhere in the engine.
    """

    serialized_fields = ("sorting_order",)

    def __init__(self, sorting_order: int = 0) -> None:
        super().__init__()
        self.sorting_order: int = sorting_order

    def __repr__(self) -> str:
        return f"<Canvas order={self.sorting_order}>"
