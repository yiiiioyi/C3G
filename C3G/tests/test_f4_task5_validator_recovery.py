import numpy as np

from scripts.validate_f4_task5_generator import float32_execution_tolerance


def test_float32_execution_envelope_covers_quantized_bounded_vector():
    maximum = 0.013227248256911872
    scale = 0.05
    direction = np.asarray([0.4123456789, -0.523456789, 0.7456789123], dtype=np.float64)
    direction /= np.linalg.norm(direction)
    bounded = direction * maximum
    executed_action = np.asarray(bounded / scale, dtype=np.float32).astype(np.float64)
    reconstructed = np.linalg.norm(executed_action * scale)
    assert reconstructed <= maximum + float32_execution_tolerance(scale)


def test_tolerance_is_quantization_only_not_scientific_margin():
    assert 0 < float32_execution_tolerance(0.05) < 2e-8
    assert 0 < float32_execution_tolerance(0.5) < 2e-7
