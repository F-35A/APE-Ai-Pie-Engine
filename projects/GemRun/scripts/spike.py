"""Spike: an instant-damage hazard.

A trigger (not solid) so the player doesn't physically stop on it -- they
walk/fall through it and take damage, matching the classic platformer
spike feel rather than bouncing off a solid hitbox. GameManager's own
`invulnerable` cooldown (set on any damage event) prevents this from
re-triggering every physics step while the player overlaps it.
"""

from __future__ import annotations

from engine.components.component import Component
from engine.components.registry import component_registry


def _find_game_manager(scene):
    manager_cls = component_registry.try_get("GameManager")
    if manager_cls is None:
        return None
    return scene.find_component(manager_cls)


class Spike(Component):
    def on_trigger_enter(self, other) -> None:
        self._maybe_damage(other)

    def on_trigger_stay(self, other) -> None:
        self._maybe_damage(other)

    def _maybe_damage(self, other) -> None:
        if other.game_object is None or other.game_object.name != "Player":
            return
        manager = _find_game_manager(self.game_object.scene)
        if manager is not None:
            manager.take_damage(1)
