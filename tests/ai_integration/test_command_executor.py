"""Tests for the shared mutation gateway.

These need no Qt and no display: the executor is deliberately UI-free, so
the same code the editor and the AI layer depend on is testable in
isolation. That separation is the point of the Phase 0 design.
"""

import pytest

import engine.components  # noqa: F401 -- registers built-ins
from engine.ai_integration.command_executor import CommandResult, SceneCommandExecutor
from engine.ai_integration.history import Actor, HistoryLog
from engine.components.registry import component_registry
from engine.core.events import EventBus
from engine.math.vector2 import Vector2
from engine.scene.scene import Scene


@pytest.fixture
def executor():
    return SceneCommandExecutor(Scene("Test"), registry=component_registry)


# --- Object commands ---------------------------------------------------------


def test_create_object(executor) -> None:
    result = executor.create_object("Player")

    assert result.success is True
    assert executor.scene.find("Player") is not None
    assert "object_id" in result.data


def test_create_child(executor) -> None:
    executor.create_object("Parent")
    result = executor.create_object("Child", parent="Parent")

    assert result.success is True
    assert executor.scene.find("Child").parent.name == "Parent"


def test_create_with_missing_parent_fails_cleanly(executor) -> None:
    result = executor.create_object("Child", parent="Ghost")

    assert result.success is False
    assert "not found" in result.message


def test_delete_object(executor) -> None:
    executor.create_object("Player")
    result = executor.delete_object("Player")

    assert result.success is True
    assert executor.scene.find("Player") is None


def test_rename_object(executor) -> None:
    executor.create_object("Player")
    executor.rename_object("Player", "Hero")

    assert executor.scene.find("Hero") is not None


def test_empty_rename_is_rejected(executor) -> None:
    executor.create_object("Player")
    assert executor.rename_object("Player", "").success is False


def test_reparent_cycle_is_rejected(executor) -> None:
    """The GameObject cycle guard must surface as a clean failure."""
    executor.create_object("A")
    executor.create_object("B", parent="A")

    result = executor.set_parent("A", "B")

    assert result.success is False


def test_find_by_id_and_by_name(executor) -> None:
    result = executor.create_object("Player")
    object_id = result.data["object_id"]

    assert executor.find_object(object_id) is executor.find_object("Player")


# --- Component commands ------------------------------------------------------


def test_add_component(executor) -> None:
    executor.create_object("Player")
    result = executor.add_component("Player", "SpriteRenderer")

    assert result.success is True
    assert executor.scene.find("Player").get_component(
        component_registry.get("SpriteRenderer")
    ) is not None


def test_unknown_component_reports_available_ones(executor) -> None:
    """An AI agent needs a usable error, not just a rejection."""
    executor.create_object("Player")
    result = executor.add_component("Player", "Nonexistent")

    assert result.success is False
    assert "Available" in result.message


def test_second_transform_is_rejected(executor) -> None:
    executor.create_object("Player")
    assert executor.add_component("Player", "Transform").success is False


def test_transform_cannot_be_removed(executor) -> None:
    executor.create_object("Player")
    assert executor.remove_component("Player", "Transform").success is False


def test_remove_component(executor) -> None:
    executor.create_object("Player")
    executor.add_component("Player", "SpriteRenderer")

    assert executor.remove_component("Player", "SpriteRenderer").success is True
    assert len(executor.scene.find("Player").components) == 1


def test_remove_missing_component_fails_cleanly(executor) -> None:
    executor.create_object("Player")
    assert executor.remove_component("Player", "Rigidbody2D").success is False


# --- Properties --------------------------------------------------------------


def test_set_property(executor) -> None:
    executor.create_object("Player")
    result = executor.set_property("Player", "Transform", "position", [3, 4])

    assert result.success is True
    assert executor.scene.find("Player").transform.position == Vector2(3, 4)


def test_unknown_property_lists_valid_ones(executor) -> None:
    executor.create_object("Player")
    result = executor.set_property("Player", "Transform", "wobble", 1)

    assert result.success is False
    assert "position" in result.message


def test_get_properties(executor) -> None:
    executor.create_object("Player")
    result = executor.get_properties("Player", "Transform")

    assert result.success is True
    assert "position" in result.data["properties"]


def test_get_properties_records_no_history(executor) -> None:
    """Read-only queries must not pollute the undo stack."""
    executor.create_object("Player")
    depth_before = len(executor.history.audit_trail)

    executor.get_properties("Player", "Transform")

    assert len(executor.history.audit_trail) == depth_before


# --- Undo / redo -------------------------------------------------------------


def test_undo_create(executor) -> None:
    executor.create_object("Player")
    executor.undo()

    assert executor.scene.find("Player") is None


def test_undo_delete_restores_components_and_children(executor) -> None:
    """Deleting is destructive, so undo must rebuild the whole subtree."""
    executor.create_object("Player")
    executor.add_component("Player", "SpriteRenderer")
    executor.set_property("Player", "Transform", "position", [5, 6])
    executor.create_object("Sword", parent="Player")

    executor.delete_object("Player")
    executor.undo()

    restored = executor.scene.find("Player")
    assert restored is not None
    assert restored.transform.position == Vector2(5, 6)
    assert len(restored.children) == 1
    assert restored.get_component(component_registry.get("SpriteRenderer")) is not None


def test_undo_then_redo(executor) -> None:
    executor.create_object("Player")
    executor.set_property("Player", "Transform", "position", [1, 2])

    executor.undo()
    assert executor.scene.find("Player").transform.position == Vector2(0, 0)

    executor.redo()
    assert executor.scene.find("Player").transform.position == Vector2(1, 2)


def test_undo_add_component(executor) -> None:
    executor.create_object("Player")
    executor.add_component("Player", "Rigidbody2D")
    executor.undo()

    assert len(executor.scene.find("Player").components) == 1


def test_undo_remove_component_restores_its_values(executor) -> None:
    executor.create_object("Player")
    executor.add_component("Player", "Rigidbody2D")
    executor.set_property("Player", "Rigidbody2D", "mass", 7.5)

    executor.remove_component("Player", "Rigidbody2D")
    executor.undo()

    result = executor.get_properties("Player", "Rigidbody2D")
    assert result.data["properties"]["mass"] == "7.5"


def test_undo_with_empty_history(executor) -> None:
    assert executor.undo().success is False
    assert executor.redo().success is False


# --- Audit trail -------------------------------------------------------------


def test_actor_is_recorded(executor) -> None:
    """'What did the AI change?' must be answerable."""
    executor.create_object("ByHuman", actor=Actor.HUMAN)
    executor.create_object("ByAI", actor=Actor.AI)

    ai_changes = executor.history.entries_by(Actor.AI)

    assert len(ai_changes) == 1
    assert "ByAI" in ai_changes[0].description


def test_ai_changes_are_undoable_like_human_ones(executor) -> None:
    executor.create_object("Player", actor=Actor.AI)
    executor.undo()

    assert executor.scene.find("Player") is None


def test_events_notify_the_ui(executor) -> None:
    events = EventBus()
    received = []
    events.subscribe("scene_changed", lambda: received.append(1))
    executor.events = events

    executor.create_object("Player")

    assert received


# --- Guards ------------------------------------------------------------------


def test_commands_fail_cleanly_with_no_scene() -> None:
    """A malformed tool call must never crash the editor."""
    executor = SceneCommandExecutor(scene=None)

    assert executor.create_object("X").success is False
    assert executor.delete_object("X").success is False
    assert executor.add_component("X", "Camera").success is False
    assert executor.set_property("X", "Transform", "position", [0, 0]).success is False


def test_result_is_truthy_on_success(executor) -> None:
    assert bool(executor.create_object("Player")) is True
    assert bool(executor.delete_object("Ghost")) is False


def test_describe_scene_structure(executor) -> None:
    executor.create_object("Player")
    executor.create_object("Sword", parent="Player")
    executor.add_component("Player", "SpriteRenderer")

    described = executor.describe_scene()

    assert described["object_count"] == 2
    player = described["objects"][0]
    assert player["name"] == "Player"
    assert "SpriteRenderer" in player["components"]
    assert player["children"][0]["name"] == "Sword"


# --- HistoryLog --------------------------------------------------------------


def test_history_trims_but_keeps_audit() -> None:
    log = HistoryLog(max_entries=3)
    from engine.ai_integration.history import HistoryEntry

    for index in range(5):
        log.record(HistoryEntry(f"change {index}", lambda: None, lambda: None))

    assert len(log.audit_trail) == 5  # audit keeps everything
    assert log.can_undo is True


def test_recording_clears_redo() -> None:
    from engine.ai_integration.history import HistoryEntry

    log = HistoryLog()
    log.record(HistoryEntry("a", lambda: None, lambda: None))
    log.undo()
    assert log.can_redo is True

    log.record(HistoryEntry("b", lambda: None, lambda: None))
    assert log.can_redo is False
