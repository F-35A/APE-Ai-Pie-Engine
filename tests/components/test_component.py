import pytest

from engine.components.component import Component
from engine.components.registry import ComponentRegistry
from engine.math.vector2 import Vector2
from engine.scene.game_object import GameObject


class Health(Component):
    serialized_fields = ("current", "maximum", "invincible", "spawn_point")

    def __init__(self) -> None:
        super().__init__()
        self.current: int = 100
        self.maximum: int = 100
        self.invincible: bool = False
        self.spawn_point: Vector2 = Vector2.zero()
        self.log: list[str] = []

    def on_add(self) -> None:
        self.log.append("on_add")

    def start(self) -> None:
        self.log.append("start")

    def update(self, delta_time: float) -> None:
        self.log.append("update")

    def fixed_update(self, fixed_delta_time: float) -> None:
        self.log.append("fixed_update")

    def on_destroy(self) -> None:
        self.log.append("on_destroy")


def test_lifecycle_order() -> None:
    obj = GameObject("Player")
    health = Health()
    obj.add_component(health)

    assert health.log == ["on_add"]

    obj.update(0.016)
    assert health.log == ["on_add", "start", "update"]

    obj.update(0.016)
    assert health.log.count("start") == 1  # start only fires once

    obj.fixed_update(1 / 60)
    assert health.log[-1] == "fixed_update"

    obj.destroy()
    assert health.log[-1] == "on_destroy"


def test_disabled_component_is_skipped() -> None:
    obj = GameObject("Player")
    health = Health()
    obj.add_component(health)
    health.enabled = False

    obj.update(0.016)

    assert health.log == ["on_add"]


def test_get_property_and_set_property() -> None:
    health = Health()
    assert health.get_property("current") == 100

    health.set_property("current", 55)
    assert health.current == 55


def test_set_property_coerces_types() -> None:
    health = Health()
    health.set_property("current", "42")       # str -> int
    health.set_property("invincible", 1)        # int -> bool
    health.set_property("spawn_point", [3, 4])  # list -> Vector2

    assert health.current == 42 and isinstance(health.current, int)
    assert health.invincible is True
    assert health.spawn_point == Vector2(3, 4)


def test_unknown_property_raises() -> None:
    health = Health()
    with pytest.raises(AttributeError):
        health.get_property("nope")
    with pytest.raises(AttributeError):
        health.set_property("nope", 1)


def test_internal_attributes_are_not_exposed_as_properties() -> None:
    health = Health()
    # 'log' is a real attribute but not declared serialized -- must stay hidden
    with pytest.raises(AttributeError):
        health.get_property("log")
    assert "log" not in health.list_properties()


def test_component_serialization_round_trip() -> None:
    health = Health()
    health.current = 30
    health.spawn_point = Vector2(1, 2)
    health.enabled = False

    data = health.to_dict()
    assert data["type"] == "Health"
    assert data["properties"]["spawn_point"] == [1.0, 2.0]

    restored = Health()
    restored.apply_dict(data)
    assert restored.current == 30
    assert restored.spawn_point == Vector2(1, 2)
    assert restored.enabled is False


def test_apply_dict_ignores_unknown_fields() -> None:
    health = Health()
    health.apply_dict({"properties": {"current": 10, "removed_field_from_old_version": 5}})
    assert health.current == 10  # loads what it can, ignores the rest


def test_get_component_finds_sibling() -> None:
    obj = GameObject("Player")
    health = Health()
    obj.add_component(health)
    assert health.get_component(Health) is health


# --- Registry ----------------------------------------------------------------


def test_registry_register_and_create() -> None:
    registry = ComponentRegistry()
    registry.register(Health)

    assert registry.is_registered("Health")
    assert registry.get("Health") is Health
    assert isinstance(registry.create("Health"), Health)
    assert "Health" in registry.all_names()


def test_registry_unknown_type() -> None:
    registry = ComponentRegistry()
    assert registry.try_get("Ghost") is None
    with pytest.raises(KeyError):
        registry.get("Ghost")


def test_registry_rejects_name_collision() -> None:
    registry = ComponentRegistry()
    registry.register(Health)

    class ImposterHealth(Component):
        pass

    # A *different* class claiming an already-taken name must be rejected.
    ImposterHealth.__name__ = "Health"

    with pytest.raises(ValueError):
        registry.register(ImposterHealth)


def test_registry_reregistering_same_class_is_allowed() -> None:
    # Script hot-reload re-imports modules; this must not explode.
    registry = ComponentRegistry()
    registry.register(Health)
    registry.register(Health)
    assert registry.get("Health") is Health
