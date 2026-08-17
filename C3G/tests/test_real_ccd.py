import json
from pathlib import Path

import numpy as np
import pytest

from c3g.data.real_ccd import (
    RealCCDError,
    compare_closed_loop_repeats,
    compare_repeat_rows,
    decode_stable_array_mapping,
    normalize_legacy_fresh_snapshot_scalars,
    PASS_STATUS_V3,
    REAL_CCD_SCHEMA_V3,
    is_f0_t3_pass_status,
    validate_f0_t3_config,
)
from c3g.data.real_fresh_lineage import stable_snapshot_bytes
from c3g.sim.libero_state import LIBERO_SNAPSHOT_SCHEMA, LiberoStateClosure


def test_stored_snapshot_mapping_round_trip_and_closure_rebuild():
    payload = {
        "sim/flattened_state": np.arange(3, dtype=np.float64),
        "model/body_pos": np.zeros((1, 3), dtype=np.float64),
        "controller/0/goal": np.zeros(1),
        "robot/0/torques": np.zeros(1),
        "wrapper/timestep": np.asarray(0, dtype=np.int64),
        "observable/x/_sampled": np.asarray(1, dtype=np.int64),
        "task/success": np.asarray(0, dtype=np.int64),
        "rng/environment_seed": np.asarray(1, dtype=np.int64),
        "renderer/offsamples": np.asarray(0, dtype=np.int64),
    }
    decoded = decode_stable_array_mapping(stable_snapshot_bytes(payload))
    closure = LiberoStateClosure.from_payload(decoded)
    assert closure.state_hash == LiberoStateClosure.from_payload(decoded).state_hash
    assert closure.section_counts["sim"] == 1
    assert LIBERO_SNAPSHOT_SCHEMA == "c3g_libero_replay_snapshot_v1"


def test_legacy_fresh_snapshot_scalar_normalization_is_copy_only():
    payload = {
        "controller/0/control_dim": np.asarray([6], dtype=np.int64),
        "controller/0/goal": np.arange(3, dtype=np.float64),
        "wrapper/timestep": np.asarray([10], dtype=np.int64),
    }
    normalized, changed = normalize_legacy_fresh_snapshot_scalars(payload)
    assert changed == ("controller/0/control_dim", "wrapper/timestep")
    assert normalized["controller/0/control_dim"].shape == ()
    assert normalized["wrapper/timestep"].shape == ()
    assert normalized["controller/0/goal"].shape == (3,)
    assert payload["controller/0/control_dim"].shape == (1,)


def _candidate_rows():
    base = {
        "initial_state_hash": "a",
        "initial_observation_hash": "b",
        "initial_observation_tree_hash": "c",
        "final_state_hash": "d",
        "final_observation_hash": "e",
        "final_observation_tree_hash": "f",
        "environment_action_hash": "g",
        "executed_prefix_hash": "h",
        "steps_executed": 20,
        "terminal_success": False,
        "terminated": False,
        "progress_before": 0.0,
        "progress_after": 0.0,
        "failure_signals_before": {"contact": False},
        "failure_signals_after": {"contact": True},
    }
    return [dict(base, repeat_index=index) for index in range(3)]


def test_candidate_repeat_comparison_is_fail_closed():
    rows = _candidate_rows()
    assert compare_repeat_rows(rows)["all_exact"] is True
    rows[2]["final_state_hash"] = "changed"
    result = compare_repeat_rows(rows)
    assert result["all_exact"] is False
    assert result["exact_fields"]["final_state_hash"] is False
    with pytest.raises(RealCCDError, match="exactly three"):
        compare_repeat_rows(rows[:2])


def test_closed_loop_comparison_requires_action_and_step_identity():
    base = {
        "terminal_success": False,
        "termination_reason": "max_steps",
        "step_count": 400,
        "decision_count": 20,
        "action_sequence_hash": "a",
        "final_state_hash": "b",
        "final_observation_hash": "c",
        "failure_signals": {"collision": False},
    }
    rows = [dict(base, repeat_index=index) for index in range(3)]
    assert compare_closed_loop_repeats(rows)["all_exact"] is True
    rows[1]["action_sequence_hash"] = "different"
    assert compare_closed_loop_repeats(rows)["all_exact"] is False


def test_registered_f0_t3_config_is_fixed():
    root = Path(__file__).resolve().parents[1]
    config = json.loads(
        (root / "configs/f0_t3_real_ccd_closed_loop.json").read_text(encoding="utf-8")
    )
    validate_f0_t3_config(config)
    changed = dict(config, execution_prefix=10)
    with pytest.raises(RealCCDError, match="frozen config mismatch"):
        validate_f0_t3_config(changed)


def test_registered_f0_t3_v3_config_is_isolated_from_v2():
    root = Path(__file__).resolve().parents[1]
    config = json.loads(
        (root / "configs/f0_t3_real_ccd_closed_loop_v3.json").read_text(encoding="utf-8")
    )
    validate_f0_t3_config(config)
    assert config["required_policy_protocol_version"] == "c3g_frozen_policy_v3"
    assert config["fresh_lineage_dir"].endswith("_v3")
    assert config["output_dir"].endswith("_v3")
    assert config["required_lineage_id"] not in config["forbidden_lineage_ids"]
    assert config["allow_legacy_cache"] is False
    assert is_f0_t3_pass_status(PASS_STATUS_V3)
    assert REAL_CCD_SCHEMA_V3.endswith("_v3")

    mixed = dict(config, fresh_lineage_dir="outputs/real_fresh_lineage_smoke_v2")
    with pytest.raises(RealCCDError, match="v3 frozen config mismatch"):
        validate_f0_t3_config(mixed)

    reused = dict(config, forbidden_lineage_ids=[config["required_lineage_id"]])
    with pytest.raises(RealCCDError, match="also marked forbidden"):
        validate_f0_t3_config(reused)
