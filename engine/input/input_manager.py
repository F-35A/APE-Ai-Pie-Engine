"""Input state tracking.

`InputManager` holds the current state of the keyboard and mouse, plus
named virtual axes. It knows nothing about pygame: a backend adapter feeds
it raw press/release notifications, and everything else -- edge detection,
axis smoothing, mouse deltas -- is computed here.

That split is what makes input testable without a window or a real
keyboard, which is why the entire test suite for this module runs headless.

Frame model
-----------
Each frame the Application calls:

    input.begin_frame()      # clears this-frame-only state
    ...backend feeds events...
    input.update(delta_time) # advances axis smoothing

`get_key` is true while a key is held. `get_key_down` / `get_key_up` are
true only on the single frame the state changed -- the distinction that
separates "hold to run" from "press to jump".
"""

from __future__ import annotations

from typing import Iterable

from engine.input.keys import Key, MouseButton
from engine.math.vector2 import Vector2

#: How fast smoothed axes move toward their target, in units per second.
#: 1/DEFAULT_AXIS_SMOOTHING seconds to travel the full 0..1 range.
DEFAULT_AXIS_SMOOTHING: float = 10.0


class VirtualAxis:
    """A named -1..1 axis driven by two sets of keys.

    Virtual axes exist mainly for beginners: `Input.get_axis("Horizontal")`
    is one call that already handles arrow keys, WASD, and smooth
    acceleration, versus four separate key checks and manual math.
    """

    def __init__(
        self,
        name: str,
        negative_keys: Iterable[Key],
        positive_keys: Iterable[Key],
        smoothing: float = DEFAULT_AXIS_SMOOTHING,
    ) -> None:
        self.name = name
        self.negative_keys = tuple(negative_keys)
        self.positive_keys = tuple(positive_keys)
        self.smoothing = smoothing
        self.value: float = 0.0
        self.raw_value: float = 0.0


class InputManager:
    """Tracks keyboard and mouse state for one frame at a time."""

    def __init__(self) -> None:
        self._held_keys: set[Key] = set()
        self._pressed_this_frame: set[Key] = set()
        self._released_this_frame: set[Key] = set()

        self._held_buttons: set[MouseButton] = set()
        self._buttons_pressed_this_frame: set[MouseButton] = set()
        self._buttons_released_this_frame: set[MouseButton] = set()

        self._mouse_position = Vector2.zero()
        self._previous_mouse_position = Vector2.zero()
        self._scroll_delta: float = 0.0

        self._axes: dict[str, VirtualAxis] = {}
        self._register_default_axes()

    def _register_default_axes(self) -> None:
        """Set up the axes every project gets for free."""
        self.add_axis("Horizontal", [Key.LEFT, Key.A], [Key.RIGHT, Key.D])
        self.add_axis("Vertical", [Key.DOWN, Key.S], [Key.UP, Key.W])

    # --- Frame lifecycle ----------------------------------------------------

    def begin_frame(self) -> None:
        """Clear state that only lasts a single frame.

        Called before the backend feeds this frame's events.
        """
        self._pressed_this_frame.clear()
        self._released_this_frame.clear()
        self._buttons_pressed_this_frame.clear()
        self._buttons_released_this_frame.clear()
        self._previous_mouse_position = self._mouse_position
        self._scroll_delta = 0.0

    def update(self, delta_time: float) -> None:
        """Advance smoothed axis values toward their raw targets."""
        for axis in self._axes.values():
            target = 0.0
            if any(key in self._held_keys for key in axis.positive_keys):
                target += 1.0
            if any(key in self._held_keys for key in axis.negative_keys):
                target -= 1.0
            axis.raw_value = target

            if axis.smoothing <= 0:
                axis.value = target
                continue
            step = axis.smoothing * delta_time
            difference = target - axis.value
            if abs(difference) <= step:
                axis.value = target
            else:
                axis.value += step * (1.0 if difference > 0 else -1.0)

    def reset(self) -> None:
        """Clear all state. Used when focus is lost or a scene is reloaded.

        Without this, a key held while the window loses focus would appear
        stuck down forever, since the release event never arrives.
        """
        self._held_keys.clear()
        self._pressed_this_frame.clear()
        self._released_this_frame.clear()
        self._held_buttons.clear()
        self._buttons_pressed_this_frame.clear()
        self._buttons_released_this_frame.clear()
        self._scroll_delta = 0.0
        for axis in self._axes.values():
            axis.value = 0.0
            axis.raw_value = 0.0

    # --- Backend feed methods -----------------------------------------------

    def press_key(self, key: Key | str) -> None:
        """Record a key press. Called by the backend adapter."""
        resolved = Key.from_any(key)
        if resolved not in self._held_keys:
            self._pressed_this_frame.add(resolved)
        self._held_keys.add(resolved)

    def release_key(self, key: Key | str) -> None:
        """Record a key release. Called by the backend adapter."""
        resolved = Key.from_any(key)
        self._held_keys.discard(resolved)
        self._released_this_frame.add(resolved)

    def press_mouse_button(self, button: MouseButton | str) -> None:
        """Record a mouse button press."""
        resolved = MouseButton.from_any(button)
        if resolved not in self._held_buttons:
            self._buttons_pressed_this_frame.add(resolved)
        self._held_buttons.add(resolved)

    def release_mouse_button(self, button: MouseButton | str) -> None:
        """Record a mouse button release."""
        resolved = MouseButton.from_any(button)
        self._held_buttons.discard(resolved)
        self._buttons_released_this_frame.add(resolved)

    def set_mouse_position(self, position: Vector2) -> None:
        """Record the mouse cursor position, in screen pixels."""
        self._mouse_position = position

    def add_scroll(self, amount: float) -> None:
        """Accumulate scroll wheel movement for this frame."""
        self._scroll_delta += amount

    # --- Keyboard queries ---------------------------------------------------

    def get_key(self, key: Key | str) -> bool:
        """True every frame the key is held down."""
        return Key.from_any(key) in self._held_keys

    def get_key_down(self, key: Key | str) -> bool:
        """True only on the frame the key was first pressed."""
        return Key.from_any(key) in self._pressed_this_frame

    def get_key_up(self, key: Key | str) -> bool:
        """True only on the frame the key was released."""
        return Key.from_any(key) in self._released_this_frame

    def any_key_down(self) -> bool:
        """True if any key was pressed this frame."""
        return bool(self._pressed_this_frame)

    @property
    def held_keys(self) -> frozenset[Key]:
        """Every key currently held down."""
        return frozenset(self._held_keys)

    # --- Mouse queries ------------------------------------------------------

    def get_mouse_button(self, button: MouseButton | str) -> bool:
        """True every frame the mouse button is held."""
        return MouseButton.from_any(button) in self._held_buttons

    def get_mouse_button_down(self, button: MouseButton | str) -> bool:
        """True only on the frame the button was first pressed."""
        return MouseButton.from_any(button) in self._buttons_pressed_this_frame

    def get_mouse_button_up(self, button: MouseButton | str) -> bool:
        """True only on the frame the button was released."""
        return MouseButton.from_any(button) in self._buttons_released_this_frame

    @property
    def mouse_position(self) -> Vector2:
        """Cursor position in screen pixels (Y down, top-left origin).

        Use `Camera.screen_to_world` to convert this into world space.
        """
        return self._mouse_position

    @property
    def mouse_delta(self) -> Vector2:
        """How far the cursor moved since last frame, in screen pixels."""
        return self._mouse_position - self._previous_mouse_position

    @property
    def scroll_delta(self) -> float:
        """Scroll wheel movement this frame. Positive is scroll up."""
        return self._scroll_delta

    # --- Axes ---------------------------------------------------------------

    def add_axis(
        self,
        name: str,
        negative_keys: Iterable[Key],
        positive_keys: Iterable[Key],
        smoothing: float = DEFAULT_AXIS_SMOOTHING,
    ) -> VirtualAxis:
        """Define or replace a named virtual axis."""
        axis = VirtualAxis(name, negative_keys, positive_keys, smoothing)
        self._axes[name] = axis
        return axis

    def get_axis(self, name: str) -> float:
        """Smoothed -1..1 value for a named axis. Returns 0 if undefined.

        Smoothing gives movement a short ramp-up and ramp-down, which feels
        better than instant full-speed motion for most games.
        """
        axis = self._axes.get(name)
        return axis.value if axis else 0.0

    def get_axis_raw(self, name: str) -> float:
        """Unsmoothed -1, 0, or 1 value for a named axis.

        Preferred for grid-based movement and anything needing an exact
        input reading rather than a feel-good ramp.
        """
        axis = self._axes.get(name)
        return axis.raw_value if axis else 0.0

    def get_movement_vector(self, raw: bool = False) -> Vector2:
        """Combined Horizontal/Vertical axes as a direction vector.

        The result is clamped to length 1, so diagonal movement is not
        faster than orthogonal movement -- a bug beginners hit constantly
        when combining two axes by hand.
        """
        reader = self.get_axis_raw if raw else self.get_axis
        vector = Vector2(reader("Horizontal"), reader("Vertical"))
        return vector.normalized() if vector.sqr_magnitude > 1.0 else vector

    def has_axis(self, name: str) -> bool:
        """Whether an axis with this name is defined."""
        return name in self._axes

    def __repr__(self) -> str:
        return f"<InputManager held={len(self._held_keys)} keys>"
