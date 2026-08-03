from typing import Iterator

import engine.core.game_loop as game_loop_module
from engine.core.game_loop import GameLoop
from engine.core.time import Time


def _fake_clock(values: Iterator[float]):
    """Returns a callable usable as a perf_counter() replacement."""
    def _next() -> float:
        return next(values)
    return _next


def test_fixed_update_runs_at_constant_rate(monkeypatch) -> None:
    # Simulate 3 frames of exactly 1/60s each (one perf_counter() read per
    # frame inside the loop body, plus one initial read before the loop).
    frame_times = iter([0.0, 1 / 60, 2 / 60, 3 / 60])
    monkeypatch.setattr(game_loop_module._wall_clock, "perf_counter", _fake_clock(frame_times))
    monkeypatch.setattr(game_loop_module._wall_clock, "sleep", lambda seconds: None)

    t = Time(fixed_delta_time=1 / 60)
    fixed_calls = []
    loop = GameLoop(time=t, fixed_update=lambda dt: fixed_calls.append(dt), target_fps=None)

    frames_run = {"count": 0}

    def should_continue() -> bool:
        frames_run["count"] += 1
        return frames_run["count"] <= 3

    loop.run(should_continue)

    # Each frame advances exactly one fixed_delta_time worth of physics.
    assert len(fixed_calls) == 3
    assert all(abs(dt - 1 / 60) < 1e-9 for dt in fixed_calls)


def test_update_and_render_called_once_per_frame(monkeypatch) -> None:
    frame_times = iter([0.0, 0.016, 0.032])
    monkeypatch.setattr(game_loop_module._wall_clock, "perf_counter", _fake_clock(frame_times))
    monkeypatch.setattr(game_loop_module._wall_clock, "sleep", lambda seconds: None)

    t = Time()
    update_calls = []
    render_calls = []
    loop = GameLoop(
        time=t,
        update=lambda dt: update_calls.append(dt),
        render=lambda: render_calls.append(True),
        target_fps=None,
    )

    frames_run = {"count": 0}

    def should_continue() -> bool:
        frames_run["count"] += 1
        return frames_run["count"] <= 2

    loop.run(should_continue)

    assert len(update_calls) == 2
    assert len(render_calls) == 2


def test_large_frame_time_is_clamped(monkeypatch) -> None:
    # A 5 second stall should NOT produce 300 fixed_update calls.
    frame_times = iter([0.0, 5.0])
    monkeypatch.setattr(game_loop_module._wall_clock, "perf_counter", _fake_clock(frame_times))
    monkeypatch.setattr(game_loop_module._wall_clock, "sleep", lambda seconds: None)

    t = Time(fixed_delta_time=1 / 60)
    fixed_calls = []
    loop = GameLoop(time=t, fixed_update=lambda dt: fixed_calls.append(dt), target_fps=None)

    frames_run = {"count": 0}

    def should_continue() -> bool:
        frames_run["count"] += 1
        return frames_run["count"] <= 1

    loop.run(should_continue)

    max_expected_steps = int(game_loop_module.MAX_FRAME_TIME_SECONDS / (1 / 60)) + 1
    assert len(fixed_calls) <= max_expected_steps


def test_stop_halts_loop(monkeypatch) -> None:
    frame_times = iter([0.0, 0.016, 0.032, 0.048, 0.064])
    monkeypatch.setattr(game_loop_module._wall_clock, "perf_counter", _fake_clock(frame_times))
    monkeypatch.setattr(game_loop_module._wall_clock, "sleep", lambda seconds: None)

    t = Time()
    loop = GameLoop(time=t, target_fps=None)

    call_count = {"n": 0}

    def should_continue() -> bool:
        call_count["n"] += 1
        if call_count["n"] == 2:
            loop.stop()
        return True

    loop.run(should_continue)

    assert call_count["n"] == 2
