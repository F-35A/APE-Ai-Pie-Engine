"""Tests for the Awake/Start two-phase component lifecycle.

Motivated by a real bug found building an actual game with this engine:
a "manager" component loading state in `start()` had that state
overwritten because another object's `update()` (which lazily triggers
its own `start()`) ran first and interacted with the manager before the
manager's own `start()` had fired. `on_awake` exists specifically to give
initialization code a guaranteed-first slot, scene-wide.
"""

from engine.components.component import Component
from engine.scene.game_object import GameObject
from engine.scene.scene import Scene


class RecordingComponent(Component):
    def __init__(self, log: list) -> None:
        super().__init__()
        self.log = log

    def on_awake(self) -> None:
        self.log.append(("awake", self))

    def start(self) -> None:
        self.log.append(("start", self))

    def update(self, delta_time: float) -> None:
        self.log.append(("update", self))


def test_awake_runs_before_start_on_the_same_component() -> None:
    log: list = []
    obj = GameObject("A")
    obj.add_component(RecordingComponent(log))

    obj.awake()
    obj.start()

    assert [event for event, _ in log] == ["awake", "start"]


def test_awake_is_called_only_once() -> None:
    log: list = []
    obj = GameObject("A")
    obj.add_component(RecordingComponent(log))

    obj.awake()
    obj.awake()
    obj.awake()

    assert [event for event, _ in log].count("awake") == 1


def test_scene_start_wakes_every_root_before_starting_any_of_them() -> None:
    """The core guarantee: ALL awakes complete before ANY starts, across
    every root object -- not just within one object.
    """
    log: list = []
    scene = Scene("T")
    for name in ("First", "Second", "Third"):
        obj = scene.create_object(name)
        obj.add_component(RecordingComponent(log))

    scene.start()

    events = [event for event, _ in log]
    assert events == ["awake", "awake", "awake", "start", "start", "start"]


def test_awake_runs_before_start_across_parent_and_child() -> None:
    log: list = []
    scene = Scene("T")
    parent = scene.create_object("Parent")
    child = scene.create_object("Child", parent=parent)
    parent.add_component(RecordingComponent(log))
    child.add_component(RecordingComponent(log))

    scene.start()

    events = [event for event, _ in log]
    assert events == ["awake", "awake", "start", "start"]


def test_manager_state_survives_being_used_before_its_own_start(monkeypatch) -> None:
    """The exact real-world shape of the bug this feature fixes: a
    dependent object's update() (running before the manager's own start,
    due to root_objects order) must see already-initialized manager state
    -- not have that state clobbered by the manager's own deferred start()
    moments later in the same frame.
    """

    class Manager(Component):
        def __init__(self) -> None:
            super().__init__()
            self.value = None

        def on_awake(self) -> None:
            self.value = "loaded"  # simulates reading persisted state

        def start(self) -> None:
            # A start() that (incorrectly, if this ran the bug's way)
            # would stomp state a dependent object already touched.
            pass

    class Dependent(Component):
        def __init__(self, manager: Manager, observed: list) -> None:
            super().__init__()
            self.manager = manager
            self.observed = observed

        def update(self, delta_time: float) -> None:
            self.observed.append(self.manager.value)

    scene = Scene("T")
    dependent_obj = scene.create_object("Dependent")  # added first
    manager_obj = scene.create_object("Manager")  # added second

    manager = Manager()
    manager_obj.add_component(manager)
    observed: list = []
    dependent_obj.add_component(Dependent(manager, observed))

    scene.start()
    scene.update(1 / 60)

    assert observed == ["loaded"]


def test_lazily_created_object_still_gets_awake_before_start() -> None:
    """An object created after the scene's initial start() sweep (e.g. a
    prefab instantiated at runtime) must still get its own awake-then-start,
    even though it missed the scene-wide sweep.
    """
    log: list = []
    scene = Scene("T")
    scene.start()  # initial sweep completes with nothing in the scene yet

    obj = scene.create_object("Spawned")
    obj.add_component(RecordingComponent(log))

    obj.update(1 / 60)  # the object's own first update, lazily initializing it

    assert [event for event, _ in log] == ["awake", "start", "update"]


def test_disabled_component_does_not_awake() -> None:
    log: list = []
    obj = GameObject("A")
    component = RecordingComponent(log)
    obj.add_component(component)
    component.enabled = False

    obj.awake()

    assert log == []


def test_inactive_object_does_not_awake() -> None:
    log: list = []
    obj = GameObject("A")
    obj.add_component(RecordingComponent(log))
    obj.active = False

    obj.awake()

    assert log == []
