"""CameraFollow: smoothly tracks the player horizontally, fixed vertically.

Vertical stays fixed rather than following the player's jump arc -- a
bobbing camera on every jump reads as noisy in a small level like these;
horizontal-only follow is the standard side-scroller default.
"""

from __future__ import annotations

from engine.components.component import Component
from engine.math.vector2 import Vector2

FOLLOW_SPEED = 4.0


class CameraFollow(Component):
    def __init__(self) -> None:
        super().__init__()
        self._target = None
        self._fixed_y = 0.0

    def start(self) -> None:
        self._fixed_y = self.transform.position.y
        if self.game_object.scene is not None:
            self._target = self.game_object.scene.find("Player")

    def update(self, delta_time: float) -> None:
        if self._target is None:
            return
        current = self.transform.position
        goal_x = self._target.transform.world_position.x
        factor = min(1.0, FOLLOW_SPEED * delta_time)
        new_x = current.x + (goal_x - current.x) * factor
        self.transform.position = Vector2(new_x, self._fixed_y)
