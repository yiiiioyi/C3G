from c3g.experiments.f4_a1a_validation import _coordinate_step_rows


def test_bundle_path_coordinates_reconstruct_global_step_rows():
    bundle = [{"environment_timestep": 1, "raw_lift_evidence": False}]
    expected = [{
        "environment_timestep": 1,
        "raw_lift_evidence": False,
        "source_row": 4,
        "repeat_index": 2,
    }]
    assert _coordinate_step_rows(bundle, 4, 2) == expected
    assert bundle == [{"environment_timestep": 1, "raw_lift_evidence": False}]
