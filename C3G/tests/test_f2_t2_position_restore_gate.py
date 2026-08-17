import json
from pathlib import Path

import numpy as np

from c3g.experiments.position_restore_gate import (
    FAIL,
    NORMALIZATION_ID,
    PASS,
    array_identity_hash,
    build_frozen_actions,
    closure_mismatch_fields,
    compare_repeat_rows,
    executed_action_hash,
)


ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs/f2_t2_position_restore_gate.json"


def _config():
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def test_frozen_config_has_exact_bounds_identities_and_action_hashes():
    config = _config()
    assert (config["suite"], config["task_id"]) == ("libero_spatial_swap", 0)
    assert (config["parents"], config["actions_per_parent"], config["repeats"]) == (
        2,
        2,
        3,
    )
    assert config["execution_prefix"] == 5
    assert config["closure_schema"] == "c3g_libero_replay_snapshot_v1"
    assert config["expected_closure_field_count"] == 203
    assert len(config["parent_selection"]) == 2
    assert len({row["init_state_row_sha256"] for row in config["parent_selection"]}) == 2
    actions = build_frozen_actions(config)
    assert len(actions) == 2
    assert all(action.shape == (10, 7) for action in actions)
    assert all(action.normalization_id == NORMALIZATION_ID for action in actions)
    assert [executed_action_hash(action, 5) for action in actions] == [
        row["executed_prefix_sha256"] for row in config["deterministic_safe_actions"]
    ]


def test_array_identity_hash_binds_dtype_shape_and_values():
    value = np.asarray([1, 2], dtype=np.float64)
    assert array_identity_hash(value) == array_identity_hash(value.copy())
    assert array_identity_hash(value) != array_identity_hash(value.astype(np.float32))
    assert array_identity_hash(value) != array_identity_hash(value.reshape(1, 2))


def test_closure_mismatch_inventory_is_complete_and_deterministic():
    expected = {
        "same": np.asarray([1.0]),
        "value": np.asarray([1.0, 2.0]),
        "shape": np.asarray([1, 2]),
        "dtype": np.asarray([1], dtype=np.int64),
        "missing": np.asarray([1]),
    }
    actual = {
        "same": np.asarray([1.0]),
        "value": np.asarray([1.0, 3.0]),
        "shape": np.asarray([[1, 2]]),
        "dtype": np.asarray([1], dtype=np.int32),
        "unexpected": np.asarray([1]),
    }
    rows = closure_mismatch_fields(expected, actual)
    assert [(row["field"], row["kind"]) for row in rows] == [
        ("dtype", "dtype_mismatch"),
        ("missing", "missing_field"),
        ("shape", "shape_mismatch"),
        ("unexpected", "unexpected_field"),
        ("value", "value_mismatch"),
    ]
    assert rows[-1]["differing_elements"] == 1
    assert rows[-1]["max_abs_difference"] == 1.0


def test_repeat_comparison_requires_every_registered_exact_identity():
    base = {
        "initial_closure_hash": "snapshot",
        "initial_observation_hash": "observation",
        "snapshot_closure_hash": "snapshot",
        "post_restore_closure_hash": "snapshot",
        "post_restore_observation_hash": "observation",
        "executed_action_hash": "action",
        "final_closure_hash": "final",
        "final_observation_hash": "final-observation",
        "progress": 0.0,
        "terminal_success": False,
        "failure_signals": {"collision": False},
        "task_definition_identity_sha256": "task",
        "position_init_state_identity_sha256": "init",
        "steps_executed": 5,
    }
    rows = [{**base, "repeat_index": index} for index in range(3)]
    checks = compare_repeat_rows(
        rows,
        snapshot_closure_hash="snapshot",
        snapshot_observation_hash="observation",
        expected_action_hash="action",
        expected_task_definition_sha256="task",
        expected_init_state_sha256="init",
        execution_prefix=5,
    )
    assert checks["all_exact"] is True
    rows[2]["final_observation_hash"] = "different"
    assert (
        compare_repeat_rows(
            rows,
            snapshot_closure_hash="snapshot",
            snapshot_observation_hash="observation",
            expected_action_hash="action",
            expected_task_definition_sha256="task",
            expected_init_state_sha256="init",
            execution_prefix=5,
        )["all_exact"]
        is False
    )


def test_f2_t2_registered_statuses_are_exact():
    from scripts.run_f2_t2_position_restore_gate import ALLOWED, BLOCKED

    assert PASS == "POSITION_TASK_CANONICAL_RESTORE_PASS"
    assert FAIL == "TASK_TRANSPLANT_INCOMPATIBLE"
    assert BLOCKED == "PIPELINE_BLOCKED"
    assert ALLOWED == {PASS, FAIL, BLOCKED}
