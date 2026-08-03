from engine.components.transform import Transform
from engine.math.vector2 import Vector2
from engine.scene.game_object import GameObject


def test_defaults() -> None:
    t = GameObject("A").transform
    assert t.position == Vector2.zero()
    assert t.rotation == 0.0
    assert t.scale == Vector2.one()


def test_world_position_equals_local_when_no_parent() -> None:
    obj = GameObject("A")
    obj.transform.position = Vector2(5, 7)
    assert obj.transform.world_position == Vector2(5, 7)


def test_world_position_offsets_by_parent() -> None:
    parent = GameObject("Parent")
    child = GameObject("Child")
    parent.add_child(child)

    parent.transform.position = Vector2(10, 0)
    child.transform.position = Vector2(0, 5)

    assert child.transform.world_position.approximately(Vector2(10, 5))


def test_world_position_respects_parent_rotation() -> None:
    parent = GameObject("Parent")
    child = GameObject("Child")
    parent.add_child(child)

    parent.transform.rotation = 90
    child.transform.position = Vector2(1, 0)

    # rotating (1,0) by 90 degrees CCW gives (0,1)
    assert child.transform.world_position.approximately(Vector2(0, 1))


def test_world_position_respects_parent_scale() -> None:
    parent = GameObject("Parent")
    child = GameObject("Child")
    parent.add_child(child)

    parent.transform.scale = Vector2(2, 3)
    child.transform.position = Vector2(1, 1)

    assert child.transform.world_position.approximately(Vector2(2, 3))


def test_world_rotation_and_scale_compose() -> None:
    parent = GameObject("Parent")
    child = GameObject("Child")
    parent.add_child(child)

    parent.transform.rotation = 30
    child.transform.rotation = 15
    parent.transform.scale = Vector2(2, 2)
    child.transform.scale = Vector2(3, 3)

    assert child.transform.world_rotation == 45
    assert child.transform.world_scale == Vector2(6, 6)


def test_three_level_hierarchy() -> None:
    a, b, c = GameObject("A"), GameObject("B"), GameObject("C")
    a.add_child(b)
    b.add_child(c)

    a.transform.position = Vector2(1, 0)
    b.transform.position = Vector2(2, 0)
    c.transform.position = Vector2(3, 0)

    assert c.transform.world_position.approximately(Vector2(6, 0))


def test_set_world_position_round_trips() -> None:
    parent = GameObject("Parent")
    child = GameObject("Child")
    parent.add_child(child)

    parent.transform.position = Vector2(10, 5)
    parent.transform.rotation = 45
    parent.transform.scale = Vector2(2, 2)

    target = Vector2(3, 8)
    child.transform.set_world_position(target)

    assert child.transform.world_position.approximately(target)


def test_transform_parent_property_forwards_to_game_object() -> None:
    parent = GameObject("Parent")
    child = GameObject("Child")
    parent.add_child(child)

    # Unity muscle memory (transform.parent) still works
    assert child.transform.parent is parent.transform
    assert parent.transform.parent is None


def test_translate_and_rotate_helpers() -> None:
    obj = GameObject("A")
    obj.transform.translate(Vector2(2, 3))
    obj.transform.translate(Vector2(1, 1))
    obj.transform.rotate(90)

    assert obj.transform.position == Vector2(3, 4)
    assert obj.transform.rotation == 90


def test_direction_vectors() -> None:
    obj = GameObject("A")
    obj.transform.rotation = 90
    assert obj.transform.right.approximately(Vector2(0, 1))
    assert obj.transform.up.approximately(Vector2(-1, 0))
