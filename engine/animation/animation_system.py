"""AnimationSystem: advances every Animator and pushes frames to sprites.

Runs once per variable-rate frame (animation is visual, matching
RenderSystem and UISystem, unlike PhysicsWorld's fixed step).

Reuses `TilesetLoader` to slice animation strips -- an animation sheet
*is* a tileset, just one that gets stepped through in sequence rather than
painted onto a grid. Reusing the same slicing and caching code means an
animation sheet is loaded once regardless of how many Animators play from
it (a dozen identical enemies sharing one walk-cycle sheet cost one slice,
not twelve).

Pushing frames into the sibling SpriteRenderer via its existing
`mark_loaded` -- the same method `RenderSystem` uses when a `sprite_path`
resolves -- means no changes were needed to `RenderSystem` or
`SpriteRenderer` to support animation at all; playback just drives the
same texture slot a static sprite would set once.
"""

from __future__ import annotations

from typing import Optional

from engine.components.animator import Animator
from engine.scene.scene import Scene
from engine.tilemap.tileset import Tileset, TilesetLoader


class AnimationSystem:
    """Advances Animators and resolves their current frame's texture.

    Args:
        tileset_loader: Used to slice and cache animation sheets. Optional
            -- a project with no animated sprites needs none, matching
            every other optional system in the engine.
    """

    def __init__(self, tileset_loader: Optional[TilesetLoader] = None) -> None:
        self.tileset_loader = tileset_loader
        self.enabled: bool = True

    def update(self, scene: Optional[Scene], delta_time: float) -> None:
        """Advance every Animator in the scene by one frame."""
        if not self.enabled or scene is None:
            return

        for animator in scene.find_components(Animator):
            if not animator.enabled:
                continue
            game_object = animator.game_object
            if game_object is None or not game_object.active_in_hierarchy:
                continue

            frame_changed = animator.advance(delta_time)
            needs_new_texture = frame_changed or animator.needs_reload()
            if needs_new_texture:
                self._apply_frame(animator)

    def _apply_frame(self, animator: Animator) -> None:
        sprite_renderer = animator.sprite_renderer
        if sprite_renderer is None or self.tileset_loader is None:
            return

        tileset: Optional[Tileset] = self.tileset_loader.load(
            animator.sheet_path, animator.frame_width, animator.frame_height
        )
        animator.mark_loaded()
        if tileset is None:
            return

        tile = tileset.get_tile(animator.current_frame)
        if tile is None:
            return

        # Same slot a static sprite_path resolution writes to -- animation
        # is indistinguishable from "a sprite whose texture happens to
        # change" as far as RenderSystem and SpriteRenderer are concerned.
        sprite_renderer.mark_loaded(tile.texture)

    def __repr__(self) -> str:
        return f"<AnimationSystem enabled={self.enabled}>"
