"""Fixed-timestep game loop with variable-rate rendering.

Uses the standard "accumulator" pattern (as popularized by Glenn Fiedler's
"Fix Your Timestep!"): physics/logic (`fixed_update`) always advances in
constant `fixed_delta_time` increments regardless of actual frame rate,
while `update` and `render` run once per real frame. This keeps physics
deterministic (approved: fixed 60Hz) while allowing rendering to run at
whatever rate the display/hardware supports (approved: variable FPS).
"""

from __future__ import annotations

import time as _wall_clock
from typing import Callable, Optional

from engine.core.time import Time

# Frame time is clamped to this value to avoid the "spiral of death":
# if a single frame takes too long (e.g. the process was paused by the
# OS, or a breakpoint was hit), we do NOT try to catch up by running an
# unbounded number of fixed_update steps in one frame.
MAX_FRAME_TIME_SECONDS: float = 0.25


class GameLoop:
    """Drives the Application's per-frame update/render cycle.

    Args:
        time: The shared `Time` instance to update each frame.
        update: Called once per real frame with `delta_time` seconds.
            Intended for variable-rate gameplay logic and animation.
        fixed_update: Called zero or more times per real frame, each time
            with exactly `time.fixed_delta_time` seconds. Intended for
            physics and anything that must be deterministic.
        render: Called once per real frame, after `update` and all
            `fixed_update` calls. Takes no arguments; rendering systems
            read current state (e.g. `Transform` values) themselves.
        target_fps: If set, the loop sleeps to avoid exceeding this rate.
            `None` means render as fast as possible (e.g. vsync-limited).
    """

    def __init__(
        self,
        time: Time,
        update: Optional[Callable[[float], None]] = None,
        fixed_update: Optional[Callable[[float], None]] = None,
        render: Optional[Callable[[], None]] = None,
        target_fps: Optional[int] = 60,
    ) -> None:
        self.time = time
        self.update = update
        self.fixed_update = fixed_update
        self.render = render
        self.target_fps = target_fps
        self._running = False

    def run(self, should_continue: Callable[[], bool]) -> None:
        """Run the loop until `should_continue()` returns False.

        Args:
            should_continue: Polled once per frame (e.g. checks for a
                window-close event). The loop exits cleanly when it
                returns False; it does not raise to signal shutdown.
        """
        self._running = True
        accumulator = 0.0
        last_frame_start = _wall_clock.perf_counter()

        min_frame_seconds = (1.0 / self.target_fps) if self.target_fps else 0.0

        while self._running and should_continue():
            frame_start = _wall_clock.perf_counter()
            raw_frame_time = frame_start - last_frame_start
            last_frame_start = frame_start

            frame_time = min(raw_frame_time, MAX_FRAME_TIME_SECONDS)
            scaled_frame_time = frame_time * self.time.time_scale

            self.time.delta_time = scaled_frame_time
            self.time.elapsed_time += scaled_frame_time
            self.time.frame_count += 1

            accumulator += scaled_frame_time
            while accumulator >= self.time.fixed_delta_time:
                if self.fixed_update is not None:
                    self.fixed_update(self.time.fixed_delta_time)
                self.time.fixed_elapsed_time += self.time.fixed_delta_time
                self.time.fixed_frame_count += 1
                accumulator -= self.time.fixed_delta_time

            if self.update is not None:
                self.update(self.time.delta_time)

            if self.render is not None:
                self.render()

            if min_frame_seconds > 0.0:
                elapsed = _wall_clock.perf_counter() - frame_start
                remaining = min_frame_seconds - elapsed
                if remaining > 0:
                    _wall_clock.sleep(remaining)

    def stop(self) -> None:
        """Signal the loop to exit after the current frame finishes."""
        self._running = False
