import json

import pytest

from engine.components.component import Component
from engine.components.registry import ComponentRegistry
from engine.components.transform import Transform
from engine.core.events import EventBus
from engine.math.vector2 import Vector2
from engine.scene.scene import Scene
from engine.scene.scene_manager import SceneManager


class Health(Component):
    serialized_fields = ("current",)

    def __init__(self) -> None:
        super().__init__()
        self.current: int = 100


@pytest.fixture
def registry() -> ComponentRegistry:
    reg = ComponentRegistry()
    reg.register(Transform)
    reg.register(Health)
    return reg


# --- Scene -------------------------------------------------------------------


def test_create_object_and_count() -> None:
    scene = Scene("Level1")
    scene.create_object("Player")
    scene.create_object("Enemy")

    assert scene.object_count == 2
    assert scene.find("Player") is not None


def test_create_object_with_parent_is_not_a_root() -> None:
    scene = Scene("Level1")
    parent = scene.create_object("Parent")
    child = scene.create_object("Child", parent=parent)

    assert len(scene.root_objects) == 1
    assert scene.object_count == 2
    assert child.parent is parent


def test_find_by_id_is_unambiguous() -> None:
    scene = Scene("Level1")
    a = scene.create_object("Enemy")
    b = scene.create_object("Enemy")  # same name, different object

    assert scene.find_by_id(a.object_id) is a
    assert scene.find_by_id(b.object_id) is b
    assert len(scene.find_all("Enemy")) == 2


def test_find_components_across_scene() -> None:
    scene = Scene("Level1")
    scene.create_object("A").add_component(Health())
    scene.create_object("B").add_component(Health())

    assert len(scene.find_components(Health)) == 2
    assert scene.find_component(Health) is not None


def test_scene_update_reaches_nested_components() -> None:
    calls = []

    class Counter(Component):
        def update(self, delta_time: float) -> None:
            calls.append(1)

    scene = Scene("Level1")
    parent = scene.create_object("Parent")
    child = scene.create_object("Child", parent=parent)
    parent.add_component(Counter())
    child.add_component(Counter())

    scene.update(0.016)
    assert len(calls) == 2


def test_destroy_object_removes_from_scene() -> None:
    scene = Scene("Level1")
    obj = scene.create_object("Player")
    scene.destroy_object(obj)

    assert scene.object_count == 0


def test_scene_save_load_round_trip(tmp_path, registry) -> None:
    scene = Scene("Level1")
    player = scene.create_object("Player")
    player.transform.position = Vector2(10, 20)
    health = Health()
    health.current = 42
    player.add_component(health)
    scene.create_object("Sword", parent=player)

    path = scene.save(tmp_path)
    assert path.name == "Level1.scene"

    loaded = Scene.load(path, registry)
    assert loaded.name == "Level1"
    assert loaded.object_count == 2
    restored_player = loaded.find("Player")
    assert restored_player.transform.position == Vector2(10, 20)
    assert restored_player.get_component(Health).current == 42
    assert restored_player.children[0].name == "Sword"


def test_scene_file_is_human_readable_json(tmp_path) -> None:
    scene = Scene("Level1")
    scene.create_object("Player")
    path = scene.save(tmp_path)

    raw = path.read_text(encoding="utf-8")
    parsed = json.loads(raw)
    assert parsed["name"] == "Level1"
    assert parsed["format_version"] == 1
    assert "\n" in raw  # indented for humans and AI agents alike


def test_load_missing_scene_raises(tmp_path) -> None:
    with pytest.raises(FileNotFoundError):
        Scene.load(tmp_path / "nope.scene")


def test_load_invalid_scene_raises(tmp_path) -> None:
    bad = tmp_path / "bad.scene"
    bad.write_text("{oops", encoding="utf-8")
    with pytest.raises(ValueError):
        Scene.load(bad)


# --- SceneManager -------------------------------------------------------------


def test_manager_create_scene_becomes_active() -> None:
    manager = SceneManager()
    scene = manager.create_scene("Level1")
    assert manager.active_scene is scene


def test_manager_emits_events() -> None:
    events = EventBus()
    received = []
    events.subscribe("scene_loaded", lambda s: received.append(("loaded", s.name)))
    events.subscribe("scene_unloaded", lambda s: received.append(("unloaded", s.name)))

    manager = SceneManager(events=events)
    manager.create_scene("Level1")
    manager.create_scene("Level2")

    assert received == [("loaded", "Level1"), ("unloaded", "Level1"), ("loaded", "Level2")]


def test_manager_switching_destroys_old_scene() -> None:
    manager = SceneManager()
    first = manager.create_scene("Level1")
    first.create_object("Player")

    manager.create_scene("Level2")

    assert first.object_count == 0
    assert manager.active_scene.name == "Level2"


def test_manager_calls_start_on_activation() -> None:
    started = []

    class Starter(Component):
        def start(self) -> None:
            started.append(1)

    manager = SceneManager()
    scene = Scene("Level1")
    scene.create_object("A").add_component(Starter())

    manager.set_active_scene(scene)
    assert started == [1]


def test_manager_load_and_save_by_name(tmp_path, registry) -> None:
    scenes_dir = tmp_path / "scenes"
    manager = SceneManager(scenes_directory=scenes_dir, registry=registry)

    scene = manager.create_scene("Level1")
    scene.create_object("Player")
    manager.save_active_scene()

    assert manager.list_available_scenes() == ["Level1"]

    manager.create_scene("Empty")
    manager.load_scene_by_name("Level1")

    assert manager.active_scene.name == "Level1"
    assert manager.active_scene.find("Player") is not None


def test_manager_update_forwards_to_active_scene() -> None:
    calls = []

    class Counter(Component):
        def update(self, delta_time: float) -> None:
            calls.append("update")

        def fixed_update(self, fixed_delta_time: float) -> None:
            calls.append("fixed")

    manager = SceneManager()
    scene = manager.create_scene("Level1")
    scene.create_object("A").add_component(Counter())

    manager.update(0.016)
    manager.fixed_update(1 / 60)

    assert calls == ["update", "fixed"]


def test_manager_update_with_no_scene_is_safe() -> None:
    manager = SceneManager()
    manager.update(0.016)      # must not raise
    manager.fixed_update(1 / 60)


def test_save_without_active_scene_raises() -> None:
    manager = SceneManager()
    with pytest.raises(ValueError):
        manager.save_active_scene()
