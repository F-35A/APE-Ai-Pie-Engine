"""Example user script for AI Pie Engine.

Every `.py` file in a project's `scripts/` folder is loaded automatically,
and any `Component` subclass it defines becomes available in the editor's
Add Component menu and usable in scene files.

Try it: run `python main.py`, then edit the `speed` default below and save.
The change takes effect within half a second, without restarting -- and the
player keeps its current position, because hot reload preserves serialized
properties.

Files whose names start with `_` are skipped, so helper modules can live
here too without being auto-imported.
"""

from __future__ import annotations

import math

from engine.components.component import Component
from engine.components.sprite_renderer import SpriteRenderer
from engine.input import Input, Key
from engine.math.vector2 import Vector2
from engine.rendering.color import Color


class Patroller(Component):
    """Moves back and forth between two points.

    Anything listed in `serialized_fields` is saved into scene files, shown
    in the Inspector, editable by an AI agent, and preserved across a hot
    reload. Anything else (like `_elapsed` below) is runtime-only state.
    """

    serialized_fields = ("distance", "speed")

    def __init__(self, distance: float = 3.0, speed: float = 1.5) -> None:
        super().__init__()
        self.distance = distance
        self.speed = speed
        self._origin = Vector2.zero()
        self._elapsed = 0.0

    def start(self) -> None:
        """Runs once before the first update -- and again after a hot reload."""
        self._origin = self.transform.position

    def update(self, delta_time: float) -> None:
        self._elapsed += delta_time
        offset = math.sin(self._elapsed * self.speed) * self.distance
        self.transform.position = Vector2(self._origin.x + offset, self._origin.y)


class Blinker(Component):
    """Fades its sprite in and out."""

    serialized_fields = ("speed",)

    def __init__(self, speed: float = 3.0) -> None:
        super().__init__()
        self.speed = speed
        self._elapsed = 0.0
        self._sprite: SpriteRenderer | None = None

    def start(self) -> None:
        self._sprite = self.get_component(SpriteRenderer)

    def update(self, delta_time: float) -> None:
        if self._sprite is None:
            return
        self._elapsed += delta_time
        alpha = int(130 + 125 * abs(math.sin(self._elapsed * self.speed)))
        self._sprite.color = self._sprite.color.with_alpha(alpha)


class KeyPressLogger(Component):
    """Prints to the Console whenever a key is pressed.

    A small example of reading input from a user script.
    """

    serialized_fields = ("enabled_logging",)

    def __init__(self, enabled_logging: bool = False) -> None:
        super().__init__()
        self.enabled_logging = enabled_logging

    def update(self, delta_time: float) -> None:
        if not self.enabled_logging:
            return
        if Input.any_key_down():
            print(f"[KeyPressLogger] keys held: {sorted(Input.get_key(k) for k in [])}")
