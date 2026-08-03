"""UISystem: hover/press/click detection for Buttons.

Runs once per variable-rate frame (UI interaction is visual, not physics,
so it advances with `update` rather than `fixed_update` -- matching how
`RenderSystem` and animation work, and unlike `PhysicsWorld`'s fixed step).

For each Canvas, elements are walked in scene-tree order and hit-tested
against the mouse using the same `RectTransform.compute_rect` math
`RenderSystem` uses to draw them -- so "what you can click" and "what you
see" can never drift apart, since both read the same geometry.

Topmost-wins hit testing
-------------------------
When two Buttons overlap, the one drawn last (highest in tree order,
matching `RenderSystem`'s "later draws on top" convention) receives the
hover and click. Without this, a modal dialog's Close button and whatever
is behind it would both react to the same click -- exactly the kind of
"my UI is clickable through itself" bug this rule exists to prevent.
"""

from __future__ import annotations

from typing import Optional

from engine.components.button import Button
from engine.components.canvas import Canvas
from engine.components.rect_transform import RectTransform
from engine.input.input_manager import InputManager
from engine.input.keys import MouseButton
from engine.math.vector2 import Vector2
from engine.scene.game_object import GameObject
from engine.scene.scene import Scene


class UISystem:
    """Detects Button hover/press/click each frame."""

    def __init__(self) -> None:
        self.enabled: bool = True
        self._pressed_button: Optional[Button] = None

    def update(
        self, scene: Optional[Scene], input_manager: InputManager, viewport: tuple[int, int]
    ) -> None:
        """Advance button interaction state for one frame."""
        if not self.enabled or scene is None:
            return

        mouse = input_manager.mouse_position
        top_hit = self._topmost_button_at(scene, mouse, viewport)

        for button in scene.find_components(Button):
            was_hovered = button.hovered
            button.hovered = button is top_hit and button.interactable
            if not button.hovered and was_hovered:
                button.hovered = False

        mouse_down = input_manager.get_mouse_button_down(MouseButton.LEFT)
        mouse_up = input_manager.get_mouse_button_up(MouseButton.LEFT)

        if mouse_down and top_hit is not None and top_hit.interactable:
            top_hit.pressed = True
            self._pressed_button = top_hit

        if mouse_up:
            if (
                self._pressed_button is not None
                and self._pressed_button is top_hit
                and top_hit.interactable
            ):
                # Click only fires if press and release both landed on the
                # same button -- pressing down, dragging off, and releasing
                # elsewhere must not trigger it. Standard button semantics.
                self._dispatch_click(top_hit)
            if self._pressed_button is not None:
                self._pressed_button.pressed = False
            self._pressed_button = None

    def _topmost_button_at(
        self, scene: Scene, point: Vector2, viewport: tuple[int, int]
    ) -> Optional[Button]:
        """The highest-sorted Button whose rect contains `point`, if any."""
        best: Optional[Button] = None
        best_order = None

        for canvas in scene.find_components(Canvas):
            if not canvas.enabled or canvas.game_object is None:
                continue
            if not canvas.game_object.active_in_hierarchy:
                continue
            for index, button in enumerate(self._buttons_in_tree_order(canvas.game_object)):
                if not button.enabled or not button.interactable:
                    continue
                rect_transform = button.get_component(RectTransform)
                if rect_transform is None:
                    continue
                rect = rect_transform.compute_rect(*viewport)
                if not rect.contains(point):
                    continue
                order = (canvas.sorting_order, index)
                if best_order is None or order >= best_order:
                    best, best_order = button, order
        return best

    @staticmethod
    def _buttons_in_tree_order(root: GameObject):
        """Every Button under `root`, depth-first -- matches draw order."""
        for obj in root.iter_hierarchy():
            if not obj.active_in_hierarchy:
                continue
            button = obj.get_component(Button)
            if button is not None:
                yield button

    @staticmethod
    def _dispatch_click(button: Button) -> None:
        """Call `on_click` on every component of the button's GameObject.

        Mirrors PhysicsWorld's collision-callback dispatch: a broken
        handler must not take down the whole UI, so errors are caught and
        logged rather than propagated.
        """
        game_object = button.game_object
        if game_object is None:
            return
        import logging

        logger = logging.getLogger("ape.ui")
        for component in list(game_object.components):
            if not component.enabled:
                continue
            try:
                component.on_click()
            except Exception as exc:  # noqa: BLE001 -- user script code
                logger.warning("Error in %s.on_click: %s", type(component).__name__, exc)

    def __repr__(self) -> str:
        return f"<UISystem enabled={self.enabled}>"
