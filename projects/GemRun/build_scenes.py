"""Builds every scene in Gem Run via SceneCommandExecutor -- the exact
same API the editor's Hierarchy/Inspector panels and the AI Integration
Layer's tools call. Not a shortcut around real usage: this is what
`engine/project/templates.py` already does for the built-in project
templates, and it's real dogfooding of the public scene-construction
path, not a special back door.

Run directly:  python build_scenes.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

import engine.components  # noqa: F401 -- registers built-in components
from engine.ai_integration.command_executor import SceneCommandExecutor
from engine.components.rect_transform import ANCHOR_CENTER, ANCHOR_TOP_LEFT
from engine.scene.scene import Scene
from engine.scripting.script_loader import ScriptLoader

PROJECT_ROOT = Path(__file__).resolve().parent
SCENES_DIR = PROJECT_ROOT / "scenes"
SCRIPTS_DIR = PROJECT_ROOT / "scripts"

_scripts_loaded = False


def ensure_scripts_loaded() -> None:
    """Load GemRun's own components (GameManager, PlayerController, ...).

    Without this, `SceneCommandExecutor.add_component(obj, "GameManager")`
    fails -- silently, since `CommandResult` failures don't raise -- for
    every custom component in this project, because only the engine's
    built-in components (SpriteRenderer, BoxCollider2D, ...) exist in the
    registry until these scripts are loaded. Found by shipping scenes that
    looked fine on disk but had none of their gameplay scripts attached at
    all; `_checked_add_component` below now fails loudly instead.
    """
    global _scripts_loaded
    if _scripts_loaded:
        return
    result = ScriptLoader(SCRIPTS_DIR).load_all()
    if result.errors:
        raise RuntimeError(f"Script load errors: {[str(e) for e in result.errors]}")
    _scripts_loaded = True


def _checked_add_component(ex, object_id, component_type):
    result = ex.add_component(object_id, component_type)
    if not result.success:
        raise RuntimeError(f"add_component({component_type}) failed: {result.message}")
    return result


def _checked_set_property(ex, object_id, component_type, prop, value):
    result = ex.set_property(object_id, component_type, prop, value)
    if not result.success:
        raise RuntimeError(
            f"set_property({component_type}.{prop}) failed: {result.message}"
        )
    return result

GROUND_COLOR = [70, 75, 95]
PLAYER_COLOR = [90, 175, 255]
ENEMY_COLOR = [220, 90, 90]
GEM_COLOR = [255, 205, 70]
SPIKE_COLOR = [200, 60, 60]
GOAL_COLOR = [90, 220, 130]
BG_COLOR = [26, 28, 38]


def add_camera(ex, y=1.5):
    cam = ex.create_object("Main Camera").data["object_id"]
    _checked_add_component(ex, cam, "Camera")
    _checked_set_property(ex, cam, "Camera", "orthographic_size", 4.5)
    _checked_set_property(ex, cam, "Camera", "background_color", BG_COLOR)
    _checked_add_component(ex, cam, "CameraFollow")
    _checked_set_property(ex, cam, "Transform", "position", [0, y])
    return cam


def add_ground_segment(ex, name, x, y, width, height=1.0):
    obj = ex.create_object(name).data["object_id"]
    _checked_add_component(ex, obj, "SpriteRenderer")
    _checked_set_property(ex, obj, "SpriteRenderer", "size", [width, height])
    _checked_set_property(ex, obj, "SpriteRenderer", "color", GROUND_COLOR)
    _checked_add_component(ex, obj, "BoxCollider2D")
    _checked_set_property(ex, obj, "BoxCollider2D", "size", [width, height])
    _checked_set_property(ex, obj, "Transform", "position", [x, y])
    return obj


def add_player(ex, x, y):
    obj = ex.create_object("Player").data["object_id"]
    _checked_add_component(ex, obj, "SpriteRenderer")
    _checked_set_property(ex, obj, "SpriteRenderer", "size", [0.8, 1.2])
    _checked_set_property(ex, obj, "SpriteRenderer", "color", PLAYER_COLOR)
    _checked_add_component(ex, obj, "Rigidbody2D")
    _checked_add_component(ex, obj, "BoxCollider2D")
    _checked_set_property(ex, obj, "BoxCollider2D", "size", [0.8, 1.2])
    _checked_add_component(ex, obj, "PlayerController")
    _checked_set_property(ex, obj, "Transform", "position", [x, y])
    return obj


def add_gem(ex, x, y):
    obj = ex.create_object("Gem").data["object_id"]
    _checked_add_component(ex, obj, "SpriteRenderer")
    _checked_set_property(ex, obj, "SpriteRenderer", "size", [0.35, 0.35])
    _checked_set_property(ex, obj, "SpriteRenderer", "color", GEM_COLOR)
    _checked_add_component(ex, obj, "BoxCollider2D")
    _checked_set_property(ex, obj, "BoxCollider2D", "size", [0.35, 0.35])
    _checked_set_property(ex, obj, "BoxCollider2D", "is_trigger", True)
    _checked_add_component(ex, obj, "Gem")
    _checked_set_property(ex, obj, "Transform", "position", [x, y])
    return obj


def add_spike(ex, x, y):
    obj = ex.create_object("Spike").data["object_id"]
    _checked_add_component(ex, obj, "SpriteRenderer")
    _checked_set_property(ex, obj, "SpriteRenderer", "size", [0.6, 0.4])
    _checked_set_property(ex, obj, "SpriteRenderer", "color", SPIKE_COLOR)
    _checked_add_component(ex, obj, "BoxCollider2D")
    _checked_set_property(ex, obj, "BoxCollider2D", "size", [0.6, 0.4])
    _checked_set_property(ex, obj, "BoxCollider2D", "is_trigger", True)
    _checked_add_component(ex, obj, "Spike")
    _checked_set_property(ex, obj, "Transform", "position", [x, y])
    return obj


def add_enemy(ex, x, y, patrol_distance=2.0):
    obj = ex.create_object("Enemy").data["object_id"]
    _checked_add_component(ex, obj, "SpriteRenderer")
    _checked_set_property(ex, obj, "SpriteRenderer", "size", [0.7, 0.7])
    _checked_set_property(ex, obj, "SpriteRenderer", "color", ENEMY_COLOR)
    _checked_add_component(ex, obj, "Rigidbody2D")
    _checked_set_property(ex, obj, "Rigidbody2D", "gravity_scale", 0.0)
    _checked_add_component(ex, obj, "BoxCollider2D")
    _checked_set_property(ex, obj, "BoxCollider2D", "size", [0.7, 0.7])
    _checked_add_component(ex, obj, "Enemy")
    _checked_set_property(ex, obj, "Enemy", "patrol_distance", patrol_distance)
    _checked_set_property(ex, obj, "Transform", "position", [x, y])
    return obj


def add_goal(ex, x, y):
    obj = ex.create_object("Goal").data["object_id"]
    _checked_add_component(ex, obj, "SpriteRenderer")
    _checked_set_property(ex, obj, "SpriteRenderer", "size", [0.5, 1.5])
    _checked_set_property(ex, obj, "SpriteRenderer", "color", GOAL_COLOR)
    _checked_add_component(ex, obj, "BoxCollider2D")
    _checked_set_property(ex, obj, "BoxCollider2D", "size", [0.5, 1.5])
    _checked_set_property(ex, obj, "BoxCollider2D", "is_trigger", True)
    _checked_add_component(ex, obj, "GoalFlag")
    _checked_set_property(ex, obj, "Transform", "position", [x, y])
    return obj


def add_game_manager(ex):
    obj = ex.create_object("GameManager").data["object_id"]
    _checked_add_component(ex, obj, "GameManager")
    return obj


def add_hud(ex):
    canvas = ex.create_object("Canvas").data["object_id"]
    _checked_add_component(ex, canvas, "Canvas")

    label = ex.create_object("HudLabel", parent=canvas).data["object_id"]
    _checked_add_component(ex, label, "RectTransform")
    _checked_set_property(ex, label, "RectTransform", "anchor_min", list(ANCHOR_TOP_LEFT[0]))
    _checked_set_property(ex, label, "RectTransform", "anchor_max", list(ANCHOR_TOP_LEFT[1]))
    _checked_set_property(ex, label, "RectTransform", "anchored_position", [170, 25])
    _checked_set_property(ex, label, "RectTransform", "size", [320, 30])
    _checked_add_component(ex, label, "UIText")
    _checked_set_property(ex, label, "UIText", "text", "Lives: 3   Gems: 0   Level: 1")
    _checked_set_property(ex, label, "UIText", "font_size", 20)
    _checked_set_property(ex, label, "UIText", "color", [255, 230, 150])
    _checked_add_component(ex, label, "Hud")
    return canvas


def build_level(name: str, ground_segments, gems, spikes, enemies, goal, player_start) -> Scene:
    scene = Scene(name)
    ex = SceneCommandExecutor(scene)

    add_camera(ex)
    add_hud(ex)
    add_game_manager(ex)

    for i, (x, y, w) in enumerate(ground_segments):
        add_ground_segment(ex, f"Ground{i}", x, y, w)

    for x, y in gems:
        add_gem(ex, x, y)
    for x, y in spikes:
        add_spike(ex, x, y)
    for x, y, dist in enemies:
        add_enemy(ex, x, y, dist)

    add_goal(ex, *goal)
    add_player(ex, *player_start)

    return scene


def build_level1() -> Scene:
    return build_level(
        "Level1",
        ground_segments=[(0, -1, 20), (7, 1.5, 4), (12, 3, 3)],
        gems=[(2, 0.2), (7, 2.2), (12, 3.7)],
        spikes=[(4.5, -0.3)],
        enemies=[],
        goal=(13.5, 4.2),
        player_start=(-8, 1),
    )


def build_level2() -> Scene:
    return build_level(
        "Level2",
        ground_segments=[(0, -1, 10), (6, 0.5, 6), (13, -1, 10)],
        gems=[(0, 0.2), (6, 1.7), (13, 0.2), (17, 0.2)],
        spikes=[(9.5, 0.9)],
        enemies=[(6, 1.3, 1.5), (14.5, -0.3, 2.0)],
        goal=(18.5, 1.2),
        player_start=(-3, 1),
    )


def build_level3() -> Scene:
    return build_level(
        "Level3",
        ground_segments=[(0, -1, 6), (5, 1, 3), (9, 3, 3), (13, 1, 3), (17, -1, 8)],
        gems=[(0, 0.2), (5, 2.2), (9, 4.2), (13, 2.2), (17, 0.2), (20, 0.2)],
        spikes=[(3, -0.3), (15, -0.3)],
        enemies=[(9, 3.8, 1.0), (18.5, -0.3, 1.5)],
        goal=(21, 1.2),
        player_start=(-2, 1),
    )


def build_end_screen(name: str, message: str, color) -> Scene:
    scene = Scene(name)
    ex = SceneCommandExecutor(scene)

    cam = ex.create_object("Main Camera").data["object_id"]
    _checked_add_component(ex, cam, "Camera")
    _checked_set_property(ex, cam, "Camera", "orthographic_size", 4.5)
    _checked_set_property(ex, cam, "Camera", "background_color", BG_COLOR)

    canvas = ex.create_object("Canvas").data["object_id"]
    _checked_add_component(ex, canvas, "Canvas")

    title = ex.create_object("Title", parent=canvas).data["object_id"]
    _checked_add_component(ex, title, "RectTransform")
    _checked_set_property(ex, title, "RectTransform", "anchor_min", list(ANCHOR_CENTER[0]))
    _checked_set_property(ex, title, "RectTransform", "anchor_max", list(ANCHOR_CENTER[1]))
    _checked_set_property(ex, title, "RectTransform", "anchored_position", [0, -60])
    _checked_set_property(ex, title, "RectTransform", "size", [400, 50])
    _checked_add_component(ex, title, "UIText")
    _checked_set_property(ex, title, "UIText", "text", message)
    _checked_set_property(ex, title, "UIText", "font_size", 32)
    _checked_set_property(ex, title, "UIText", "color", color)
    _checked_set_property(ex, title, "UIText", "alignment", "center")

    summary = ex.create_object("Summary", parent=canvas).data["object_id"]
    _checked_add_component(ex, summary, "RectTransform")
    _checked_set_property(ex, summary, "RectTransform", "anchor_min", list(ANCHOR_CENTER[0]))
    _checked_set_property(ex, summary, "RectTransform", "anchor_max", list(ANCHOR_CENTER[1]))
    _checked_set_property(ex, summary, "RectTransform", "anchored_position", [0, 0])
    _checked_set_property(ex, summary, "RectTransform", "size", [300, 30])
    _checked_add_component(ex, summary, "UIText")
    _checked_set_property(ex, summary, "UIText", "text", "Best score: 0")
    _checked_set_property(ex, summary, "UIText", "font_size", 20)
    _checked_set_property(ex, summary, "UIText", "color", [220, 220, 220])
    _checked_set_property(ex, summary, "UIText", "alignment", "center")
    _checked_add_component(ex, summary, "EndScreenSummary")

    button = ex.create_object("RestartButton", parent=canvas).data["object_id"]
    _checked_add_component(ex, button, "RectTransform")
    _checked_set_property(ex, button, "RectTransform", "anchor_min", list(ANCHOR_CENTER[0]))
    _checked_set_property(ex, button, "RectTransform", "anchor_max", list(ANCHOR_CENTER[1]))
    _checked_set_property(ex, button, "RectTransform", "anchored_position", [0, 70])
    _checked_set_property(ex, button, "RectTransform", "size", [180, 50])
    _checked_add_component(ex, button, "UIImage")
    _checked_set_property(ex, button, "UIImage", "color", [70, 120, 200])
    _checked_add_component(ex, button, "Button")
    _checked_add_component(ex, button, "RestartButton")

    label = ex.create_object("RestartLabel", parent=button).data["object_id"]
    _checked_add_component(ex, label, "RectTransform")
    _checked_set_property(ex, label, "RectTransform", "anchor_min", list(ANCHOR_CENTER[0]))
    _checked_set_property(ex, label, "RectTransform", "anchor_max", list(ANCHOR_CENTER[1]))
    _checked_set_property(ex, label, "RectTransform", "size", [160, 30])
    _checked_add_component(ex, label, "UIText")
    _checked_set_property(ex, label, "UIText", "text", "Restart")
    _checked_set_property(ex, label, "UIText", "font_size", 20)
    _checked_set_property(ex, label, "UIText", "color", [255, 255, 255])
    _checked_set_property(ex, label, "UIText", "alignment", "center")

    return scene


def build_all() -> None:
    ensure_scripts_loaded()
    SCENES_DIR.mkdir(parents=True, exist_ok=True)
    build_level1().save(SCENES_DIR)
    build_level2().save(SCENES_DIR)
    build_level3().save(SCENES_DIR)
    build_end_screen("WinScreen", "You collected every gem!", [255, 220, 100]).save(SCENES_DIR)
    build_end_screen("GameOverScreen", "Game Over", [230, 90, 90]).save(SCENES_DIR)
    print(f"Built {len(list(SCENES_DIR.glob('*.scene')))} scenes in {SCENES_DIR}")


if __name__ == "__main__":
    build_all()
