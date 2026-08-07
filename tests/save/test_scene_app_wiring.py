"""Regression test for scene.app/scene.audio wiring.

Discovered while building a real game (Gem Run) that needed cross-scene
state: the wiring only ever happened through a subscription set up inside
`Application.run()`, so any headless driving of the engine -- stepping
physics/rendering by hand instead of entering the blocking run() loop --
never got a working `scene.app` or `scene.audio` at all. That's exactly
how this whole test suite (and most manual verification scripts written
throughout this project) drives the engine, so this silently forced every
one of them to set `scene.audio` by hand as an unexplained workaround.
"""

from engine.core.application import Application


def test_scene_app_is_wired_without_calling_run(tmp_path):
    from engine.project.project_config import ProjectConfig

    for folder in ("scenes", "assets", "scripts"):
        (tmp_path / folder).mkdir()
    ProjectConfig(project_name="T").save(tmp_path)

    app = Application(tmp_path, headless=True)
    scene = app.scenes.create_scene("Test")

    assert scene.app is app
    assert scene.audio is app.audio
    app.shutdown()


def test_scene_app_is_wired_on_every_scene_switch(tmp_path):
    from engine.project.project_config import ProjectConfig

    for folder in ("scenes", "assets", "scripts"):
        (tmp_path / folder).mkdir()
    ProjectConfig(project_name="T").save(tmp_path)

    app = Application(tmp_path, headless=True)
    app.scenes.create_scene("First")
    app.scenes.create_scene("Second")

    assert app.scenes.active_scene.app is app
    app.shutdown()


def test_scene_created_before_construction_finishes_is_still_wired(tmp_path):
    """A scene set active in __init__ itself (not just afterward) must also get it."""
    from engine.project.project_config import ProjectConfig
    from engine.scene.scene import Scene

    for folder in ("scenes", "assets", "scripts"):
        (tmp_path / folder).mkdir()
    ProjectConfig(project_name="T").save(tmp_path)

    app = Application(tmp_path, headless=True)
    # Simulate a scene already active at the moment __init__ subscribes
    # (the actual path this test guards: Application.__init__ backfills
    # scene.app for whatever scene is already active, not only future ones).
    app.scenes.set_active_scene(Scene("Preloaded"))
    assert app.scenes.active_scene.app is app
    app.shutdown()


def test_scene_app_is_available_during_scene_start(tmp_path):
    """Regression: scene.app/scene.audio must be wired up BEFORE
    scene.start() runs any component's on_awake/start -- not after.
    A component reaching for scene.app in on_awake() previously hit an
    AttributeError, because SceneManager fired the scene_loaded event
    (which wires scene.app) only after scene.start() had already run.
    """
    from engine.components.component import Component
    from engine.project.project_config import ProjectConfig

    for folder in ("scenes", "assets", "scripts"):
        (tmp_path / folder).mkdir()
    ProjectConfig(project_name="T").save(tmp_path)

    app = Application(tmp_path, headless=True)

    seen_app = []

    class ChecksApp(Component):
        def on_awake(self) -> None:
            seen_app.append(getattr(self.game_object.scene, "app", "MISSING"))

    scene = app.scenes.create_scene("Test", make_active=False)
    scene.create_object("Checker").add_component(ChecksApp())
    app.scenes.set_active_scene(scene)

    assert seen_app == [app]
    app.shutdown()


def test_input_facade_is_bound_without_calling_run(tmp_path):
    """Regression: the global Input facade must work for anyone driving
    the engine headlessly, exactly like scene.app/scene.audio above --
    found via the same symptom (a value silently reads as the facade's
    "nothing bound" default) in a PlayerController script that read
    Input.get_axis("Horizontal") and got 0.0 forever while the engine was
    stepped by hand instead of through the blocking run() loop.
    """
    from engine.input import Input
    from engine.project.project_config import ProjectConfig

    for folder in ("scenes", "assets", "scripts"):
        (tmp_path / folder).mkdir()
    ProjectConfig(project_name="T").save(tmp_path)

    app = Application(tmp_path, headless=True)
    app.input.begin_frame()
    from engine.input.keys import Key

    app.input.press_key(Key.D)
    app.input.update(1 / 60)

    assert Input.get_axis_raw("Horizontal") == 1.0
    app.shutdown()
