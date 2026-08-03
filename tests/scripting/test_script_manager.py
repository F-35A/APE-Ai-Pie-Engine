import time

import pytest

from engine.components.registry import ComponentRegistry
from engine.components.transform import Transform
from engine.core.events import EventBus
from engine.math.vector2 import Vector2
from engine.scene.scene import Scene
from engine.scripting.script_manager import ScriptManager


@pytest.fixture
def scripts_dir(tmp_path):
    directory = tmp_path / "scripts"
    directory.mkdir()
    return directory


@pytest.fixture
def manager(scripts_dir):
    registry = ComponentRegistry()
    registry.register(Transform)
    return ScriptManager(scripts_dir, registry=registry, events=EventBus())


def write_script(directory, name: str, body: str):
    path = directory / name
    path.write_text(body, encoding="utf-8")
    # Modification-time resolution can be coarse; nudge it so edits are seen.
    stamp = time.time() + 1
    import os
    os.utime(path, (stamp, stamp))
    return path


PATROL_SCRIPT = """
from engine.components.component import Component

class Patroller(Component):
    serialized_fields = ("speed", "distance")
    def __init__(self):
        super().__init__()
        self.speed = 1.0
        self.distance = 3.0
        self.runtime_cache = "original"
        self.started = False
    def start(self):
        self.started = True
"""


# --- Change detection --------------------------------------------------------


def test_no_changes_after_initial_load(manager, scripts_dir) -> None:
    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT)
    manager.load_all()

    assert manager.has_changes() is False


def test_edit_is_detected(manager, scripts_dir) -> None:
    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT)
    manager.load_all()

    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT.replace("1.0", "9.0"))

    changed, removed = manager.detect_changes()
    assert len(changed) == 1
    assert removed == []


def test_new_file_is_detected(manager, scripts_dir) -> None:
    write_script(scripts_dir, "a.py", PATROL_SCRIPT)
    manager.load_all()

    write_script(scripts_dir, "b.py", "from engine.components.component import Component\nclass B(Component): pass\n")

    changed, _ = manager.detect_changes()
    assert len(changed) == 1


def test_deleted_file_is_detected(manager, scripts_dir) -> None:
    path = write_script(scripts_dir, "patrol.py", PATROL_SCRIPT)
    manager.load_all()

    path.unlink()

    changed, removed = manager.detect_changes()
    assert changed == []
    assert len(removed) == 1


def test_reload_of_unchanged_scripts_is_a_no_op(manager, scripts_dir) -> None:
    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT)
    manager.load_all()

    report = manager.reload_changed()

    assert report.changed is False
    assert report.rebound_components == 0


def test_deleted_script_unregisters_its_components(manager, scripts_dir) -> None:
    path = write_script(scripts_dir, "patrol.py", PATROL_SCRIPT)
    manager.load_all()
    assert manager.registry.is_registered("Patroller")

    path.unlink()
    manager.reload_changed()

    assert manager.registry.is_registered("Patroller") is False


# --- Live rebinding ----------------------------------------------------------


def build_scene_with(manager) -> tuple[Scene, object]:
    scene = Scene("Test")
    obj = scene.create_object("Guard")
    component = manager.registry.create("Patroller")
    obj.add_component(component)
    return scene, obj


def test_edit_updates_live_components(manager, scripts_dir) -> None:
    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT)
    manager.load_all()
    scene, obj = build_scene_with(manager)
    original = obj.components[1]

    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT.replace('"original"', '"edited"'))
    report = manager.reload_changed(scene)

    assert report.rebound_components == 1
    current = obj.components[1]
    assert current is not original
    assert current.runtime_cache == "edited"


def test_serialized_properties_survive_reload(manager, scripts_dir) -> None:
    """A user's tuned Inspector values must not reset when they save a file."""
    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT)
    manager.load_all()
    scene, obj = build_scene_with(manager)
    obj.components[1].set_property("speed", 7.5)

    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT.replace('"original"', '"edited"'))
    manager.reload_changed(scene)

    assert obj.components[1].get_property("speed") == 7.5


def test_removed_field_does_not_break_reload(manager, scripts_dir) -> None:
    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT)
    manager.load_all()
    scene, obj = build_scene_with(manager)

    reduced = PATROL_SCRIPT.replace('serialized_fields = ("speed", "distance")',
                                    'serialized_fields = ("speed",)')
    write_script(scripts_dir, "patrol.py", reduced)
    manager.reload_changed(scene)

    assert obj.components[1].serialized_fields == ("speed",)


def test_enabled_flag_survives_reload(manager, scripts_dir) -> None:
    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT)
    manager.load_all()
    scene, obj = build_scene_with(manager)
    obj.components[1].enabled = False

    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT.replace('"original"', '"edited"'))
    manager.reload_changed(scene)

    assert obj.components[1].enabled is False


def test_component_order_is_preserved(manager, scripts_dir) -> None:
    """Draw and update order must not shuffle when a user saves a file."""
    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT)
    manager.load_all()
    scene, obj = build_scene_with(manager)
    index_before = [type(c).__name__ for c in obj.components].index("Patroller")

    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT.replace('"original"', '"edited"'))
    manager.reload_changed(scene)

    index_after = [type(c).__name__ for c in obj.components].index("Patroller")
    assert index_after == index_before


def test_start_runs_again_after_reload(manager, scripts_dir) -> None:
    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT)
    manager.load_all()
    scene, obj = build_scene_with(manager)
    scene.update(0.016)
    assert obj.components[1].started is True

    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT.replace('"original"', '"edited"'))
    manager.reload_changed(scene)

    # Fresh instance: not started yet, but will be on the next frame so it
    # can rebuild whatever runtime state it cached.
    assert obj.components[1].started is False
    scene.update(0.016)
    assert obj.components[1].started is True


def test_builtin_components_are_not_rebound(manager, scripts_dir) -> None:
    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT)
    manager.load_all()
    scene, obj = build_scene_with(manager)
    transform_before = obj.transform
    obj.transform.position = Vector2(5, 5)

    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT.replace('"original"', '"edited"'))
    manager.reload_changed(scene)

    assert obj.transform is transform_before
    assert obj.transform.position == Vector2(5, 5)


def test_broken_edit_leaves_old_version_running(manager, scripts_dir) -> None:
    """Saving a file mid-typo must not delete the component from the scene."""
    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT)
    manager.load_all()
    scene, obj = build_scene_with(manager)

    write_script(scripts_dir, "patrol.py", "def broken(:")
    report = manager.reload_changed(scene)

    assert report.load_result.succeeded is False
    assert len(obj.components) == 2  # component still attached
    scene.update(0.016)  # and the scene still runs


def test_reload_emits_event(manager, scripts_dir) -> None:
    received = []
    manager.events.subscribe("scripts_reloaded", lambda report: received.append(report))

    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT)
    manager.load_all()
    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT.replace('"original"', '"edited"'))
    manager.reload_changed()

    assert len(received) == 1


def test_reload_all_forces_refresh(manager, scripts_dir) -> None:
    write_script(scripts_dir, "patrol.py", PATROL_SCRIPT)
    manager.load_all()
    scene, obj = build_scene_with(manager)
    before = type(obj.components[1])

    report = manager.reload_all(scene)

    assert manager.registry.get("Patroller") is not before
    assert report.rebound_components == 1
