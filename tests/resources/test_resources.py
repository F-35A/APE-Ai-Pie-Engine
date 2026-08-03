from pathlib import Path

from engine.components.sprite_renderer import SpriteRenderer
from engine.math.vector2 import Vector2
from engine.rendering.color import Color
from engine.resources.resource_manager import ResourceManager
from tests.rendering.test_render_system import FakeRenderer


# --- SpriteRenderer ----------------------------------------------------------


def test_defaults() -> None:
    sprite = SpriteRenderer()
    assert sprite.sprite_path == ""
    assert sprite.color == Color.white()
    assert sprite.visible is True
    assert sprite.has_sprite is False


def test_sort_key() -> None:
    sprite = SpriteRenderer(sorting_layer=2, order_in_layer=7)
    assert sprite.sort_key == (2, 7)


def test_needs_reload_tracks_path_changes() -> None:
    sprite = SpriteRenderer(sprite_path="a.png")
    assert sprite.needs_reload() is True

    sprite.mark_loaded(None)
    assert sprite.needs_reload() is False

    # An AI agent or the Inspector changing the path must trigger a reload.
    sprite.sprite_path = "b.png"
    assert sprite.needs_reload() is True


def test_serialization_round_trip() -> None:
    sprite = SpriteRenderer(sprite_path="assets/player.png", sorting_layer=3)
    sprite.color = Color(10, 20, 30, 40)
    sprite.size = Vector2(2, 4)
    sprite.flip_x = True

    data = sprite.to_dict()
    assert data["type"] == "SpriteRenderer"
    assert data["properties"]["color"] == [10, 20, 30, 40]
    assert data["properties"]["size"] == [2.0, 4.0]

    restored = SpriteRenderer()
    restored.apply_dict(data)
    assert restored.sprite_path == "assets/player.png"
    assert restored.color == Color(10, 20, 30, 40)
    assert restored.size == Vector2(2, 4)
    assert restored.flip_x is True
    assert restored.sorting_layer == 3


def test_texture_is_not_serialized() -> None:
    """Textures are derived state rebuilt on load, not saved into scenes."""
    sprite = SpriteRenderer(sprite_path="a.png")
    assert "texture" not in sprite.to_dict()["properties"]


def test_color_accepts_hex_via_set_property() -> None:
    sprite = SpriteRenderer()
    sprite.set_property("color", "#FF0000")
    assert sprite.color == Color(255, 0, 0)


# --- ResourceManager ---------------------------------------------------------


def test_resolve_uses_project_relative_paths(tmp_path) -> None:
    resources = ResourceManager(tmp_path)
    assert resources.resolve("assets/player.png") == tmp_path / "assets" / "player.png"


def test_empty_path_returns_none(tmp_path) -> None:
    resources = ResourceManager(tmp_path, FakeRenderer())
    assert resources.load_texture("") is None


def test_missing_file_returns_none_and_is_remembered(tmp_path) -> None:
    class CountingRenderer(FakeRenderer):
        def __init__(self) -> None:
            super().__init__()
            self.attempts = 0

        def load_texture(self, path):
            self.attempts += 1
            raise FileNotFoundError(path)

    renderer = CountingRenderer()
    resources = ResourceManager(tmp_path, renderer)

    assert resources.load_texture("missing.png") is None
    assert resources.load_texture("missing.png") is None
    # A broken path must not be retried every frame.
    assert renderer.attempts == 1


def test_textures_are_cached(tmp_path) -> None:
    class CountingRenderer(FakeRenderer):
        def __init__(self) -> None:
            super().__init__()
            self.attempts = 0

        def load_texture(self, path):
            self.attempts += 1
            return super().load_texture(path)

    renderer = CountingRenderer()
    resources = ResourceManager(tmp_path, renderer)

    first = resources.load_texture("player.png")
    second = resources.load_texture("player.png")

    assert first is second
    assert renderer.attempts == 1
    assert resources.is_cached("player.png") is True


def test_clear_cache_allows_reload(tmp_path) -> None:
    resources = ResourceManager(tmp_path, FakeRenderer())
    first = resources.load_texture("player.png")
    resources.clear_cache()
    second = resources.load_texture("player.png")

    assert resources.is_cached("player.png") is True
    assert first is not second


def test_manager_without_renderer_is_safe(tmp_path) -> None:
    resources = ResourceManager(tmp_path, renderer=None)
    assert resources.load_texture("player.png") is None
