from c3g.experiments.f4_a0_zero_opportunity import _episodes, _max_run


def test_contact_episode_and_duration_helpers() -> None:
    values = [False, True, True, False, True, True, True, False]
    assert _episodes(values) == 2
    assert _max_run(values) == 3
