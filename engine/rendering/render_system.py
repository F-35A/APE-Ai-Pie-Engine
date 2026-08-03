"""RenderSystem: turns a Scene into draw calls.

Runs once per rendered frame:

    1. Pick the active Camera and tell it the current viewport size.
    2. Collect every visible SpriteRenderer and TilemapRenderer in the
       scene into one unified list of drawables.
    3. Resolve any sprite paths / tileset paths that changed into textures.
    4. Sort by (sorting_layer, order_in_layer), then by descending world Y
       as a tiebreaker.
    5. Cull anything outside the camera view -- for tilemaps, cell by cell,
       so a large level costs no more per frame than what's on screen.
    6. Convert each world position to screen space and draw.

Step 4's Y tiebreaker is a small quality-of-life choice: in top-down
games, objects lower on the screen should overlap objects higher up (they
are "closer" to the viewer). Doing it automatically means a beginner's
top-down scene looks correct without touching sorting settings at all,
while `sorting_layer` remains available for explicit control -- and it is
why sprites and tiles share one sort pass rather than tiles always
drawing strictly behind sprites: a foreground tile layer given a higher
sorting_layer can still occlude the player correctly.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Union

from engine.components.camera import Camera
from engine.components.canvas import Canvas
from engine.components.grid import Grid
from engine.components.rect_transform import RectTransform
from engine.components.sprite_renderer import SpriteRenderer
from engine.components.tilemap_renderer import TilemapRenderer
from engine.components.ui_image import UIImage
from engine.components.ui_text import UIText
from engine.math.vector2 import Vector2
from engine.rendering.color import Color
from engine.rendering.renderer import Renderer
from engine.resources.resource_manager import ResourceManager
from engine.scene.game_object import GameObject
from engine.scene.scene import Scene
from engine.tilemap.tileset import TilesetLoader

#: Extra world-space margin used when culling, so a large sprite or tile
#: whose center is just off-screen is not incorrectly hidden.
CULL_MARGIN_UNITS: float = 4.0


@dataclass
class _TileDraw:
    """One visible, painted cell -- a lightweight stand-in for a sprite.

    Built fresh each frame from a `TilemapRenderer` + `Grid` pair rather
    than persisted, since which cells are on-screen changes as the camera
    moves and a level can hold far more painted cells than are ever
    visible at once.
    """

    world_position: Vector2
    half_extents: Vector2
    renderer: TilemapRenderer
    tile_index: int


class RenderSystem:
    """Draws a Scene through a Renderer, from the perspective of a Camera.

    Args:
        renderer: The backend to draw with.
        resources: Used to resolve sprite paths into textures.
        tileset_loader: Used to resolve tilemap tileset paths into sliced
            tile textures. Optional -- a project with tilemaps disabled
            has no need for one, and a scene with no TilemapRenderer works
            fine without it.
        pixels_per_unit: How many texture pixels make up one world unit.
    """

    def __init__(
        self,
        renderer: Renderer,
        resources: ResourceManager,
        tileset_loader: Optional[TilesetLoader] = None,
        pixels_per_unit: float = 100.0,
    ) -> None:
        self.renderer = renderer
        self.resources = resources
        self.tileset_loader = tileset_loader
        self.pixels_per_unit = pixels_per_unit
        #: Fallback camera used when a scene has none, so a beginner who
        #: forgets to add a Camera still sees their objects rather than a
        #: blank screen.
        self._fallback_camera = Camera()
        self._warned_missing_grid: set[int] = set()
        self.last_draw_count: int = 0
        self.last_culled_count: int = 0

    # --- Camera selection ---------------------------------------------------

    def find_active_camera(self, scene: Scene) -> Camera:
        """Return the highest-depth enabled Camera in the scene.

        Falls back to an internal default camera if the scene has none.
        """
        cameras = [
            camera
            for camera in scene.find_components(Camera)
            if camera.enabled
            and camera.game_object is not None
            and camera.game_object.active_in_hierarchy
        ]
        if not cameras:
            return self._fallback_camera
        return max(cameras, key=lambda c: c.depth)

    # --- Frame rendering ----------------------------------------------------

    def render(self, scene: Optional[Scene]) -> None:
        """Render one frame of `scene`. Safe to call with None."""
        if scene is None:
            self.renderer.begin_frame(Color.editor_background())
            self.renderer.end_frame()
            return

        camera = self.find_active_camera(scene)
        width, height = self.renderer.size
        camera.set_viewport_size(width, height)

        self.renderer.begin_frame(camera.background_color)

        drawn = 0
        culled = 0
        for entry in self._collect_drawables(scene, camera):
            if self._draw(entry, camera):
                drawn += 1
            else:
                culled += 1

        ui_drawn = self._render_ui(scene, width, height)

        self.renderer.end_frame()
        self.last_draw_count = drawn + ui_drawn
        self.last_culled_count = culled

    # --- Collection -----------------------------------------------------------

    def _collect_drawables(
        self, scene: Scene, camera: Camera
    ) -> list[Union[SpriteRenderer, _TileDraw]]:
        """Gather sprites and visible tiles into one sorted list."""
        drawables: list[Union[SpriteRenderer, _TileDraw]] = []

        for sprite in scene.find_components(SpriteRenderer):
            if not sprite.enabled or not sprite.visible:
                continue
            game_object = sprite.game_object
            if game_object is None or not game_object.active_in_hierarchy:
                continue
            if sprite.needs_reload():
                sprite.mark_loaded(self.resources.load_texture(sprite.sprite_path))
            drawables.append(sprite)

        for tilemap_renderer in scene.find_components(TilemapRenderer):
            drawables.extend(self._collect_tile_draws(tilemap_renderer, camera))

        drawables.sort(key=self._sort_key)
        return drawables

    def _sort_key(self, entry: Union[SpriteRenderer, _TileDraw]) -> tuple:
        if isinstance(entry, _TileDraw):
            renderer = entry.renderer
            return (renderer.sorting_layer, renderer.order_in_layer, -entry.world_position.y)
        return (entry.sorting_layer, entry.order_in_layer, -entry.transform.world_position.y)

    def _collect_tile_draws(
        self, tilemap_renderer: TilemapRenderer, camera: Camera
    ) -> list[_TileDraw]:
        """Visible, painted cells for one TilemapRenderer, culled to the camera."""
        if not tilemap_renderer.enabled or not tilemap_renderer.visible:
            return []
        game_object = tilemap_renderer.game_object
        if game_object is None or not game_object.active_in_hierarchy:
            return []

        tilemap = tilemap_renderer.tilemap
        if tilemap is None or tilemap.bounds is None:
            return []

        grid = game_object.get_component_in_parent(Grid)
        if grid is None:
            if id(tilemap_renderer) not in self._warned_missing_grid:
                self._warned_missing_grid.add(id(tilemap_renderer))
                import logging

                logging.getLogger("ape.rendering").warning(
                    "TilemapRenderer on '%s' has no Grid in its parent chain; skipping",
                    game_object.name,
                )
            return []

        if tilemap_renderer.needs_reload(tilemap) and self.tileset_loader is not None:
            tileset = self.tileset_loader.load(
                tilemap.tileset_path, tilemap.tile_width, tilemap.tile_height
            )
            tilemap_renderer.mark_loaded(tileset, tilemap.tileset_path)

        min_cell, max_cell = self._visible_cell_range(grid, camera, tilemap.bounds)
        half_extents = grid.cell_world_half_extents()

        draws: list[_TileDraw] = []
        for x in range(min_cell[0], max_cell[0] + 1):
            for y in range(min_cell[1], max_cell[1] + 1):
                tile_index = tilemap.get_tile((x, y))
                if tile_index is None:
                    continue
                draws.append(_TileDraw(
                    world_position=grid.cell_to_world((x, y)),
                    half_extents=half_extents,
                    renderer=tilemap_renderer,
                    tile_index=tile_index,
                ))
        return draws

    def _visible_cell_range(
        self,
        grid: Grid,
        camera: Camera,
        tilemap_bounds: tuple[tuple[int, int], tuple[int, int]],
    ) -> tuple[tuple[int, int], tuple[int, int]]:
        """Intersect the tilemap's painted bounds with what the camera can see.

        This is what keeps a large level cheap: a map with a million
        painted cells still costs only "however many are on screen" per
        frame, not "however many exist".
        """
        half_view = camera.world_size * 0.5 + Vector2(CULL_MARGIN_UNITS, CULL_MARGIN_UNITS)
        center = camera.world_center
        view_min = grid.world_to_cell(center - half_view)
        view_max = grid.world_to_cell(center + half_view)

        (map_min_x, map_min_y), (map_max_x, map_max_y) = tilemap_bounds
        return (
            (max(view_min[0], map_min_x), max(view_min[1], map_min_y)),
            (min(view_max[0], map_max_x), min(view_max[1], map_max_y)),
        )

    # --- Drawing -----------------------------------------------------------

    def _draw(self, entry: Union[SpriteRenderer, _TileDraw], camera: Camera) -> bool:
        if isinstance(entry, _TileDraw):
            return self._draw_tile(entry, camera)
        return self._draw_sprite(entry, camera)

    def _draw_sprite(self, sprite: SpriteRenderer, camera: Camera) -> bool:
        """Draw one sprite. Returns False if it was culled."""
        transform = sprite.transform
        if transform is None:
            return False

        world_position = transform.world_position
        if not camera.is_visible(world_position, margin=CULL_MARGIN_UNITS):
            return False

        screen_position = camera.world_to_screen(world_position)
        world_scale = transform.world_scale
        rotation = transform.world_rotation

        if sprite.texture is None:
            pixel_size = Vector2(
                abs(sprite.size.x * world_scale.x) * camera.pixels_per_unit,
                abs(sprite.size.y * world_scale.y) * camera.pixels_per_unit,
            )
            self.renderer.draw_rect(screen_position, pixel_size, sprite.color, rotation)
            return True

        unit_scale = camera.pixels_per_unit / self.pixels_per_unit
        draw_scale = Vector2(world_scale.x * unit_scale, world_scale.y * unit_scale)

        self.renderer.draw_texture(
            texture=sprite.texture,
            screen_position=screen_position,
            scale=draw_scale,
            rotation=rotation,
            tint=sprite.color,
            flip_x=sprite.flip_x,
            flip_y=sprite.flip_y,
        )
        return True

    def _draw_tile(self, tile: _TileDraw, camera: Camera) -> bool:
        """Draw one tile cell. Returns False if it was culled."""
        if not camera.is_visible(tile.world_position, margin=CULL_MARGIN_UNITS):
            return False

        screen_position = camera.world_to_screen(tile.world_position)
        pixel_size = Vector2(
            tile.half_extents.x * 2 * camera.pixels_per_unit,
            tile.half_extents.y * 2 * camera.pixels_per_unit,
        )

        renderer = tile.renderer
        tileset = renderer.tileset
        tile_entry = tileset.get_tile(tile.tile_index) if tileset else None

        if tile_entry is None:
            # No tileset assigned (or an out-of-range index): a colored
            # placeholder square, so a freshly painted map is visible
            # before any art is imported -- same affordance SpriteRenderer
            # gives a beginner with no sprite assigned yet.
            self.renderer.draw_rect(screen_position, pixel_size, renderer.color, 0.0)
            return True

        self.renderer.draw_texture(
            texture=tile_entry.texture,
            screen_position=screen_position,
            scale=Vector2(
                pixel_size.x / tile_entry.texture.width,
                pixel_size.y / tile_entry.texture.height,
            ),
            rotation=0.0,
            tint=renderer.color,
        )
        return True

    def __repr__(self) -> str:
        return f"<RenderSystem drew={self.last_draw_count} culled={self.last_culled_count}>"

    # --- UI rendering ---------------------------------------------------------
    #
    # UI is drawn in raw screen pixels (Y down, top-left origin) with no
    # Camera involved at all -- see the Canvas module docstring for why
    # screen-space-overlay needs no world-to-screen conversion. Canvases
    # sort by `sorting_order`; elements within one Canvas draw in scene-tree
    # order, matching UISystem's hit-testing so "what's on top visually" and
    # "what receives clicks" can never disagree.

    def _render_ui(self, scene: Scene, viewport_width: int, viewport_height: int) -> int:
        drawn = 0
        canvases = [
            canvas
            for canvas in scene.find_components(Canvas)
            if canvas.enabled
            and canvas.game_object is not None
            and canvas.game_object.active_in_hierarchy
        ]
        canvases.sort(key=lambda c: c.sorting_order)

        for canvas in canvases:
            for obj in self._ui_elements_in_tree_order(canvas.game_object):
                rect_transform = obj.get_component(RectTransform)
                if rect_transform is None:
                    continue
                rect = rect_transform.compute_rect(viewport_width, viewport_height)

                image = obj.get_component(UIImage)
                if image is not None and image.enabled and image.visible:
                    if self._draw_ui_image(image, rect):
                        drawn += 1

                text = obj.get_component(UIText)
                if text is not None and text.enabled:
                    if self._draw_ui_text(text, rect):
                        drawn += 1
        return drawn

    @staticmethod
    def _ui_elements_in_tree_order(root: GameObject):
        for obj in root.iter_hierarchy():
            if obj.active_in_hierarchy:
                yield obj

    def _draw_ui_image(self, image: UIImage, rect) -> bool:
        if image.needs_reload():
            image.mark_loaded(self.resources.load_texture(image.sprite_path))

        center = Vector2(rect.x + rect.width / 2, rect.y + rect.height / 2)
        if image.texture is None:
            self.renderer.draw_rect(center, Vector2(rect.width, rect.height), image.color)
            return True

        self.renderer.draw_texture(
            texture=image.texture,
            screen_position=center,
            scale=Vector2(
                rect.width / image.texture.width, rect.height / image.texture.height
            ),
            rotation=0.0,
            tint=image.color,
        )
        return True

    def _draw_ui_text(self, text: UIText, rect) -> bool:
        if text.needs_reload():
            text.mark_loaded(
                self.renderer.render_text_texture(text.text, text.font_size, text.color)
            )
        if text.texture is None:
            return False

        # Horizontal alignment within the rect; vertically centered, which
        # is the least surprising default for a single line of text.
        if text.alignment.value == "left":
            x = rect.x + text.texture.width / 2
        elif text.alignment.value == "right":
            x = rect.x + rect.width - text.texture.width / 2
        else:
            x = rect.x + rect.width / 2
        y = rect.y + rect.height / 2

        self.renderer.draw_texture(
            texture=text.texture,
            screen_position=Vector2(x, y),
            scale=Vector2.one(),
            rotation=0.0,
            tint=Color.white(),  # color is already baked into the rendered texture
        )
        return True
