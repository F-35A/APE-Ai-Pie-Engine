"""Button component: a clickable UI element.

Holds interaction *state* only (hovered, pressed, interactable); the
actual hover/press/click detection runs in `UISystem`, following the same
split as physics (`Collider2D` holds shape, `PhysicsWorld` simulates) and
audio (`AudioSource` holds settings, `AudioSystem` plays). A component
that polled the mouse itself would have no consistent way to know its own
on-screen rect, which is derived from its `RectTransform` + the owning
`Canvas` -- exactly the information `UISystem` already has while walking
the UI tree to draw it.

A click fires `on_click()` on every component of the same GameObject --
the same dispatch pattern `PhysicsWorld` uses for collision callbacks --
so a user script attaches by overriding `on_click(self)`, not by
registering a separate listener callback.
"""

from __future__ import annotations

from engine.components.component import Component
from engine.components.registry import component_registry


@component_registry.register
class Button(Component):
    """Tracks hover/press state for a UI element; UISystem dispatches clicks.

    Attributes:
        interactable: If False, the button ignores the mouse entirely --
            hover and press never become true and `on_click` never fires.
            Used for a "disabled" state (e.g. a Buy button with insufficient
            gold) without removing the component.
    """

    serialized_fields = ("interactable",)

    def __init__(self, interactable: bool = True) -> None:
        super().__init__()
        self.interactable: bool = interactable

        #: Runtime state, updated by UISystem each frame. Not serialized.
        self.hovered: bool = False
        self.pressed: bool = False

    def __repr__(self) -> str:
        state = "disabled" if not self.interactable else ("pressed" if self.pressed else "hovered" if self.hovered else "idle")
        return f"<Button {state}>"
