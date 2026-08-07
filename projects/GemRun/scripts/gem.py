"""Gem: a collectible pickup.

A trigger, not a solid collider -- picking up a gem must not physically
block the player. On overlap with the player, tells GameManager to add a
gem and destroys itself.

`_find_game_manager` is duplicated here rather than imported from
`player_controller.py` -- see that file's module docstring for why a
plain cross-script `import` doesn't work in this engine (each script
loads under a synthetic namespaced module, not a bare importable name).
This is the accepted, working pattern for this project: a few lines of
registry lookup, copied into every script that needs GameManager, using
only genuinely importable engine code.
"""

from __future__ import annotations

from engine.components.component import Component
from engine.components.registry import component_registry


def _find_game_manager(scene):
    manager_cls = component_registry.try_get("GameManager")
    if manager_cls is None:
        return None
    return scene.find_component(manager_cls)


class Gem(Component):
    def __init__(self) -> None:
        super().__init__()
        self._collected = False

    def on_trigger_enter(self, other) -> None:
        if self._collected:
            return
        if other.game_object is None or other.game_object.name != "Player":
            return

        self._collected = True
        manager = _find_game_manager(self.game_object.scene)
        if manager is not None:
            manager.add_gem()
        self.game_object.destroy()
