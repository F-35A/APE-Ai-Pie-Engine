import pytest

from engine.components.collider2d import BoxCollider2D, CircleCollider2D
from engine.components.component import Component
from engine.components.rigidbody2d import BodyType, Rigidbody2D
from engine.math.vector2 import Vector2
from engine.physics.physics_world import PhysicsWorld
from engine.scene.scene import Scene

STEP = 1.0 / 60.0


@pytest.fixture
def world() -> PhysicsWorld:
    return PhysicsWorld()


def simulate(world: PhysicsWorld, scene: Scene, steps: int) -> None:
    for _ in range(steps):
        world.step(scene, STEP)


def add_body(scene: Scene, name: str, position: Vector2, *,
             size: Vector2 = Vector2(1, 1), body_type=BodyType.DYNAMIC,
             mass: float = 1.0, is_trigger: bool = False, gravity_scale: float = 1.0):
    obj = scene.create_object(name)
    obj.transform.position = position
    collider = BoxCollider2D(size=size, is_trigger=is_trigger)
    obj.add_component(collider)
    body = Rigidbody2D(body_type=body_type, mass=mass, gravity_scale=gravity_scale)
    obj.add_component(body)
    return obj, collider, body


def add_static(scene: Scene, name: str, position: Vector2, size: Vector2):
    obj = scene.create_object(name)
    obj.transform.position = position
    obj.add_component(BoxCollider2D(size=size))
    return obj


# --- Integration -------------------------------------------------------------


def test_gravity_accelerates_a_body(world) -> None:
    scene = Scene("T")
    obj, _, body = add_body(scene, "Ball", Vector2(0, 10))

    simulate(world, scene, 60)

    assert body.velocity.y < 0
    assert obj.transform.position.y < 10


def test_gravity_scale_zero_disables_falling(world) -> None:
    """Top-down games set this on every body."""
    scene = Scene("T")
    obj, _, _ = add_body(scene, "Player", Vector2(0, 5), gravity_scale=0.0)

    simulate(world, scene, 60)

    assert obj.transform.position.y == pytest.approx(5)


def test_static_body_never_moves(world) -> None:
    scene = Scene("T")
    obj, _, _ = add_body(scene, "Wall", Vector2(0, 10), body_type=BodyType.STATIC)

    simulate(world, scene, 60)

    assert obj.transform.position.y == pytest.approx(10)


def test_kinematic_body_ignores_gravity_but_moves_by_velocity(world) -> None:
    scene = Scene("T")
    obj, _, body = add_body(scene, "Platform", Vector2(0, 0), body_type=BodyType.KINEMATIC)
    body.velocity = Vector2(2, 0)

    simulate(world, scene, 60)

    assert obj.transform.position.y == pytest.approx(0)
    assert obj.transform.position.x == pytest.approx(2, abs=0.1)


def test_impulse_changes_velocity_immediately(world) -> None:
    scene = Scene("T")
    _, _, body = add_body(scene, "Player", Vector2(0, 0), gravity_scale=0.0)

    body.add_impulse(Vector2(0, 10))

    assert body.velocity.y == pytest.approx(10)


def test_heavier_body_gets_less_velocity_from_same_impulse(world) -> None:
    scene = Scene("T")
    _, _, light = add_body(scene, "Light", Vector2(0, 0), mass=1.0)
    _, _, heavy = add_body(scene, "Heavy", Vector2(10, 0), mass=5.0)

    light.add_impulse(Vector2(10, 0))
    heavy.add_impulse(Vector2(10, 0))

    assert light.velocity.x > heavy.velocity.x


def test_drag_slows_a_body(world) -> None:
    scene = Scene("T")
    _, _, body = add_body(scene, "Puck", Vector2(0, 0), gravity_scale=0.0)
    body.drag = 5.0
    body.velocity = Vector2(10, 0)

    simulate(world, scene, 60)

    assert body.velocity.x < 10


def test_freeze_axis_locks_movement(world) -> None:
    scene = Scene("T")
    obj, _, body = add_body(scene, "Rail", Vector2(0, 0))
    body.freeze_y = True
    body.velocity = Vector2(1, 5)

    simulate(world, scene, 30)

    assert obj.transform.position.y == pytest.approx(0)
    assert obj.transform.position.x > 0


# --- Collision resolution ----------------------------------------------------


def test_body_lands_on_static_ground(world) -> None:
    scene = Scene("T")
    add_static(scene, "Ground", Vector2(0, 0), Vector2(20, 1))
    obj, _, body = add_body(scene, "Box", Vector2(0, 6))

    simulate(world, scene, 240)

    # Comes to rest just on top of the ground, not through it.
    assert obj.transform.position.y == pytest.approx(1.0, abs=0.05)
    assert abs(body.velocity.y) < 0.5


def test_resting_body_does_not_jitter(world) -> None:
    """The slop/correction constants exist to make this true."""
    scene = Scene("T")
    add_static(scene, "Ground", Vector2(0, 0), Vector2(20, 1))
    obj, _, _ = add_body(scene, "Box", Vector2(0, 1.0))

    simulate(world, scene, 120)
    settled = obj.transform.position.y

    positions = []
    for _ in range(30):
        world.step(scene, STEP)
        positions.append(obj.transform.position.y)

    assert max(positions) - min(positions) < 0.02
    assert settled == pytest.approx(positions[-1], abs=0.02)


def test_static_body_is_not_pushed(world) -> None:
    scene = Scene("T")
    ground = add_static(scene, "Ground", Vector2(0, 0), Vector2(20, 1))
    add_body(scene, "Box", Vector2(0, 1.2))

    simulate(world, scene, 120)

    assert ground.transform.position.y == pytest.approx(0)


def test_dynamic_bodies_push_each_other_apart(world) -> None:
    scene = Scene("T")
    left, _, _ = add_body(scene, "A", Vector2(-0.3, 0), gravity_scale=0.0)
    right, _, _ = add_body(scene, "B", Vector2(0.3, 0), gravity_scale=0.0)

    simulate(world, scene, 60)

    separation = right.transform.position.x - left.transform.position.x
    assert separation > 0.6


def test_bounce_with_restitution(world) -> None:
    scene = Scene("T")
    ground = add_static(scene, "Ground", Vector2(0, 0), Vector2(20, 1))
    ground.get_component(BoxCollider2D).restitution = 0.8

    obj, collider, _ = add_body(scene, "Ball", Vector2(0, 5))
    collider.restitution = 0.8

    peak_after_bounce = 0.0
    bounced = False
    for _ in range(400):
        world.step(scene, STEP)
        y = obj.transform.position.y
        if not bounced and y < 1.2:
            bounced = True
        if bounced:
            peak_after_bounce = max(peak_after_bounce, y)

    assert bounced is True
    assert peak_after_bounce > 1.5  # actually bounced back up


def test_no_restitution_means_no_bounce(world) -> None:
    scene = Scene("T")
    add_static(scene, "Ground", Vector2(0, 0), Vector2(20, 1))
    obj, _, _ = add_body(scene, "Box", Vector2(0, 5))

    heights = []
    for _ in range(300):
        world.step(scene, STEP)
        heights.append(obj.transform.position.y)

    settled = heights[-30:]
    assert max(settled) - min(settled) < 0.05


def test_friction_slows_horizontal_sliding(world) -> None:
    scene = Scene("T")
    ground = add_static(scene, "Ground", Vector2(0, 0), Vector2(40, 1))
    ground.get_component(BoxCollider2D).friction = 1.0

    obj, collider, body = add_body(scene, "Box", Vector2(0, 1.0))
    collider.friction = 1.0
    body.velocity = Vector2(10, 0)

    simulate(world, scene, 120)

    assert body.velocity.x < 10


# --- Triggers ----------------------------------------------------------------


class TriggerListener(Component):
    def __init__(self) -> None:
        super().__init__()
        self.entered = []
        self.stayed = 0
        self.exited = []

    def on_trigger_enter(self, other) -> None:
        self.entered.append(other)

    def on_trigger_stay(self, other) -> None:
        self.stayed += 1

    def on_trigger_exit(self, other) -> None:
        self.exited.append(other)


class CollisionListener(Component):
    def __init__(self) -> None:
        super().__init__()
        self.entered = []
        self.exited = []

    def on_collision_enter(self, collision) -> None:
        self.entered.append(collision)

    def on_collision_exit(self, collision) -> None:
        self.exited.append(collision)


def test_trigger_does_not_block_movement(world) -> None:
    """A pickup must not stop the player."""
    scene = Scene("T")
    zone, _, _ = add_body(scene, "Zone", Vector2(0, 0),
                          size=Vector2(4, 4), body_type=BodyType.STATIC, is_trigger=True)
    player, _, body = add_body(scene, "Player", Vector2(-3, 0), gravity_scale=0.0)
    body.velocity = Vector2(5, 0)

    simulate(world, scene, 90)

    assert player.transform.position.x > 2  # passed straight through


def test_trigger_enter_and_exit_fire(world) -> None:
    scene = Scene("T")
    zone, _, _ = add_body(scene, "Zone", Vector2(0, 0),
                          size=Vector2(2, 2), body_type=BodyType.STATIC, is_trigger=True)
    listener = TriggerListener()
    zone.add_component(listener)

    player, _, body = add_body(scene, "Player", Vector2(-4, 0), gravity_scale=0.0)
    body.velocity = Vector2(8, 0)

    simulate(world, scene, 120)

    assert len(listener.entered) == 1
    assert listener.stayed > 0
    assert len(listener.exited) == 1


def test_collision_enter_fires_once_per_contact(world) -> None:
    scene = Scene("T")
    ground = add_static(scene, "Ground", Vector2(0, 0), Vector2(20, 1))
    listener = CollisionListener()
    ground.add_component(listener)

    add_body(scene, "Box", Vector2(0, 4))
    simulate(world, scene, 240)

    assert len(listener.entered) == 1


def test_collision_reports_the_other_object(world) -> None:
    scene = Scene("T")
    ground = add_static(scene, "Ground", Vector2(0, 0), Vector2(20, 1))
    listener = CollisionListener()
    ground.add_component(listener)

    add_body(scene, "Box", Vector2(0, 3))
    simulate(world, scene, 200)

    assert listener.entered[0].game_object.name == "Box"


def test_broken_callback_does_not_stop_physics(world) -> None:
    """One buggy enemy script must not freeze the whole game."""
    class Exploding(Component):
        def on_collision_enter(self, collision) -> None:
            raise RuntimeError("user script bug")

    scene = Scene("T")
    ground = add_static(scene, "Ground", Vector2(0, 0), Vector2(20, 1))
    ground.add_component(Exploding())
    obj, _, _ = add_body(scene, "Box", Vector2(0, 3))

    simulate(world, scene, 200)

    assert obj.transform.position.y == pytest.approx(1.0, abs=0.05)


# --- World behavior ----------------------------------------------------------


def test_disabled_world_does_nothing(world) -> None:
    scene = Scene("T")
    obj, _, _ = add_body(scene, "Box", Vector2(0, 10))
    world.enabled = False

    simulate(world, scene, 60)

    assert obj.transform.position.y == pytest.approx(10)


def test_inactive_object_is_excluded(world) -> None:
    scene = Scene("T")
    add_static(scene, "Ground", Vector2(0, 0), Vector2(20, 1))
    obj, _, _ = add_body(scene, "Box", Vector2(0, 3))
    obj.active = False

    simulate(world, scene, 120)

    assert obj.transform.position.y == pytest.approx(3)


def test_static_pairs_are_skipped_in_broadphase(world) -> None:
    """Wall-vs-wall pairs must not reach narrow phase."""
    scene = Scene("T")
    for index in range(10):
        add_static(scene, f"Wall{index}", Vector2(index, 0), Vector2(1, 1))

    world.step(scene, STEP)

    assert world.last_pair_checks == 0


def test_overlap_point_query(world) -> None:
    scene = Scene("T")
    add_static(scene, "Ground", Vector2(0, 0), Vector2(4, 2))

    assert len(world.overlap_point(scene, Vector2(0, 0))) == 1
    assert world.overlap_point(scene, Vector2(50, 50)) == []


def test_no_scene_is_safe(world) -> None:
    world.step(None, STEP)  # must not raise


def test_zero_gravity_world(world) -> None:
    scene = Scene("T")
    world.gravity = Vector2.zero()
    obj, _, _ = add_body(scene, "Floater", Vector2(0, 5))

    simulate(world, scene, 60)

    assert obj.transform.position.y == pytest.approx(5)


def test_circle_rests_on_box_ground(world) -> None:
    scene = Scene("T")
    add_static(scene, "Ground", Vector2(0, 0), Vector2(20, 1))

    obj = scene.create_object("Ball")
    obj.transform.position = Vector2(0, 5)
    obj.add_component(CircleCollider2D(radius=0.5))
    obj.add_component(Rigidbody2D())

    simulate(world, scene, 240)

    assert obj.transform.position.y == pytest.approx(1.0, abs=0.06)


# --- Stacking ----------------------------------------------------------------
#
# Stacks are the standard stress test for a contact solver: contacts are
# coupled, so resolving one disturbs its neighbours. These pin the behaviour
# that the Baumgarte bias and solver iterations exist to provide.


def stack_boxes(scene: Scene, count: int) -> list:
    add_static(scene, "Ground", Vector2(0, 0), Vector2(20, 1))
    boxes = []
    for index in range(count):
        obj, _, _ = add_body(scene, f"Crate{index}", Vector2(0, 1.2 + index * 1.05))
        boxes.append(obj)
    return boxes


def test_stack_of_three_holds(world) -> None:
    scene = Scene("T")
    boxes = stack_boxes(scene, 3)

    simulate(world, scene, 300)

    heights = [box.transform.position.y for box in boxes]
    gaps = [heights[i + 1] - heights[i] for i in range(len(heights) - 1)]
    # Boxes are 1 unit tall, so neighbours must stay ~1 unit apart.
    assert min(gaps) > 0.95, f"stack collapsed: gaps={gaps}"


def test_tall_stack_does_not_collapse(world) -> None:
    scene = Scene("T")
    boxes = stack_boxes(scene, 5)

    simulate(world, scene, 300)

    heights = [box.transform.position.y for box in boxes]
    gaps = [heights[i + 1] - heights[i] for i in range(len(heights) - 1)]
    assert min(gaps) > 0.95, f"stack collapsed: gaps={gaps}"
    assert heights[0] == pytest.approx(1.0, abs=0.06)


def test_settled_stack_is_completely_still(world) -> None:
    """A settled stack must not buzz -- the classic bad-physics tell."""
    scene = Scene("T")
    boxes = stack_boxes(scene, 5)
    simulate(world, scene, 300)

    top_positions = []
    for _ in range(60):
        world.step(scene, STEP)
        top_positions.append(boxes[-1].transform.position.y)

    assert max(top_positions) - min(top_positions) < 0.005


def test_stack_is_stable_under_a_heavy_box(world) -> None:
    scene = Scene("T")
    add_static(scene, "Ground", Vector2(0, 0), Vector2(20, 1))
    bottom, _, _ = add_body(scene, "Light", Vector2(0, 1.0), mass=1.0)
    top, _, _ = add_body(scene, "Heavy", Vector2(0, 2.05), mass=10.0)

    simulate(world, scene, 300)

    gap = top.transform.position.y - bottom.transform.position.y
    assert gap > 0.9, "heavy box crushed through the light one"
