"""Tests for AnimationSystem using a fake renderer (no real image files)."""

import pytest

from engine.animation.animation_system import AnimationSystem
from engine.components.animator import Animator
from engine.components.sprite_renderer import SpriteRenderer
from engine.scene.scene import Scene
from engine.tilemap.tileset import TilesetLoader
from tests.rendering.test_render_system import FakeRenderer
from tests.tilemap.test_tileset import make_source_image


@pytest.fixture
def system(tmp_path):
    renderer = FakeRenderer()
    loader = TilesetLoader(renderer, tmp_path)
    make_source_image(tmp_path / "walk.png", tile_size=16, columns=4, rows=1)
    return AnimationSystem(loader), renderer


def build(scene, **kwargs):
    obj = scene.create_object("Hero")
    obj.add_component(SpriteRenderer())
    animator = Animator(sheet_path="walk.png", frame_width=16, frame_height=16, **kwargs)
    obj.add_component(animator)
    return obj, animator


def test_sprite_renderer_gets_a_texture_after_update(system) -> None:
    animation_system, _ = system
    scene = Scene("T")
    obj, animator = build(scene, frame_count=4, fps=10, loop=True)

    animation_system.update(scene, 1 / 60)

    sprite = obj.get_component(SpriteRenderer)
    assert sprite.texture is not None


def test_frame_changes_update_the_texture(system) -> None:
    animation_system, _ = system
    scene = Scene("T")
    obj, animator = build(scene, frame_count=4, fps=10, loop=True)
    sprite = obj.get_component(SpriteRenderer)

    animation_system.update(scene, 1 / 60)
    first_texture = sprite.texture

    for _ in range(10):  # advance well past one frame boundary
        animation_system.update(scene, 1 / 60)

    assert sprite.texture is not first_texture
    assert animator.current_frame != 0


def test_paused_animator_keeps_same_texture(system) -> None:
    animation_system, _ = system
    scene = Scene("T")
    obj, animator = build(scene, frame_count=4, fps=10, loop=True)
    animator.playing = False
    sprite = obj.get_component(SpriteRenderer)

    animation_system.update(scene, 1 / 60)
    first_texture = sprite.texture
    for _ in range(30):
        animation_system.update(scene, 1 / 60)

    assert sprite.texture is first_texture


def test_disabled_animator_is_skipped(system) -> None:
    animation_system, _ = system
    scene = Scene("T")
    obj, animator = build(scene, frame_count=4, fps=10)
    animator.enabled = False
    sprite = obj.get_component(SpriteRenderer)

    animation_system.update(scene, 1 / 60)

    assert sprite.texture is None


def test_inactive_object_is_skipped(system) -> None:
    animation_system, _ = system
    scene = Scene("T")
    obj, animator = build(scene, frame_count=4, fps=10)
    obj.active = False

    animation_system.update(scene, 1 / 60)  # must not raise
    assert obj.get_component(SpriteRenderer).texture is None


def test_no_scene_is_safe() -> None:
    AnimationSystem().update(None, 1 / 60)  # must not raise


def test_no_tileset_loader_is_safe() -> None:
    scene = Scene("T")
    obj = scene.create_object("Hero")
    obj.add_component(SpriteRenderer())
    obj.add_component(Animator(sheet_path="walk.png", frame_count=4))

    AnimationSystem(tileset_loader=None).update(scene, 1 / 60)  # must not raise


def test_missing_sheet_does_not_crash(system) -> None:
    animation_system, _ = system
    scene = Scene("T")
    obj = scene.create_object("Hero")
    obj.add_component(SpriteRenderer())
    obj.add_component(Animator(sheet_path="ghost.png", frame_count=4))

    animation_system.update(scene, 1 / 60)  # must not raise


def test_disabled_system_does_nothing(system) -> None:
    animation_system, _ = system
    animation_system.enabled = False
    scene = Scene("T")
    obj, _ = build(scene, frame_count=4, fps=10)

    animation_system.update(scene, 1 / 60)

    assert obj.get_component(SpriteRenderer).texture is None
