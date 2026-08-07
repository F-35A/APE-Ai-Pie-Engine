"""Enemy: patrols between two x bounds, damages the player on contact.

Patrol range is captured relative to spawn position in `on_awake` (not
`start`) purely so it's ready the moment anything else might query it --
not load-bearing here the way GameManager's ordering was, but consistent
with "state other things might read belongs in on_awake" as a habit.
"""

from __future__ import annotations

from engine.components.component import Component
from engine.components.registry import component_registry
from engine.components.rigidbody2d import Rigidbody2D
from engine.math.vector2 import Vector2

PATROL_SPEED = 1.5


def _find_game_manager(scene):
    manager_cls = component_registry.try_get("GameManager")
    if manager_cls is None:
        return None
    return scene.find_component(manager_cls)


class Enemy(Component):
    serialized_fields = ("patrol_distance", "speed")

    def __init__(self, patrol_distance: float = 2.0, speed: float = PATROL_SPEED) -> None:
        super().__init__()
        self.patrol_distance = patrol_distance
        self.speed = speed
        self._origin_x = 0.0
        self._direction = 1.0
        self._body: Rigidbody2D | None = None

    def on_awake(self) -> None:
        self._origin_x = self.transform.position.x

    def start(self) -> None:
        self._body = self.get_component(Rigidbody2D)

    def update(self, delta_time: float) -> None:
        if self._body is None:
            return
        offset = self.transform.position.x - self._origin_x
        if offset >= self.patrol_distance:
            self._direction = -1.0
        elif offset <= -self.patrol_distance:
            self._direction = 1.0
        self._body.velocity = Vector2(self._direction * self.speed, self._body.velocity.y)

    def on_collision_enter(self, collision) -> None:
        self._maybe_damage(collision.game_object)

    def on_collision_stay(self, collision) -> None:
        self._maybe_damage(collision.game_object)

    def _maybe_damage(self, other_object) -> None:
        if other_object is None or other_object.name != "Player":
            return
        manager = _find_game_manager(self.game_object.scene)
        if manager is not None:
            manager.take_damage(1)
