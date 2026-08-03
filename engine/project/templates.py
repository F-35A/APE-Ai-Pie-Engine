"""Project templates: what "New Project" actually builds.

Per the design brief, templates are the starting point choices offered
when creating a project (Empty2D, Platformer, TopDown, TopDownAngled,
VisualNovel, Custom), each producing an "extremely minimal" base -- a
camera correctly configured for that genre and, when relevant, one or two
placeholder objects -- not a playable demo game. The point is that the
first thing a beginner sees after "Create" already looks and behaves like
the kind of game they picked, rather than an empty gray screen they have
to configure by hand before anything makes sense.

Tilemap is a separate, independent toggle (per the brief: "Tilemap should
be optional during project creation"), not baked into any one template.
Each template only *suggests* a sensible default for that toggle --
Platformer and the TopDown variants default it on, since tile-based level
geometry is the common case for those genres; Empty and VisualNovel default
it off. The wizard always lets the user override every default before
creating the project.

Honest scope note -- "angled" top-down
----------------------------------------
This is a strictly 2D, orthographic engine (see the Phase 3 rendering
notes) with no camera rotation or depth axis. `TOPDOWN_ANGLED` cannot
therefore give true isometric depth sorting or a rotated camera the way a
2.5D or 3D engine would. What it *does* provide, honestly: a Grid using
rectangular (2:1) cells, which is the standard trick 2D tools use to make
straight-down tile art read as an oblique "3/4" view, plus the same
Y-based draw sorting `TOPDOWN` already gets for free from `RenderSystem`.
Anything beyond that -- diamond-shaped tiles, true isometric math -- is out
of scope for this minimal base and would be a later, separate system.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import TYPE_CHECKING, Callable, Optional

from engine.math.vector2 import Vector2
from engine.rendering.color import Color

if TYPE_CHECKING:
    from engine.ai_integration.command_executor import SceneCommandExecutor


class ProjectTemplate(str, Enum):
    """Available starting points for a new project."""

    EMPTY_2D = "Empty2D"
    PLATFORMER = "Platformer"
    TOPDOWN = "TopDown"
    TOPDOWN_ANGLED = "TopDownAngled"
    VISUAL_NOVEL = "VisualNovel"
    CUSTOM = "Custom"

    @staticmethod
    def from_any(value: "ProjectTemplate | str") -> "ProjectTemplate":
        """Coerce a string or ProjectTemplate, falling back to Empty2D."""
        if isinstance(value, ProjectTemplate):
            return value
        try:
            return ProjectTemplate(str(value))
        except ValueError:
            return ProjectTemplate.EMPTY_2D


@dataclass
class TemplateDefaults:
    """Recommended `project.ape` settings for a template.

    These are *defaults shown to the user*, not forced choices -- the
    Project Wizard pre-fills its Advanced section with these and the user
    can change any of them before creating the project, matching "Default
    users should not need advanced settings" (sensible without being
    opened) while not locking anyone out of the options underneath.
    """

    physics: bool = True
    tilemap: bool = False
    audio: bool = True
    ui: bool = True
    animation: bool = True
    pixel_perfect: bool = False
    resolution: tuple[int, int] = (1280, 720)
    description_key: str = ""


@dataclass
class ProjectTemplateInfo:
    """Everything needed to describe and build one template.

    Attributes:
        template: Which template this is.
        defaults: Recommended `project.ape` settings.
        build_scene: Populates a freshly created scene with this
            template's minimal starter objects. Takes the
            `SceneCommandExecutor` (so every object it creates goes through
            the same undoable, audited path as anything a user or an AI
            agent does) and whether the tilemap toggle was enabled.
    """

    template: ProjectTemplate
    defaults: TemplateDefaults
    build_scene: Callable[["SceneCommandExecutor", bool], None]


# --- Shared helpers ------------------------------------------------------------


def _add_camera(
    executor: "SceneCommandExecutor",
    orthographic_size: float = 5.0,
    background: Color | None = None,
) -> str:
    """Create the one object every template needs: a working camera."""
    result = executor.create_object("Main Camera")
    object_id = result.data["object_id"]
    executor.add_component(object_id, "Camera")
    executor.set_property(object_id, "Camera", "orthographic_size", orthographic_size)
    if background is not None:
        executor.set_property(object_id, "Camera", "background_color",
                              [background.r, background.g, background.b])
    return object_id


def _add_tile_layer(
    executor: "SceneCommandExecutor",
    cell_size: Vector2,
    name: str = "Grid",
    with_collider: bool = True,
) -> tuple[str, str]:
    """Create the Grid -> Tilemap(+TilemapRenderer) pair, per the design
    brief: "If enabled: Automatically create Grid, Tilemap, Tilemap
    Renderer." Matches Unity's own convention of Tilemap and
    TilemapRenderer living together on one child of the Grid.

    Args:
        with_collider: Whether to also attach `TilemapCollider2D`. A
            platformer's ground tiles are meant to be solid platforms, so
            they default to True. A top-down game's floor tiles are meant
            to be *walked on*, not blocked by -- painting them solid would
            leave the player unable to stand anywhere they just painted,
            which defeats the point of a floor. Top-down templates below
            pass False for their starter floor layer for exactly that
            reason; a separate walls/obstacles layer with collision is
            what a real top-down level would add on top of it.

    Returns (grid_id, tilemap_layer_id) so callers can paint starter tiles
    into the layer directly -- painting isn't a `Component.serialized_fields`
    property `SetProperty` can reach, so it goes through the Tilemap
    instance itself rather than the executor.
    """
    grid_result = executor.create_object(name)
    grid_id = grid_result.data["object_id"]
    executor.add_component(grid_id, "Grid")
    executor.set_property(grid_id, "Grid", "cell_size", [cell_size.x, cell_size.y])

    layer_result = executor.create_object("Tilemap", parent=grid_id)
    layer_id = layer_result.data["object_id"]
    executor.add_component(layer_id, "Tilemap")
    if with_collider:
        executor.add_component(layer_id, "TilemapCollider2D")
    executor.add_component(layer_id, "TilemapRenderer")
    return grid_id, layer_id


#: Tint for a painted-but-textureless tile layer. Matches the non-tilemap
#: `Ground` placeholder's color (see `_build_platformer`'s `else` branch),
#: so the two starting points -- tilemap on or off -- look like the same
#: deliberate choice of ground rather than one being an unstyled default.
FLOOR_TINT = Color(70, 75, 95)


def _paint_floor(executor: "SceneCommandExecutor", layer_id: str, cell_y: int) -> None:
    """Paint a wide starter floor strip into a tile layer.

    An empty Tilemap has no tiles, which means no collision and nothing
    visible -- for a template whose whole point is "land on something",
    that would leave a beginner falling through a floor that looks present
    in the Hierarchy but isn't there in the scene. A minimal painted strip
    is what makes the tilemap option actually demonstrate what it's for.
    """
    from engine.components.tilemap import Tilemap

    tilemap = executor.find_object(layer_id).get_component(Tilemap)
    tilemap.fill_rect((-12, cell_y), (12, cell_y), 0)
    executor.set_property(
        layer_id, "TilemapRenderer", "color", [FLOOR_TINT.r, FLOOR_TINT.g, FLOOR_TINT.b]
    )


def _paint_floor_patch(executor: "SceneCommandExecutor", layer_id: str) -> None:
    """Paint a modest square patch, for genres with no meaningful gravity.

    Top-down games generally expect ground tiles under the whole visible
    play area rather than one strip, so a patch reads as "the floor" where
    a single row would look like a stray platform.
    """
    from engine.components.tilemap import Tilemap

    tilemap = executor.find_object(layer_id).get_component(Tilemap)
    tilemap.fill_rect((-6, -6), (6, 6), 0)
    executor.set_property(
        layer_id, "TilemapRenderer", "color", [FLOOR_TINT.r, FLOOR_TINT.g, FLOOR_TINT.b]
    )


def _add_placeholder(
    executor: "SceneCommandExecutor",
    name: str,
    position: Vector2,
    size: Vector2,
    color: Color,
    sorting_layer: int = 0,
) -> str:
    """A colored-rectangle stand-in object -- no art required to start."""
    result = executor.create_object(name)
    object_id = result.data["object_id"]
    executor.add_component(object_id, "SpriteRenderer")
    executor.set_property(object_id, "SpriteRenderer", "size", [size.x, size.y])
    executor.set_property(object_id, "SpriteRenderer", "color",
                          [color.r, color.g, color.b])
    executor.set_property(object_id, "SpriteRenderer", "sorting_layer", sorting_layer)
    executor.set_property(object_id, "Transform", "position", [position.x, position.y])
    return object_id


# --- Template builders -----------------------------------------------------------


def _build_empty(executor: "SceneCommandExecutor", tilemap_enabled: bool) -> None:
    """Empty 2D: just a camera. The genuinely blank starting point."""
    _add_camera(executor)
    if tilemap_enabled:
        _add_tile_layer(executor, Vector2(1, 1))
        # Empty2D is deliberately left unpainted: it is the "truly blank"
        # starting point, not a floor demonstration.


def _build_platformer(executor: "SceneCommandExecutor", tilemap_enabled: bool) -> None:
    """Side-view platformer: gravity-affected player over a ground strip."""
    _add_camera(executor, orthographic_size=6.0)

    if tilemap_enabled:
        _, layer_id = _add_tile_layer(executor, Vector2(1, 1))
        executor.rename_object(layer_id, "Ground")
        _paint_floor(executor, layer_id, cell_y=-3)
    else:
        ground_id = _add_placeholder(
            executor, "Ground", Vector2(0, -4), Vector2(20, 1),
            Color(70, 75, 95), sorting_layer=-10,
        )
        # _add_placeholder is purely visual (SpriteRenderer only). A
        # platformer's ground must actually catch the player, so a
        # collider is added explicitly here -- the tile-layer branch above
        # gets this automatically from TilemapCollider2D, but the plain
        # rectangle path does not get one for free.
        executor.add_component(ground_id, "BoxCollider2D")
        executor.set_property(ground_id, "BoxCollider2D", "size", [20, 1])

    player_id = executor.create_object("Player").data["object_id"]
    executor.add_component(player_id, "SpriteRenderer")
    executor.set_property(player_id, "SpriteRenderer", "size", [0.9, 1.4])
    executor.set_property(player_id, "SpriteRenderer", "color", [90, 175, 255])
    executor.add_component(player_id, "Rigidbody2D")
    executor.add_component(player_id, "BoxCollider2D")
    executor.set_property(player_id, "BoxCollider2D", "size", [0.9, 1.4])
    executor.set_property(player_id, "Transform", "position", [0, 2])


def _build_topdown(executor: "SceneCommandExecutor", tilemap_enabled: bool) -> None:
    """Straight-down top-down: player with no gravity, free 8-way movement."""
    _add_camera(executor, orthographic_size=6.0, background=Color(35, 40, 32))

    if tilemap_enabled:
        # with_collider=False: this is walkable floor, not an obstacle --
        # see _add_tile_layer's docstring for why a top-down floor must
        # not be solid.
        _, layer_id = _add_tile_layer(executor, Vector2(1, 1), with_collider=False)
        _paint_floor_patch(executor, layer_id)

    player_id = executor.create_object("Player").data["object_id"]
    executor.add_component(player_id, "SpriteRenderer")
    executor.set_property(player_id, "SpriteRenderer", "size", [0.9, 0.9])
    executor.set_property(player_id, "SpriteRenderer", "color", [90, 175, 255])
    executor.add_component(player_id, "Rigidbody2D")
    # Top-down games almost always want zero gravity: movement is driven
    # entirely by script, not by falling. This is the one place a template
    # differs from the engine-wide physics default, and it's set on the
    # object rather than globally so a scene can still mix in a side-view
    # sub-area later without a global setting fighting it.
    executor.set_property(player_id, "Rigidbody2D", "gravity_scale", 0.0)
    executor.add_component(player_id, "BoxCollider2D")
    executor.set_property(player_id, "BoxCollider2D", "size", [0.9, 0.9])


def _build_topdown_angled(executor: "SceneCommandExecutor", tilemap_enabled: bool) -> None:
    """Oblique top-down: same as straight top-down, with rectangular cells
    approximating a 3/4 view (see the module docstring's honest scope note).
    """
    _add_camera(executor, orthographic_size=6.0, background=Color(35, 40, 32))

    if tilemap_enabled:
        _, layer_id = _add_tile_layer(executor, Vector2(1, 0.5), with_collider=False)
        _paint_floor_patch(executor, layer_id)

    player_id = executor.create_object("Player").data["object_id"]
    executor.add_component(player_id, "SpriteRenderer")
    executor.set_property(player_id, "SpriteRenderer", "size", [0.9, 0.9])
    executor.set_property(player_id, "SpriteRenderer", "color", [90, 175, 255])
    executor.add_component(player_id, "Rigidbody2D")
    executor.set_property(player_id, "Rigidbody2D", "gravity_scale", 0.0)
    executor.add_component(player_id, "BoxCollider2D")
    executor.set_property(player_id, "BoxCollider2D", "size", [0.9, 0.9])


def _build_visual_novel(executor: "SceneCommandExecutor", tilemap_enabled: bool) -> None:
    """Visual novel: a fixed camera and a full-frame background placeholder.

    Physics and tilemap are irrelevant to this genre, so the wizard
    defaults both off (see `VISUAL_NOVEL_DEFAULTS`) regardless of the
    `tilemap_enabled` argument, which is honored only if the user
    explicitly overrode it in Advanced settings.

    Dialogue box / text / choice UI is intentionally not created here: the
    `ui` system is scaffolded but not yet implemented (see the roadmap),
    so this template's "extremely minimal base" is exactly the camera and
    background a visual novel needs to start from, not a placeholder for
    UI that does not exist yet.
    """
    camera_id = _add_camera(
        executor, orthographic_size=5.0, background=Color(18, 16, 22)
    )
    executor.set_property(camera_id, "Camera", "depth", 0)

    _add_placeholder(
        executor, "Background", Vector2(0, 0), Vector2(16, 9),
        Color(40, 36, 48), sorting_layer=-10,
    )

    if tilemap_enabled:
        _add_tile_layer(executor, Vector2(1, 1))
        # Visual novels have no floor concept; a tile layer here (only
        # reachable if the user explicitly overrides the Advanced default)
        # is left blank for the user to define themselves.
        # Empty2D is deliberately left unpainted: it is the "truly blank"
        # starting point, not a floor demonstration.


# --- Registry --------------------------------------------------------------------

TEMPLATES: dict[ProjectTemplate, ProjectTemplateInfo] = {
    ProjectTemplate.EMPTY_2D: ProjectTemplateInfo(
        ProjectTemplate.EMPTY_2D,
        TemplateDefaults(
            physics=True, tilemap=False, description_key="template.empty2d.description"
        ),
        _build_empty,
    ),
    ProjectTemplate.PLATFORMER: ProjectTemplateInfo(
        ProjectTemplate.PLATFORMER,
        TemplateDefaults(
            physics=True, tilemap=True, description_key="template.platformer.description"
        ),
        _build_platformer,
    ),
    ProjectTemplate.TOPDOWN: ProjectTemplateInfo(
        ProjectTemplate.TOPDOWN,
        TemplateDefaults(
            physics=True, tilemap=True, description_key="template.topdown.description"
        ),
        _build_topdown,
    ),
    ProjectTemplate.TOPDOWN_ANGLED: ProjectTemplateInfo(
        ProjectTemplate.TOPDOWN_ANGLED,
        TemplateDefaults(
            physics=True, tilemap=True,
            description_key="template.topdown_angled.description",
        ),
        _build_topdown_angled,
    ),
    ProjectTemplate.VISUAL_NOVEL: ProjectTemplateInfo(
        ProjectTemplate.VISUAL_NOVEL,
        TemplateDefaults(
            physics=False, tilemap=False, animation=True,
            description_key="template.visual_novel.description",
        ),
        _build_visual_novel,
    ),
    ProjectTemplate.CUSTOM: ProjectTemplateInfo(
        ProjectTemplate.CUSTOM,
        TemplateDefaults(
            physics=True, tilemap=False, description_key="template.custom.description"
        ),
        _build_empty,
    ),
}


def get_template(template: ProjectTemplate | str) -> ProjectTemplateInfo:
    """Look up a template, falling back to Empty2D for unknown names."""
    return TEMPLATES[ProjectTemplate.from_any(template)]


def build_starter_scene(
    template: ProjectTemplate | str,
    executor: "SceneCommandExecutor",
    tilemap_enabled: bool,
) -> None:
    """Populate `executor`'s scene with the given template's minimal base."""
    get_template(template).build_scene(executor, tilemap_enabled)
