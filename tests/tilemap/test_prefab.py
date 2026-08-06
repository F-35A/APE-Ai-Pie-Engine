"""Tests for the prefab save/load system."""

import json

import pytest

import engine.components  # noqa: F401
from engine.components.sprite_renderer import SpriteRenderer
from engine.math.vector2 import Vector2
from engine.scene.game_object import GameObject
from engine.scene.prefab import list_prefabs, load_prefab, save_prefab


def test_save_creates_a_file(tmp_path) -> None:
    obj = GameObject("Enemy")
    path = save_prefab(obj, tmp_path)

    assert path == tmp_path / "Enemy.prefab"
    assert path.is_file()


def test_save_into_explicit_path(tmp_path) -> None:
    obj = GameObject("Enemy")
    target = tmp_path / "custom_name.prefab"
    path = save_prefab(obj, target)

    assert path == target


def test_saved_file_is_readable_json(tmp_path) -> None:
    obj = GameObject("Enemy")
    obj.transform.position = Vector2(1, 2)
    path = save_prefab(obj, tmp_path)

    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["name"] == "Enemy"


def test_load_preserves_components_and_transform(tmp_path) -> None:
    obj = GameObject("Enemy")
    obj.add_component(SpriteRenderer(color=None))
    obj.transform.position = Vector2(3, 4)
    path = save_prefab(obj, tmp_path)

    loaded = load_prefab(path)

    assert loaded.name == "Enemy"
    assert loaded.transform.position == Vector2(3, 4)
    assert loaded.get_component(SpriteRenderer) is not None


def test_load_preserves_children(tmp_path) -> None:
    parent = GameObject("Parent")
    child = GameObject("Child")
    parent.add_child(child)
    path = save_prefab(parent, tmp_path)

    loaded = load_prefab(path)

    assert len(loaded.children) == 1
    assert loaded.children[0].name == "Child"


def test_each_load_gets_a_fresh_id(tmp_path) -> None:
    """Two instances of the same prefab must never collide on identity."""
    obj = GameObject("Enemy")
    path = save_prefab(obj, tmp_path)

    first = load_prefab(path)
    second = load_prefab(path)

    assert first.object_id != second.object_id
    assert first.object_id != obj.object_id


def test_child_ids_are_also_fresh(tmp_path) -> None:
    parent = GameObject("Parent")
    child = GameObject("Child")
    parent.add_child(child)
    path = save_prefab(parent, tmp_path)

    first = load_prefab(path)
    second = load_prefab(path)

    assert first.children[0].object_id != second.children[0].object_id
    assert first.children[0].object_id != child.object_id


def test_load_missing_file_raises(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        load_prefab(tmp_path / "ghost.prefab")


def test_load_invalid_json_raises(tmp_path) -> None:
    bad = tmp_path / "bad.prefab"
    bad.write_text("{oops", encoding="utf-8")
    with pytest.raises(ValueError):
        load_prefab(bad)


def test_name_is_sanitized_for_filesystem_safety(tmp_path) -> None:
    obj = GameObject("Enemy/Boss??")
    path = save_prefab(obj, tmp_path)

    assert path.is_file()
    assert "/" not in path.name.replace(".prefab", "")


def test_list_prefabs(tmp_path) -> None:
    save_prefab(GameObject("A"), tmp_path)
    save_prefab(GameObject("B"), tmp_path)

    assert list_prefabs(tmp_path) == ["A", "B"]


def test_list_prefabs_missing_directory_is_empty(tmp_path) -> None:
    assert list_prefabs(tmp_path / "does_not_exist") == []


def test_list_prefabs_ignores_non_prefab_files(tmp_path) -> None:
    save_prefab(GameObject("A"), tmp_path)
    (tmp_path / "notes.txt").write_text("hi")

    assert list_prefabs(tmp_path) == ["A"]


def test_overwriting_a_prefab_replaces_it(tmp_path) -> None:
    obj = GameObject("Enemy")
    obj.transform.position = Vector2(1, 1)
    path = save_prefab(obj, tmp_path / "Enemy.prefab")

    obj.transform.position = Vector2(9, 9)
    save_prefab(obj, tmp_path / "Enemy.prefab")

    loaded = load_prefab(path)
    assert loaded.transform.position == Vector2(9, 9)
