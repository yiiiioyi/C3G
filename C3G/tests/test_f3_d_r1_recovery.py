from c3g.experiments.f3_d_r1_recovery import _coordinates


def test_resume_suffix_is_exact() -> None:
    coordinates = _coordinates()
    assert len(coordinates) == 96
    assert coordinates[44] == (2, 6, 2)
    assert coordinates[45] == (2, 7, 0)
    assert coordinates[-1] == (5, 7, 2)
    assert len(coordinates[45:]) == 51
