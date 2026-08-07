"""Hud: keeps a UIText element in sync with GameManager each frame."""

from __future__ import annotations

from engine.components.component import Component
from engine.components.registry import component_registry
from engine.components.ui_text import UIText


def _find_game_manager(scene):
    manager_cls = component_registry.try_get("GameManager")
    if manager_cls is None:
        return None
    return scene.find_component(manager_cls)


class Hud(Component):
    def __init__(self) -> None:
        super().__init__()
        self._text: UIText | None = None
        self._manager = None

    def start(self) -> None:
        self._text = self.get_component(UIText)
        self._manager = _find_game_manager(self.game_object.scene)

    def update(self, delta_time: float) -> None:
        if self._text is None:
            return
        if self._manager is None:
            self._manager = _find_game_manager(self.game_object.scene)
            if self._manager is None:
                return
        self._text.text = (
            f"Lives: {self._manager.lives}   "
            f"Gems: {self._manager.gems}   "
            f"Level: {self._manager.level}"
        )
