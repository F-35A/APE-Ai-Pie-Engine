"""Input subsystem.

Re-exports the public API so user scripts can write a single import:

    from engine.input import Input, Key, MouseButton
"""

from engine.input.input import Input, bind, current
from engine.input.input_manager import InputManager, VirtualAxis
from engine.input.keys import Key, MouseButton

__all__ = [
    "Input",
    "InputManager",
    "Key",
    "MouseButton",
    "VirtualAxis",
    "bind",
    "current",
]
