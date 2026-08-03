"""RenderSystem tests.

These use a `FakeRenderer` that records draw calls instead of drawing.
Testing against the abstract `Renderer` interface rather than pygame is the
payoff of the backend abstraction: these tests are fast, deterministic, and
need no display -- and they would still pass unchanged if the backend were
swapped for OpenGL.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from engine.components.camera import Camera
from engine.components.sprite_renderer import SpriteRenderer
from engine.math.vector2 import Vector2
from engine.rendering.color import Color
from engine.rendering.render_system import RenderSystem
from engine.rendering.renderer import Renderer, Texture
from engine.resources.resource_manager import ResourceManager
from engine.scene.scene import Scene


class FakeRenderer(Renderer):
    """Records draw calls so tests can assert on them."""

    def __init__(self, width: int = 800, height: int = 600) -> None:
        self._size = (width, height)
        self.clear_colors: list[Color] = []
        self.texture_calls: list[dict[str, Any]] = []
        self.rect_calls: list[dict[str, Any]] = []
        self.frames_ended = 0

    @property
    def size(self) -> tuple[int, int]:
        return self._size

    def begin_frame(self, clear_color: Color) -> None:
        self.clear_colors.append(clear_color)

    def end_frame(self) -> None:
        self.frames_ended += 1

    def draw_texture(self, texture, screen_position, scale, rotation, tint,
                     flip_x=False, flip_y=False) -> None:
        self.texture_calls.append({
            "texture": texture, "position": screen_position, "scale": scale,
            "rotation": rotation, "tint": tint, "flip_x": flip_x, "flip_y": flip_y,
        })

    def draw_rect(self, screen_position, size, color, rotation=0.0) -> None:
        self.rect_calls.append({
            "position": screen_position, "size": size,
            "color": color, "rotation": rotation,
        })

    def load_texture(self, path: Path | str) -> Texture:
        return Texture(object(), 100, 100, Path(path))

    def create_blank_texture(self, width: int, height: int, color: Color) -> Texture:
        return Texture(object(), width, height, None)

    def cut_subimage(self, texture, x, y, width, height) -> Texture:
        return Texture(object(), width, height, texture.source_path)

    def render_text_texture(self, text, font_size, color) -> Texture:
        # A rough but deterministic size estimate, good enough for layout
        # tests that don't need pixel-accurate font metrics.
        width = max(1, len(text or " ") * font_size // 2)
        return Texture(object(), width, font_size, None)

    @property
    def draw_count(self) -> int:
        return len(self.texture_calls) + len(self.rect_calls)


@pytest.fixture
def system(tmp_path):
    renderer = FakeRenderer()
    resources = ResourceManager(tmp_path, renderer)
    return RenderSystem(renderer, resources), renderer


def make_scene_with_camera() -> tuple[Scene, Camera]:
    scene = Scene("Test")
    camera_obj = scene.create_object("Main Camera")
    camera = Camera(orthographic_size=5.0)
    camera_obj.add_component(camera)
    return scene, camera


# --- Basic rendering ---------------------------------------------------------


def test_render_with_no_scene_is_safe(system) -> None:
    render_system, renderer = system
    render_system.render(None)
    assert renderer.frames_ended == 1


def test_clears_to_camera_background(system) -> None:
    render_system, renderer = system
    scene, camera = make_scene_with_camera()
    camera.background_color = Color(11, 22, 33)

    render_system.render(scene)

    assert renderer.clear_colors[0] == Color(11, 22, 33)


def test_sprite_without_texture_draws_placeholder_rect(system) -> None:
    render_system, renderer = system
    scene, _ = make_scene_with_camera()
    obj = scene.create_object("Player")
    obj.add_component(SpriteRenderer(color=Color.red()))

    render_system.render(scene)

    assert len(renderer.rect_calls) == 1
    assert renderer.rect_calls[0]["color"] == Color.red()


def test_placeholder_is_positioned_at_screen_center_for_origin_object(system) -> None:
    render_system, renderer = system
    scene, _ = make_scene_with_camera()
    scene.create_object("Player").add_component(SpriteRenderer())

    render_system.render(scene)

    assert renderer.rect_calls[0]["position"].approximately(Vector2(400, 300))


def test_sprite_with_texture_draws_texture(system, tmp_path) -> None:
    render_system, renderer = system
    scene, _ = make_scene_with_camera()

    image = tmp_path / "player.png"
    image.write_bytes(b"fake")
    obj = scene.create_object("Player")
    obj.add_component(SpriteRenderer(sprite_path="player.png"))

    render_system.render(scene)

    assert len(renderer.texture_calls) == 1
    assert len(renderer.rect_calls) == 0


# --- Visibility rules --------------------------------------------------------


def test_invisible_sprite_is_skipped(system) -> None:
    render_system, renderer = system
    scene, _ = make_scene_with_camera()
    sprite = SpriteRenderer()
    sprite.visible = False
    scene.create_object("Player").add_component(sprite)

    render_system.render(scene)

    assert renderer.draw_count == 0


def test_disabled_component_is_skipped(system) -> None:
    render_system, renderer = system
    scene, _ = make_scene_with_camera()
    sprite = SpriteRenderer()
    sprite.enabled = False
    scene.create_object("Player").add_component(sprite)

    render_system.render(scene)

    assert renderer.draw_count == 0


def test_inactive_game_object_is_skipped(system) -> None:
    render_system, renderer = system
    scene, _ = make_scene_with_camera()
    obj = scene.create_object("Player")
    obj.add_component(SpriteRenderer())
    obj.active = False

    render_system.render(scene)

    assert renderer.draw_count == 0


def test_offscreen_sprite_is_culled(system) -> None:
    render_system, renderer = system
    scene, _ = make_scene_with_camera()
    obj = scene.create_object("FarAway")
    obj.add_component(SpriteRenderer())
    obj.transform.position = Vector2(0, 500)

    render_system.render(scene)

    assert renderer.draw_count == 0
    assert render_system.last_culled_count == 1


# --- Sorting -----------------------------------------------------------------


def test_sorting_layer_controls_draw_order(system) -> None:
    render_system, renderer = system
    scene, _ = make_scene_with_camera()

    background = SpriteRenderer(color=Color(1, 1, 1), sorting_layer=0)
    foreground = SpriteRenderer(color=Color(2, 2, 2), sorting_layer=10)
    # Added foreground-first on purpose: sorting must override insertion order.
    scene.create_object("FG").add_component(foreground)
    scene.create_object("BG").add_component(background)

    render_system.render(scene)

    drawn_colors = [call["color"] for call in renderer.rect_calls]
    assert drawn_colors == [Color(1, 1, 1), Color(2, 2, 2)]


def test_order_in_layer_breaks_ties(system) -> None:
    render_system, renderer = system
    scene, _ = make_scene_with_camera()

    first = SpriteRenderer(color=Color(1, 1, 1), sorting_layer=0, order_in_layer=1)
    second = SpriteRenderer(color=Color(2, 2, 2), sorting_layer=0, order_in_layer=5)
    scene.create_object("B").add_component(second)
    scene.create_object("A").add_component(first)

    render_system.render(scene)

    assert [c["color"] for c in renderer.rect_calls] == [Color(1, 1, 1), Color(2, 2, 2)]


def test_lower_objects_draw_in_front_by_default(system) -> None:
    """Top-down convention: lower on screen = closer to viewer = drawn later."""
    render_system, renderer = system
    scene, _ = make_scene_with_camera()

    high = scene.create_object("High")
    high.add_component(SpriteRenderer(color=Color(1, 1, 1)))
    high.transform.position = Vector2(0, 3)

    low = scene.create_object("Low")
    low.add_component(SpriteRenderer(color=Color(2, 2, 2)))
    low.transform.position = Vector2(0, -3)

    render_system.render(scene)

    # The higher object (larger world Y) is drawn first, so the lower one covers it.
    assert [c["color"] for c in renderer.rect_calls] == [Color(1, 1, 1), Color(2, 2, 2)]


# --- Camera selection --------------------------------------------------------


def test_highest_depth_camera_wins(system) -> None:
    render_system, renderer = system
    scene = Scene("Test")

    low = Camera(background_color=Color(1, 1, 1), depth=0)
    high = Camera(background_color=Color(2, 2, 2), depth=5)
    scene.create_object("CamA").add_component(low)
    scene.create_object("CamB").add_component(high)

    render_system.render(scene)

    assert renderer.clear_colors[0] == Color(2, 2, 2)


def test_scene_without_camera_still_renders(system) -> None:
    """A beginner who forgets to add a Camera should still see their objects."""
    render_system, renderer = system
    scene = Scene("NoCamera")
    scene.create_object("Player").add_component(SpriteRenderer())

    render_system.render(scene)

    assert renderer.draw_count == 1


def test_disabled_camera_is_ignored(system) -> None:
    render_system, renderer = system
    scene = Scene("Test")
    camera = Camera(background_color=Color(9, 9, 9))
    camera.enabled = False
    scene.create_object("Cam").add_component(camera)

    render_system.render(scene)

    assert renderer.clear_colors[0] != Color(9, 9, 9)


# --- Hierarchy integration ---------------------------------------------------


def test_child_sprite_follows_parent_transform(system) -> None:
    render_system, renderer = system
    scene, camera = make_scene_with_camera()

    parent = scene.create_object("Parent")
    parent.transform.position = Vector2(2, 0)
    child = scene.create_object("Child", parent=parent)
    child.transform.position = Vector2(1, 0)
    child.add_component(SpriteRenderer())

    render_system.render(scene)

    expected = camera.world_to_screen(Vector2(3, 0))
    assert renderer.rect_calls[0]["position"].approximately(expected)


def test_draw_and_cull_counts_are_reported(system) -> None:
    render_system, renderer = system
    scene, _ = make_scene_with_camera()

    scene.create_object("Visible").add_component(SpriteRenderer())
    far = scene.create_object("Culled")
    far.add_component(SpriteRenderer())
    far.transform.position = Vector2(999, 999)

    render_system.render(scene)

    assert render_system.last_draw_count == 1
    assert render_system.last_culled_count == 1
