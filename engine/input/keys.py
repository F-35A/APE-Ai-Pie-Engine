"""Backend-agnostic key and mouse button identifiers.

These are the engine's own enums, deliberately NOT pygame constants. User
scripts write `Key.SPACE`, and the `pygame_backend` module maps SDL
keycodes onto these. That keeps the input abstraction as replaceable as the
rendering one -- and, just as importantly, keeps key names stable and
readable in scene files and in AI tool calls, where an integer SDL scancode
would be meaningless.

Values are lowercase strings rather than auto-numbered ints so that a
serialized keybinding reads `"space"` instead of `27`.
"""

from __future__ import annotations

from enum import Enum


class Key(str, Enum):
    """A keyboard key.

    Subclasses `str` so `Key.SPACE == "space"` is True, which makes
    keybindings from JSON config files and AI tool calls work without
    explicit conversion.
    """

    # Letters
    A = "a"
    B = "b"
    C = "c"
    D = "d"
    E = "e"
    F = "f"
    G = "g"
    H = "h"
    I = "i"
    J = "j"
    K = "k"
    L = "l"
    M = "m"
    N = "n"
    O = "o"
    P = "p"
    Q = "q"
    R = "r"
    S = "s"
    T = "t"
    U = "u"
    V = "v"
    W = "w"
    X = "x"
    Y = "y"
    Z = "z"

    # Digits
    NUM_0 = "0"
    NUM_1 = "1"
    NUM_2 = "2"
    NUM_3 = "3"
    NUM_4 = "4"
    NUM_5 = "5"
    NUM_6 = "6"
    NUM_7 = "7"
    NUM_8 = "8"
    NUM_9 = "9"

    # Arrows
    LEFT = "left"
    RIGHT = "right"
    UP = "up"
    DOWN = "down"

    # Common controls
    SPACE = "space"
    ENTER = "enter"
    ESCAPE = "escape"
    TAB = "tab"
    BACKSPACE = "backspace"
    DELETE = "delete"
    SHIFT = "shift"
    CTRL = "ctrl"
    ALT = "alt"

    # Function keys
    F1 = "f1"
    F2 = "f2"
    F3 = "f3"
    F4 = "f4"
    F5 = "f5"
    F6 = "f6"
    F7 = "f7"
    F8 = "f8"
    F9 = "f9"
    F10 = "f10"
    F11 = "f11"
    F12 = "f12"

    @staticmethod
    def from_any(value: "Key | str") -> "Key":
        """Coerce a string or Key into a Key.

        Raises:
            ValueError: If the name matches no known key.
        """
        if isinstance(value, Key):
            return value
        try:
            return Key(str(value).lower())
        except ValueError as exc:
            raise ValueError(f"Unknown key '{value}'") from exc


class MouseButton(str, Enum):
    """A mouse button."""

    LEFT = "left"
    MIDDLE = "middle"
    RIGHT = "right"

    @staticmethod
    def from_any(value: "MouseButton | str") -> "MouseButton":
        """Coerce a string or MouseButton into a MouseButton."""
        if isinstance(value, MouseButton):
            return value
        try:
            return MouseButton(str(value).lower())
        except ValueError as exc:
            raise ValueError(f"Unknown mouse button '{value}'") from exc
