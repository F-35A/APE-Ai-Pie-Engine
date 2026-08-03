"""Phase 4 milestone demo -- a controllable game.

Run with:
    python main.py

Controls:
    WASD / Arrows  Move the player
    Shift          Sprint
    Space          Change the player's color
    Left click     Spawn a coin at the cursor
    Right click    Move the camera to the cursor
    R              Reset the scene
    Escape         Quit

Every script below uses only public engine APIs -- exactly what a user of
AI Pie Engine would write. No art assets required.
"""

from __future__ import annotations

import logging
import random
from pathlib import Path

from engine.components.camera import Camera
from engine.components.component import Component
from engine.components.registry import component_registry
from engine.components.sprite_renderer import SpriteRenderer
from engine.core.application import Application
from engine.input import Input, Key, MouseButton
from engine.math.vector2 import Vector2
from engine.rendering.color import Color
from engine.scene.scene import Scene

DEMO_PROJECT_ROOT = Path(__file__).parent / "projects" / "DemoProject"


# --- User scripts ------------------------------------------------------------


@component_registry.register
class PlayerController(Component):
    """Moves the GameObject with WASD/arrow keys."""

    serialized_fields = ("speed", "sprint_multiplier")

    def __init__(self, speed: float = 6.0, sprint_multiplier: float = 2.0) -> None:
        super().__init__()
        self.speed = speed
        self.sprint_multiplier = sprint_multiplier
        self._sprite: SpriteRenderer | None = None

    def start(self) -> None:
        self._sprite = self.get_component(SpriteRenderer)

    def update(self, delta_time: float) -> None:
        # One call handles arrows, WASD, smoothing, and diagonal clamping.
        movement = Input.get_movement_vector()
        speed = self.speed
        if Input.get_key(Key.SHIFT):
            speed *= self.sprint_multiplier

        self.transform.translate(movement * speed * delta_time)

        # Face the direction of travel.
        if self._sprite is not None and abs(movement.x) > 0.01:
            self._sprite.flip_x = movement.x < 0

        # get_key_down fires once per press -- not every frame it's held.
        if Input.get_key_down(Key.SPACE) and self._sprite is not None:
            self._sprite.color = Color(
                random.randint(80, 255), random.randint(80, 255), random.randint(80, 255)
            )


@component_registry.register
class CameraFollow(Component):
    """Smoothly follows a target GameObject, and jumps on right-click."""

    serialized_fields = ("smoothing",)

    def __init__(self, target_name: str = "Player", smoothing: float = 4.0) -> None:
        super().__init__()
        self.target_name = target_name
        self.smoothing = smoothing
        self._target = None
        self._camera: Camera | None = None

    def start(self) -> None:
        self._camera = self.get_component(Camera)
        if self.game_object.scene is not None:
            self._target = self.game_object.scene.find(self.target_name)

    def update(self, delta_time: float) -> None:
        if Input.get_mouse_button_down(MouseButton.RIGHT) and self._camera is not None:
            # Screen pixels -> world units, via the camera that drew them.
            self.transform.position = self._camera.screen_to_world(Input.mouse_position())
            return

        if self._target is None:
            return
        current = self.transform.position
        goal = self._target.transform.world_position
        factor = min(1.0, self.smoothing * delta_time)
        self.transform.position = current + (goal - current) * factor


@component_registry.register
class CoinSpawner(Component):
    """Spawns a coin at the cursor on left-click."""

    def __init__(self) -> None:
        super().__init__()
        self._camera: Camera | None = None
        self.spawned = 0

    def start(self) -> None:
        scene = self.game_object.scene
        self._camera = scene.find_component(Camera) if scene else None

    def update(self, delta_time: float) -> None:
        if not Input.get_mouse_button_down(MouseButton.LEFT):
            return
        if self._camera is None or self.game_object.scene is None:
            return

        world_point = self._camera.screen_to_world(Input.mouse_position())
        coin = self.game_object.scene.create_object(f"Coin{self.spawned}")
        coin.add_component(
            SpriteRenderer(color=Color(255, 205, 70), size=Vector2(0.35, 0.35),
                           sorting_layer=2)
        )
        coin.add_component(Pulser())
        coin.transform.position = world_point
        self.spawned += 1


@component_registry.register
class Pulser(Component):
    """Gently pulses its GameObject's scale."""

    serialized_fields = ("speed", "amount")

    def __init__(self, speed: float = 6.0, amount: float = 0.18) -> None:
        super().__init__()
        self.speed = speed
        self.amount = amount
        self._elapsed = 0.0

    def update(self, delta_time: float) -> None:
        import math

        self._elapsed += delta_time
        factor = 1.0 + math.sin(self._elapsed * self.speed) * self.amount
        self.transform.scale = Vector2(factor, factor)


@component_registry.register
class DemoController(Component):
    """Handles global demo keys: Escape to quit, R to reset."""

    def __init__(self, app: Application | None = None) -> None:
        super().__init__()
        self.app = app

    def update(self, delta_time: float) -> None:
        if self.app is None:
            return
        if Input.get_key_down(Key.ESCAPE):
            self.app.request_quit()
        if Input.get_key_down(Key.R):
            self.app.scenes.set_active_scene(build_demo_scene(self.app))


# --- Scene construction ------------------------------------------------------


def build_demo_scene(app: Application | None = None) -> Scene:
    """Build the demo scene using only public engine APIs."""
    scene = Scene("Playable")

    camera_object = scene.create_object("Main Camera")
    camera_object.add_component(
        Camera(orthographic_size=6.0, background_color=Color(22, 24, 34))
    )
    camera_object.add_component(CameraFollow(target_name="Player"))
    camera_object.add_component(CoinSpawner())
    camera_object.add_component(DemoController(app))

    ground = scene.create_object("Ground")
    ground.add_component(
        SpriteRenderer(color=Color(46, 52, 70), size=Vector2(40, 1.5), sorting_layer=-10)
    )
    ground.transform.position = Vector2(0, -4.5)

    # Static scenery, so movement is visible.
    for index in range(-4, 5):
        pillar = scene.create_object(f"Pillar{index}")
        shade = 60 + (index % 3) * 18
        pillar.add_component(
            SpriteRenderer(color=Color(shade, shade + 12, shade + 30),
                           size=Vector2(0.6, 2.2), sorting_layer=-5)
        )
        pillar.transform.position = Vector2(index * 3.0, -2.7)

    player = scene.create_object("Player")
    player.add_component(
        SpriteRenderer(color=Color(90, 175, 255), size=Vector2(1.0, 1.4), sorting_layer=1)
    )
    player.add_component(PlayerController(speed=6.0))

    # A child object, to show the hierarchy following automatically.
    hat = scene.create_object("Hat", parent=player)
    hat.add_component(
        SpriteRenderer(color=Color(255, 120, 140), size=Vector2(0.7, 0.3), sorting_layer=2)
    )
    hat.transform.position = Vector2(0, 0.85)

    return scene


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="[%(name)s] %(message)s")

    app = Application(project_root=DEMO_PROJECT_ROOT)
    app.scenes.set_active_scene(build_demo_scene(app))

    print(__doc__)
    app.run()


if __name__ == "__main__":
    main()
