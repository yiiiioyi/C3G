import numpy as np

from c3g.experiments.f4_task5_matched_protocol import CONTROLS, unit_vectors


def test_exact_control_inventory_and_budget():
    assert CONTROLS == (
        "CONTROL_TIME_MATCHED_HOLD",
        "CONTROL_MAGNITUDE_MATCHED_BLIND",
        "CONTROL_WORLD_FRAME_REPLAY",
        "CONTROL_GEOMETRY_ONLY",
    )
    assert 5 * len(CONTROLS) * 3 == 60


def test_blind_unit_directions_are_seed_deterministic():
    first = unit_vectors(np.random.Generator(np.random.PCG64(20260718)), 15)
    second = unit_vectors(np.random.Generator(np.random.PCG64(20260718)), 15)
    assert all(np.array_equal(a, b) for a, b in zip(first, second))
    assert all(abs(np.linalg.norm(value) - 1.0) < 1e-12 for value in first)


def test_blind_direction_does_not_require_object_state():
    generator = np.random.Generator(np.random.PCG64(7))
    translations = unit_vectors(generator, 3)
    rotations = unit_vectors(generator, 3)
    actions = np.asarray([
        np.r_[translations[index] * magnitude, rotations[index] * (magnitude / 2), -1.0]
        for index, magnitude in enumerate((0.1, 0.2, 0.3))
    ])
    assert np.allclose(np.linalg.norm(actions[:, :3], axis=1), [0.1, 0.2, 0.3])
    assert np.allclose(np.linalg.norm(actions[:, 3:6], axis=1), [0.05, 0.1, 0.15])
    assert np.all(actions[:, 6] == -1.0)
