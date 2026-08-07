"""End-screen scripts: Win and Game Over, each with a Restart button and
a summary label reading straight from SaveSystem.

Both screens are read-only with respect to run state -- they display
`best_score` (already persisted by GameManager before either screen
loads) and, on Restart, clear the in-progress run markers and load
Level1. Neither screen needs its own GameManager; SaveSystem is reached
the same way every gameplay script reaches it, through `scene.app.save`.
"""

from __future__ import annotations

from engine.components.button import Button
from engine.components.component import Component
from engine.components.ui_text import UIText


class EndScreenSummary(Component):
    """Shows the persisted best score on a Win/Game Over screen."""

    def __init__(self, prefix: str = "Best score: ") -> None:
        super().__init__()
        self.prefix = prefix
        self._text: UIText | None = None
        self._shown = False

    def start(self) -> None:
        self._text = self.get_component(UIText)

    def update(self, delta_time: float) -> None:
        if self._shown or self._text is None:
            return
        best = self.game_object.scene.app.save.get("best_score", 0)
        self._text.text = f"{self.prefix}{best}"
        self._shown = True


class RestartButton(Component):
    """Clears the in-progress run and returns to Level1."""

    def on_click(self) -> None:
        save = self.game_object.scene.app.save
        save.delete("_current_lives", autosave=False)
        save.delete("_current_gems", autosave=False)
        save.delete("_current_level", autosave=False)
        save.save()
        self.game_object.scene.app.scenes.load_scene_by_name("Level1")
