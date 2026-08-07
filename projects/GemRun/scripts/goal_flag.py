"""GoalFlag: reaching it completes the level."""

from __future__ import annotations

from engine.components.component import Component
from engine.components.registry import component_registry


def _find_game_manager(scene):
    manager_cls = component_registry.try_get("GameManager")
    if manager_cls is None:
        return None
    return scene.find_component(manager_cls)


class GoalFlag(Component):
    def __init__(self) -> None:
        super().__init__()
        self._triggered = False

    def on_trigger_enter(self, other) -> None:
        if self._triggered:
            return
        if other.game_object is None or other.game_object.name != "Player":
            return
        self._triggered = True
        manager = _find_game_manager(self.game_object.scene)
        if manager is not None:
            manager.complete_level()
