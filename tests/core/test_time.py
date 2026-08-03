from engine.core.time import Time, DEFAULT_FIXED_TIMESTEP


def test_default_values() -> None:
    t = Time()
    assert t.delta_time == 0.0
    assert t.fixed_delta_time == DEFAULT_FIXED_TIMESTEP
    assert t.time_scale == 1.0
    assert t.elapsed_time == 0.0
    assert t.frame_count == 0


def test_reset_clears_accumulated_state_but_not_config() -> None:
    t = Time(time_scale=2.0, fixed_delta_time=1.0 / 30.0)
    t.elapsed_time = 12.5
    t.frame_count = 100
    t.fixed_elapsed_time = 10.0
    t.fixed_frame_count = 300

    t.reset()

    assert t.elapsed_time == 0.0
    assert t.frame_count == 0
    assert t.fixed_elapsed_time == 0.0
    assert t.fixed_frame_count == 0
    # config values must survive reset
    assert t.time_scale == 2.0
    assert t.fixed_delta_time == 1.0 / 30.0
