import pytest

from engine.components.component import Component
from engine.components.registry import ComponentRegistry
from engine.components.transform import Transform
from engine.math.vector2 import Vector2
from engine.scene.game_object import GameObject


class Health(Component):
    serialized_fields = ("current",)

    def __init__(self) -> None:
        super().__init__()
        self.current: int = 100


class EnemyAI(Component):
    serialized_fields = ()


def test_game_object_always_has_transform() -> None:
    obj = GameObject("Player")
    assert isinstance(obj.transform, Transform)
    assert obj.get_component(Transform) is obj.transform


def test_transform_cannot_be_added_or_removed() -> None:
    obj = GameObject("Player")
    with pytest.raises(ValueError):
        obj.add_component(Transform())
    with pytest.raises(ValueError):
        obj.remove_component(obj.transform)


def test_add_and_get_component() -> None:
    obj = GameObject("Player")
    health = Health()
    obj.add_component(health)

    assert obj.get_component(Health) is health
    assert health.game_object is obj
    assert health.transform is obj.transform


def test_component_cannot_be_attached_twice() -> None:
    a, b = GameObject("A"), GameObject("B")
    health = Health()
    a.add_component(health)
    with pytest.raises(ValueError):
        b.add_component(health)


def test_remove_component() -> None:
    obj = GameObject("Player")
    health = Health()
    obj.add_component(health)

    assert obj.remove_component_of_type(Health) is True
    assert obj.get_component(Health) is None
    assert health.game_object is None
    assert obj.remove_component_of_type(Health) is False


def test_get_components_returns_all_matching() -> None:
    obj = GameObject("Player")
    obj.add_component(Health())
    obj.add_component(Health())
    assert len(obj.get_components(Health)) == 2


def test_hierarchy_parenting() -> None:
    parent, child = GameObject("Parent"), GameObject("Child")
    parent.add_child(child)

    assert child.parent is parent
    assert child in parent.children


def test_reparenting_removes_from_old_parent() -> None:
    a, b, child = GameObject("A"), GameObject("B"), GameObject("Child")
    a.add_child(child)
    b.add_child(child)

    assert child not in a.children
    assert child in b.children
    assert child.parent is b


def test_cycle_prevention() -> None:
    a, b = GameObject("A"), GameObject("B")
    a.add_child(b)

    with pytest.raises(ValueError):
        b.add_child(a)          # would create a cycle
    with pytest.raises(ValueError):
        a.add_child(a)          # self-parenting


def test_active_in_hierarchy_follows_ancestors() -> None:
    parent, child = GameObject("Parent"), GameObject("Child")
    parent.add_child(child)

    assert child.active_in_hierarchy is True
    parent.active = False
    assert child.active is True                  # own flag unchanged
    assert child.active_in_hierarchy is False    # but inactive in practice


def test_inactive_object_does_not_update() -> None:
    calls = []

    class Counter(Component):
        def update(self, delta_time: float) -> None:
            calls.append(1)

    obj = GameObject("A")
    obj.add_component(Counter())
    obj.active = False
    obj.update(0.016)

    assert calls == []


def test_update_propagates_to_children() -> None:
    calls = []

    class Counter(Component):
        def update(self, delta_time: float) -> None:
            calls.append(1)

    parent, child = GameObject("Parent"), GameObject("Child")
    parent.add_child(child)
    parent.add_component(Counter())
    child.add_component(Counter())

    parent.update(0.016)
    assert len(calls) == 2


def test_find_child_recursive() -> None:
    a, b, c = GameObject("A"), GameObject("B"), GameObject("Target")
    a.add_child(b)
    b.add_child(c)

    assert a.find_child("Target") is c
    assert a.find_child("Target", recursive=False) is None
    assert a.find_child("Missing") is None


def test_get_component_in_children() -> None:
    a, b = GameObject("A"), GameObject("B")
    a.add_child(b)
    health = Health()
    b.add_component(health)

    assert a.get_component_in_children(Health) is health


def test_iter_hierarchy() -> None:
    a, b, c = GameObject("A"), GameObject("B"), GameObject("C")
    a.add_child(b)
    b.add_child(c)

    assert [o.name for o in a.iter_hierarchy()] == ["A", "B", "C"]


def test_destroy_cascades_to_children() -> None:
    parent, child = GameObject("Parent"), GameObject("Child")
    parent.add_child(child)
    parent.destroy()

    assert parent.destroyed is True
    assert child.destroyed is True
    assert parent.children == []


def test_object_ids_are_unique() -> None:
    assert GameObject("A").object_id != GameObject("A").object_id


def test_serialization_round_trip() -> None:
    registry = ComponentRegistry()
    registry.register(Health)
    registry.register(Transform)

    parent = GameObject("Player")
    parent.transform.position = Vector2(3, 4)
    health = Health()
    health.current = 55
    parent.add_component(health)

    child = GameObject("Weapon")
    parent.add_child(child)

    data = parent.to_dict()
    restored = GameObject.from_dict(data, registry)

    assert restored.name == "Player"
    assert restored.object_id == parent.object_id
    assert restored.transform.position == Vector2(3, 4)
    assert restored.get_component(Health).current == 55
    assert len(restored.children) == 1
    assert restored.children[0].name == "Weapon"


def test_unknown_component_type_is_skipped_not_fatal() -> None:
    # Simulates opening a scene that references a user script that was deleted.
    registry = ComponentRegistry()
    registry.register(Transform)

    data = {
        "id": "abc",
        "name": "Player",
        "active": True,
        "components": [
            {"type": "Transform", "enabled": True, "properties": {"position": [1, 2]}},
            {"type": "SomeDeletedScript", "enabled": True, "properties": {}},
        ],
        "children": [],
    }

    restored = GameObject.from_dict(data, registry)
    assert restored.name == "Player"                      # object still loads
    assert restored.transform.position == Vector2(1, 2)   # valid parts intact
