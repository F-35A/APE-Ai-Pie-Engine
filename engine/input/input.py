"""The `Input` facade -- the API user scripts actually call.

    class PlayerController(Component):
        def update(self, delta_time):
            if Input.get_key_down(Key.SPACE):
                self.jump()
            move = Input.get_movement_vector()

Why a static facade
-------------------
Passing an InputManager instance down to every component would mean every
user script needs constructor plumbing before it can read a keypress --
a real barrier for the beginners this engine targets. Unity solved this
the same way with its static `Input` class, and matching that keeps the
familiar workflow the design brief calls for.

The cost of a global is testability, so this is a *facade over an
instance*, not a global implementation: `InputManager` holds all the real
state and logic, and every test in `tests/input/` constructs one directly
and never touches this module. `Application` binds the active instance on
startup. If no instance is bound, queries return neutral values rather
than raising, so a component that reads input outside a running
Application degrades quietly instead of crashing.
"""

from __future__ import annotations

from typing import Optional

from engine.input.input_manager import InputManager
from engine.input.keys import Key, MouseButton
from engine.math.vector2 import Vector2

_current: Optional[InputManager] = None


def bind(input_manager: Optional[InputManager]) -> None:
    """Set the InputManager that the `Input` facade reads from.

    Called by `Application` on startup, and with None on shutdown.
    """
    global _current
    _current = input_manager


def current() -> Optional[InputManager]:
    """The currently bound InputManager, or None."""
    return _current


class Input:
    """Static access to the active InputManager.

    Every method mirrors one on `InputManager` and is safe to call when no
    manager is bound.
    """

    # --- Keyboard ---------------------------------------------------------

    @staticmethod
    def get_key(key: Key | str) -> bool:
        """True every frame the key is held down."""
        return _current.get_key(key) if _current else False

    @staticmethod
    def get_key_down(key: Key | str) -> bool:
        """True only on the frame the key was first pressed."""
        return _current.get_key_down(key) if _current else False

    @staticmethod
    def get_key_up(key: Key | str) -> bool:
        """True only on the frame the key was released."""
        return _current.get_key_up(key) if _current else False

    @staticmethod
    def any_key_down() -> bool:
        """True if any key was pressed this frame."""
        return _current.any_key_down() if _current else False

    # --- Mouse ------------------------------------------------------------

    @staticmethod
    def get_mouse_button(button: MouseButton | str = MouseButton.LEFT) -> bool:
        """True every frame the mouse button is held."""
        return _current.get_mouse_button(button) if _current else False

    @staticmethod
    def get_mouse_button_down(button: MouseButton | str = MouseButton.LEFT) -> bool:
        """True only on the frame the button was first pressed."""
        return _current.get_mouse_button_down(button) if _current else False

    @staticmethod
    def get_mouse_button_up(button: MouseButton | str = MouseButton.LEFT) -> bool:
        """True only on the frame the button was released."""
        return _current.get_mouse_button_up(button) if _current else False

    @staticmethod
    def mouse_position() -> Vector2:
        """Cursor position in screen pixels. Use Camera.screen_to_world to convert."""
        return _current.mouse_position if _current else Vector2.zero()

    @staticmethod
    def mouse_delta() -> Vector2:
        """How far the cursor moved since last frame, in screen pixels."""
        return _current.mouse_delta if _current else Vector2.zero()

    @staticmethod
    def scroll_delta() -> float:
        """Scroll wheel movement this frame. Positive is scroll up."""
        return _current.scroll_delta if _current else 0.0

    # --- Axes -------------------------------------------------------------

    @staticmethod
    def get_axis(name: str) -> float:
        """Smoothed -1..1 value for a named axis."""
        return _current.get_axis(name) if _current else 0.0

    @staticmethod
    def get_axis_raw(name: str) -> float:
        """Unsmoothed -1, 0, or 1 value for a named axis."""
        return _current.get_axis_raw(name) if _current else 0.0

    @staticmethod
    def get_movement_vector(raw: bool = False) -> Vector2:
        """Horizontal/Vertical axes as a direction vector, clamped to length 1."""
        return _current.get_movement_vector(raw) if _current else Vector2.zero()
