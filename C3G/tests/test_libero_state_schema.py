from pathlib import Path

import numpy as np
import pytest

from c3g.sim.libero import LiberoAdapterConfig
from c3g.sim.libero_state import (
    LIBERO_SNAPSHOT_SCHEMA,
    REQUIRED_SECTIONS,
    LiberoStateError,
    _assign_exact_array,
    _assign_numeric,
    closure_hash,
    validate_closure_payload,
)


def _complete_payload():
    return {
        f"{section}/fixture": np.asarray(index, dtype=np.int64)
        for index, section in enumerate(REQUIRED_SECTIONS)
    }


def test_complete_schema_has_all_required_closure_sections():
    payload = _complete_payload()
    counts = validate_closure_payload(payload)
    assert LIBERO_SNAPSHOT_SCHEMA == "c3g_libero_replay_snapshot_v1"
    assert set(counts) == set(REQUIRED_SECTIONS)
    assert all(count == 1 for count in counts.values())


def test_missing_closure_section_is_blocked():
    payload = _complete_payload()
    del payload["observable/fixture"]
    with pytest.raises(LiberoStateError, match="observable"):
        validate_closure_payload(payload)


def test_closure_hash_is_order_invariant_and_value_sensitive():
    payload = _complete_payload()
    reversed_payload = dict(reversed(tuple(payload.items())))
    assert closure_hash(payload) == closure_hash(reversed_payload)
    changed = dict(payload)
    changed["sim/fixture"] = np.asarray(99, dtype=np.int64)
    assert closure_hash(changed) != closure_hash(payload)


def test_nonfinite_or_nonnumeric_closure_is_rejected():
    payload = _complete_payload()
    payload["sim/fixture"] = np.asarray(np.nan)
    with pytest.raises(LiberoStateError, match="non-finite"):
        validate_closure_payload(payload)
    payload = _complete_payload()
    payload["task/fixture"] = np.asarray("not numeric")
    with pytest.raises(LiberoStateError, match="not numeric"):
        validate_closure_payload(payload)


def test_real_adapter_config_freezes_relative_control_and_renderer():
    config = LiberoAdapterConfig("libero_spatial", 0, 0, 7)
    assert config.renderer_offsamples == 0
    assert config.control_mode == "relative"
    with pytest.raises(ValueError, match="offsamples"):
        LiberoAdapterConfig("libero_spatial", 0, 0, 7, renderer_offsamples=1)
    with pytest.raises(ValueError, match="relative"):
        LiberoAdapterConfig("libero_spatial", 0, 0, 7, control_mode="absolute")


def test_assign_numeric_preserves_scalar_target_semantics():
    class Target:
        control_dim = 6
        use_delta = True

    target = Target()
    _assign_numeric(target, "control_dim", np.asarray([6], dtype=np.int64))
    _assign_numeric(target, "use_delta", np.asarray([True], dtype=np.bool_))
    assert target.control_dim == 6
    assert type(target.control_dim) is int
    assert target.use_delta is True
    with pytest.raises(LiberoStateError, match="scalar mismatch"):
        _assign_numeric(target, "control_dim", np.asarray([6, 7], dtype=np.int64))


def test_assign_numeric_keeps_array_shape_strict():
    class Target:
        values = np.zeros(1, dtype=np.float64)

    target = Target()
    _assign_numeric(target, "values", np.asarray([2.0]))
    assert np.array_equal(target.values, np.asarray([2.0]))
    with pytest.raises(LiberoStateError, match="shape mismatch"):
        _assign_numeric(target, "values", np.asarray(2.0))


def test_controller_cache_replay_is_the_final_restore_assignment():
    source = Path("c3g/sim/libero_state.py").read_text()
    rng_restore = source.index('if "rng/local_kind" in payload:')
    final_controller_comment = source.index(
        "Make the frozen controller payload the final restore assignment."
    )
    final_controller_assignment = source.index(
        "_assign_exact_array(robot.controller",
        final_controller_comment,
    )
    assert rng_restore < final_controller_comment < final_controller_assignment
    assert "_assign_exact_array(robot.controller" not in source[:final_controller_comment]
    assert "env._update_observables" not in source[final_controller_assignment:]


def test_exact_array_restore_rebinds_and_breaks_controller_alias():
    class Controller:
        pass

    controller = Controller()
    shared = np.asarray([1.0, 2.0], dtype=np.float64)
    controller.ee_pos = shared
    controller.initial_ee_pos = shared

    _assign_exact_array(
        controller,
        "ee_pos",
        np.asarray([3.0, 4.0], dtype=np.float64),
    )
    _assign_exact_array(
        controller,
        "initial_ee_pos",
        np.asarray([5.0, 6.0], dtype=np.float64),
    )

    assert np.array_equal(controller.ee_pos, np.asarray([3.0, 4.0]))
    assert np.array_equal(controller.initial_ee_pos, np.asarray([5.0, 6.0]))
    assert controller.ee_pos is not controller.initial_ee_pos
    assert not np.shares_memory(controller.ee_pos, controller.initial_ee_pos)
