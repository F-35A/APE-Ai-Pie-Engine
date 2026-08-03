"""Animator component: plays a sprite-sheet animation onto a sibling
SpriteRenderer.

Scope note -- one clip per Animator, v1
------------------------------------------
A single strip of equal-sized frames, sliced from one image the same way
`Tileset` slices a tilemap sheet -- reusing that exact code path rather
than inventing a parallel one. No named multiple-clip state machine
("idle" -> "run" -> "jump") in this v1: swapping between different
animations is done by attaching a different Animator configuration (or by
a script changing `sheet_path`/`frame_count` at runtime, which triggers a
reload the same way changing a `SpriteRenderer.sprite_path` does). A
multi-clip Animator is a natural extension behind this same component,
not implemented here -- this is the "extremely minimal" base: enough to
make a character's legs move.
"""

from __future__ import annotations

from typing import Optional

from engine.components.component import Component
from engine.components.registry import component_registry
from engine.components.sprite_renderer import SpriteRenderer


@component_registry.register
class Animator(Component):
    """Advances through a sprite-sheet strip and pushes frames to SpriteRenderer.

    Attributes:
        sheet_path: Project-relative path to the animation strip image.
        frame_width / frame_height: Size of one frame, in source pixels.
        frame_count: How many sequential frames to play, starting from the
            top-left of the sheet, left-to-right then top-to-bottom (same
            order `Tileset` slices in).
        fps: Playback speed, frames per second.
        loop: Whether playback restarts after the last frame. If False,
            the animation holds on the final frame.
        playing: Whether the animation is currently advancing. A script
            can set this directly to pause/resume, or call `play`/`stop`.
    """

    serialized_fields = (
        "sheet_path", "frame_width", "frame_height", "frame_count", "fps", "loop", "playing",
    )

    def __init__(
        self,
        sheet_path: str = "",
        frame_width: int = 32,
        frame_height: int = 32,
        frame_count: int = 1,
        fps: float = 12.0,
        loop: bool = True,
    ) -> None:
        super().__init__()
        self.sheet_path: str = sheet_path
        self.frame_width: int = frame_width
        self.frame_height: int = frame_height
        self.frame_count: int = max(1, frame_count)
        self.fps: float = fps
        self.loop: bool = loop
        self.playing: bool = True

        #: Runtime playback state. Not serialized.
        self.elapsed_time: float = 0.0
        self.current_frame: int = 0

        #: Cache key so AnimationSystem only re-slices the sheet when the
        #: source actually changes, same pattern as SpriteRenderer/Tilemap.
        self._loaded_sheet_key: tuple = ()

    def play(self) -> None:
        """Start (or resume) playback from the beginning."""
        self.elapsed_time = 0.0
        self.current_frame = 0
        self.playing = True

    def stop(self) -> None:
        """Pause playback, holding on the current frame."""
        self.playing = False

    def needs_reload(self) -> bool:
        """Whether the sheet needs re-slicing (path or frame size changed)."""
        return self._loaded_sheet_key != (self.sheet_path, self.frame_width, self.frame_height)

    def mark_loaded(self) -> None:
        """Record that the current sheet configuration has been resolved."""
        self._loaded_sheet_key = (self.sheet_path, self.frame_width, self.frame_height)

    def advance(self, delta_time: float) -> bool:
        """Move playback forward. Returns True if the current frame changed.

        Pure time/frame-index bookkeeping, with no rendering or asset
        knowledge -- `AnimationSystem` owns turning `current_frame` into an
        actual texture, keeping this component testable without a renderer.
        """
        if not self.playing or self.frame_count <= 1:
            return False

        self.elapsed_time += delta_time
        frame_duration = 1.0 / self.fps if self.fps > 0 else float("inf")
        total_frames_elapsed = int(self.elapsed_time / frame_duration)

        if self.loop:
            new_frame = total_frames_elapsed % self.frame_count
        else:
            new_frame = min(total_frames_elapsed, self.frame_count - 1)
            if new_frame == self.frame_count - 1:
                self.playing = False  # holds on the last frame, per `loop=False`

        changed = new_frame != self.current_frame
        self.current_frame = new_frame
        return changed

    @property
    def sprite_renderer(self) -> Optional[SpriteRenderer]:
        """The sibling SpriteRenderer this Animator drives."""
        return self.get_component(SpriteRenderer)

    def __repr__(self) -> str:
        return f"<Animator frame={self.current_frame}/{self.frame_count} playing={self.playing}>"
