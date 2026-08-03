from engine.components.animator import Animator


def test_defaults() -> None:
    animator = Animator()
    assert animator.frame_count == 1
    assert animator.playing is True
    assert animator.current_frame == 0


def test_frame_count_clamped_to_at_least_one() -> None:
    animator = Animator(frame_count=0)
    assert animator.frame_count == 1


def test_single_frame_never_advances() -> None:
    animator = Animator(frame_count=1, fps=10)
    changed = animator.advance(10.0)
    assert changed is False
    assert animator.current_frame == 0


def test_advances_at_correct_rate() -> None:
    animator = Animator(frame_count=4, fps=10, loop=True)
    for _ in range(5):  # 5/60s is comfortably under one frame duration (0.1s)
        animator.advance(1 / 60)
    assert animator.current_frame == 0

    for _ in range(2):  # now comfortably past the 0.1s boundary
        animator.advance(1 / 60)
    assert animator.current_frame == 1


def test_loops_back_to_zero() -> None:
    animator = Animator(frame_count=3, fps=10, loop=True)
    for _ in range(60):  # 1 full second = 10 frame-steps = loops 3.33 times
        animator.advance(1 / 60)
    assert 0 <= animator.current_frame < 3


def test_non_looping_holds_on_last_frame() -> None:
    animator = Animator(frame_count=3, fps=10, loop=False)
    for _ in range(120):  # far more than enough to finish
        animator.advance(1 / 60)
    assert animator.current_frame == 2
    assert animator.playing is False


def test_paused_does_not_advance() -> None:
    animator = Animator(frame_count=4, fps=10, loop=True)
    animator.playing = False
    for _ in range(60):
        animator.advance(1 / 60)
    assert animator.current_frame == 0


def test_play_resets_to_start() -> None:
    animator = Animator(frame_count=4, fps=10, loop=True)
    for _ in range(32):  # comfortably past a frame boundary, not exactly on one
        animator.advance(1 / 60)
    assert animator.current_frame != 0

    animator.play()
    assert animator.current_frame == 0
    assert animator.playing is True


def test_stop_pauses_without_resetting() -> None:
    animator = Animator(frame_count=4, fps=10, loop=True)
    for _ in range(30):
        animator.advance(1 / 60)
    frame_when_stopped = animator.current_frame

    animator.stop()
    assert animator.playing is False
    for _ in range(30):
        animator.advance(1 / 60)
    assert animator.current_frame == frame_when_stopped


def test_needs_reload_tracks_sheet_identity() -> None:
    animator = Animator(sheet_path="walk.png", frame_width=32, frame_height=32)
    assert animator.needs_reload() is True
    animator.mark_loaded()
    assert animator.needs_reload() is False

    animator.frame_width = 64
    assert animator.needs_reload() is True


def test_zero_fps_does_not_crash() -> None:
    animator = Animator(frame_count=3, fps=0, loop=True)
    animator.advance(1.0)  # must not raise (division guard)
    assert animator.current_frame == 0


def test_serialization_round_trip() -> None:
    animator = Animator(sheet_path="a.png", frame_width=16, frame_height=16, frame_count=6, fps=8, loop=False)
    data = animator.to_dict()
    restored = Animator()
    restored.apply_dict(data)
    assert restored.sheet_path == "a.png"
    assert restored.frame_count == 6
    assert restored.fps == 8
    assert restored.loop is False
