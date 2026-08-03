"""Time tracking service for AI Pie Engine.

`Time` is a small, mutable data holder updated once per frame by `GameLoop`.
It is passed by reference into `update`/`fixed_update` calls so every
Component sees a single, consistent source of truth for timing values.

Design note: `Time` intentionally does NOT drive itself (no internal clock
thread). `GameLoop` owns the wall-clock reads and writes into `Time` each
frame. This keeps `Time` trivially unit-testable (you can set values
directly) and keeps "what advances time" in exactly one place.
"""

from __future__ import annotations

from dataclasses import dataclass

DEFAULT_FIXED_TIMESTEP: float = 1.0 / 60.0


@dataclass
class Time:
    """Holds frame timing information for the current running Application.

    Attributes:
        delta_time: Seconds elapsed since the previous frame, scaled by
            `time_scale`. Used for variable-rate systems (rendering,
            animation, non-physics gameplay code).
        fixed_delta_time: The fixed physics/logic timestep in seconds.
            Constant during a run (default 1/60s per approved settings).
        time_scale: Global time multiplier. 1.0 = normal speed, 0.0 = paused,
            2.0 = double speed, etc. Applied to `delta_time` accumulation.
        elapsed_time: Total seconds elapsed since the Application started,
            accumulated from `delta_time` (so it respects `time_scale`).
        fixed_elapsed_time: Total seconds advanced via fixed timestep steps.
        frame_count: Number of variable-rate frames processed so far.
        fixed_frame_count: Number of fixed-timestep steps processed so far.
    """

    delta_time: float = 0.0
    fixed_delta_time: float = DEFAULT_FIXED_TIMESTEP
    time_scale: float = 1.0
    elapsed_time: float = 0.0
    fixed_elapsed_time: float = 0.0
    frame_count: int = 0
    fixed_frame_count: int = 0

    def reset(self) -> None:
        """Reset all accumulated timing values to their defaults.

        Does not reset `fixed_delta_time` or `time_scale`, since those are
        configuration rather than accumulated state.
        """
        self.delta_time = 0.0
        self.elapsed_time = 0.0
        self.fixed_elapsed_time = 0.0
        self.frame_count = 0
        self.fixed_frame_count = 0
