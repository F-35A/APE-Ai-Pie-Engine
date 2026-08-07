"""GameManager: owns run state (lives, gems, current level) for Gem Run.

Cross-scene state without a "persistent GameObject" feature
--------------------------------------------------------------
Every scene is fully destroyed and rebuilt on transition (see
`SceneManager`), so a GameManager placed in Level1 does not survive into
Level2 -- there is a *new* GameManager object in each level's scene file.
What makes state feel continuous across levels is that every one of those
GameManager instances reads and writes through the exact same
`SaveSystem` instance, reached via `self.game_object.scene.app.save` --
`scene.app` is the one thing that genuinely persists across every scene
switch, because the `Application` itself is never torn down.

Current-run values (lives, gems, level) use `autosave=False` and an
explicit `save()` only at checkpoints (level complete, game over) --
writing to disk on every single gem pickup would be wasteful. The
permanent `best_score` is saved immediately whenever it improves, since
there's no "checkpoint" moment on the way to a new high score.
"""

from __future__ import annotations

from engine.components.component import Component

STARTING_LIVES = 3
DAMAGE_COOLDOWN_SECONDS = 1.0


class GameManager(Component):
    """Tracks the current run and talks to SaveSystem for persistence."""

    def __init__(self) -> None:
        super().__init__()
        self.lives = STARTING_LIVES
        self.gems = 0
        self.level = 1
        self._damage_cooldown_remaining = 0.0

    def on_awake(self) -> None:
        # Loading here, not in start(), is load-bearing: on_awake is
        # guaranteed to finish for every object in the scene before any
        # object's start (or update) runs -- see the real bug this fixed,
        # documented in Component's module docstring. Loading in start()
        # let another object's update() call take_damage() on a
        # not-yet-initialized GameManager, then have this object's own
        # deferred start() silently overwrite that change moments later.
        #
        # `or default` (not just `.get(key, default)`) is deliberate
        # belt-and-suspenders: this project clears in-progress state with
        # SaveSystem.delete(), which is what actually makes `.get` fall
        # back to these defaults -- but a defensive fallback here means a
        # stray `set(key, None)` elsewhere doesn't crash `take_damage`
        # with `None - 1` the way an earlier version of this file did.
        save = self._save
        self.lives = save.get("_current_lives", STARTING_LIVES) or STARTING_LIVES
        self.gems = save.get("_current_gems", 0) or 0
        self.level = save.get("_current_level", 1) or 1

    def update(self, delta_time: float) -> None:
        if self._damage_cooldown_remaining > 0:
            self._damage_cooldown_remaining -= delta_time

    @property
    def _save(self):
        return self.game_object.scene.app.save

    @property
    def invulnerable(self) -> bool:
        """Whether the player should currently ignore damage sources."""
        return self._damage_cooldown_remaining > 0

    # --- Gameplay events, called by Gem/Spike/Enemy/GoalFlag scripts -----------

    def add_gem(self) -> None:
        self.gems += 1
        self._persist_run()

    def take_damage(self, amount: int = 1) -> None:
        if self.invulnerable:
            return
        self.lives -= amount
        self._damage_cooldown_remaining = DAMAGE_COOLDOWN_SECONDS
        self._persist_run()
        if self.lives <= 0:
            self._game_over()

    def complete_level(self) -> None:
        save = self._save
        best = max(save.get("best_score", 0), self.gems)
        save.set("best_score", best)  # autosaves immediately: a new high
                                       # score is worth persisting on its own.

        next_level = self.level + 1
        if next_level > 3:
            save.delete("_current_lives", autosave=False)
            save.delete("_current_gems", autosave=False)
            save.delete("_current_level", autosave=False)
            save.save()
            self.game_object.scene.app.scenes.load_scene_by_name("WinScreen")
            return

        self.level = next_level
        self._persist_run()
        self.game_object.scene.app.scenes.load_scene_by_name(f"Level{next_level}")

    def _game_over(self) -> None:
        save = self._save
        best = max(save.get("best_score", 0), self.gems)
        save.set("best_score", best)
        save.delete("_current_lives", autosave=False)
        save.delete("_current_gems", autosave=False)
        save.delete("_current_level", autosave=False)
        save.save()
        self.game_object.scene.app.scenes.load_scene_by_name("GameOverScreen")

    def _persist_run(self) -> None:
        save = self._save
        save.set("_current_lives", self.lives, autosave=False)
        save.set("_current_gems", self.gems, autosave=False)
        save.set("_current_level", self.level, autosave=False)
        save.save()

    @staticmethod
    def reset_run(save) -> None:
        """Clear in-progress state, called by the Restart button."""
        save.delete("_current_lives", autosave=False)
        save.delete("_current_gems", autosave=False)
        save.delete("_current_level", autosave=False)
        save.save()


def find_manager(scene):
    """Look up the active GameManager the same way every other gameplay
    script in this project reaches it -- through the registry (so scripts
    never need to import each other's classes directly) and
    Scene.find_component (which only needs the class, not an instance).
    """
    from engine.components.registry import component_registry as registry

    manager_cls = registry.get("GameManager")
    return scene.find_component(manager_cls)
