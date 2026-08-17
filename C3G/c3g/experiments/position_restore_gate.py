"""Frozen helpers for the F2-T2 canonical Position exact-restore gate."""

from __future__ import annotations

import hashlib
from typing import Any, Mapping, Sequence

import numpy as np

from c3g.types import ActionChunk


PASS = "POSITION_TASK_CANONICAL_RESTORE_PASS"
FAIL = "TASK_TRANSPLANT_INCOMPATIBLE"
NORMALIZATION_ID = "c3g-f2-t2-deterministic-safe-v1"


def array_identity_hash(value: Any) -> str:
    array = np.ascontiguousarray(np.asarray(value))
    digest = hashlib.sha256()
    digest.update(array.dtype.str.encode("ascii"))
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def executed_action_hash(action: ActionChunk, execution_prefix: int) -> str:
    values = np.ascontiguousarray(
        action.values[: int(execution_prefix)], dtype=np.float64
    )
    digest = hashlib.sha256()
    digest.update(action.action_space.encode("utf-8"))
    digest.update(action.normalization_id.encode("utf-8"))
    digest.update(str(values.shape).encode("ascii"))
    digest.update(values.tobytes())
    return digest.hexdigest()


def build_frozen_actions(config: Mapping[str, Any]) -> tuple[ActionChunk, ...]:
    horizon = int(config["action_horizon"])
    actions = []
    for definition in config["deterministic_safe_actions"]:
        values = np.zeros((horizon, 7), dtype=np.float64)
        values[:, 6] = float(definition["gripper"])
        translation = np.asarray(definition["translation"], dtype=np.float64)
        rotation = np.asarray(definition["rotation"], dtype=np.float64)
        if translation.shape != (3,) or rotation.shape != (3,):
            raise ValueError("frozen action translation/rotation must be 3D")
        values[:, :3] = translation
        values[:, 3:6] = rotation
        action = ActionChunk(
            values,
            horizon,
            7,
            "eef_delta",
            str(config["action_normalization_id"]),
        )
        observed = executed_action_hash(action, int(config["execution_prefix"]))
        if observed != definition["executed_prefix_sha256"]:
            raise ValueError(f"frozen action hash drift: {definition['name']}")
        actions.append(action)
    if len(actions) != 2:
        raise ValueError("F2-T2 requires exactly two deterministic safe actions")
    return tuple(actions)


def closure_mismatch_fields(
    expected: Mapping[str, np.ndarray], actual: Mapping[str, np.ndarray]
) -> list[dict[str, Any]]:
    """Return a complete, deterministic field-level exact mismatch inventory."""

    rows: list[dict[str, Any]] = []
    for field in sorted(set(expected) | set(actual)):
        if field not in expected:
            rows.append({"field": field, "kind": "unexpected_field"})
            continue
        if field not in actual:
            rows.append({"field": field, "kind": "missing_field"})
            continue
        left = np.asarray(expected[field])
        right = np.asarray(actual[field])
        if left.dtype != right.dtype:
            rows.append(
                {
                    "field": field,
                    "kind": "dtype_mismatch",
                    "expected": left.dtype.str,
                    "actual": right.dtype.str,
                }
            )
            continue
        if left.shape != right.shape:
            rows.append(
                {
                    "field": field,
                    "kind": "shape_mismatch",
                    "expected": list(left.shape),
                    "actual": list(right.shape),
                }
            )
            continue
        if not np.array_equal(left, right):
            difference = np.abs(left.astype(np.float64) - right.astype(np.float64))
            rows.append(
                {
                    "field": field,
                    "kind": "value_mismatch",
                    "expected_sha256": array_identity_hash(left),
                    "actual_sha256": array_identity_hash(right),
                    "differing_elements": int(np.count_nonzero(left != right)),
                    "max_abs_difference": float(np.max(difference)) if difference.size else 0.0,
                }
            )
    return rows


def compare_repeat_rows(
    rows: Sequence[Mapping[str, Any]],
    *,
    snapshot_closure_hash: str,
    snapshot_observation_hash: str,
    expected_action_hash: str,
    expected_task_definition_sha256: str,
    expected_init_state_sha256: str,
    execution_prefix: int,
) -> dict[str, bool]:
    if not rows:
        return {"all_exact": False}
    reference = rows[0]
    checks = {
        "initial_closure_exact": all(
            row["initial_closure_hash"] == snapshot_closure_hash for row in rows
        ),
        "initial_observation_exact": all(
            row["initial_observation_hash"] == snapshot_observation_hash for row in rows
        ),
        "snapshot_closure_exact": all(
            row["snapshot_closure_hash"] == snapshot_closure_hash for row in rows
        ),
        "post_restore_closure_exact": all(
            row["post_restore_closure_hash"] == snapshot_closure_hash for row in rows
        ),
        "post_restore_observation_exact": all(
            row["post_restore_observation_hash"] == snapshot_observation_hash
            for row in rows
        ),
        "executed_action_exact": all(
            row["executed_action_hash"] == expected_action_hash for row in rows
        ),
        "final_closure_exact": len({row["final_closure_hash"] for row in rows}) == 1,
        "final_observation_exact": len(
            {row["final_observation_hash"] for row in rows}
        )
        == 1,
        "progress_exact": len({float(row["progress"]) for row in rows}) == 1,
        "terminal_success_exact": len(
            {bool(row["terminal_success"]) for row in rows}
        )
        == 1,
        "failure_signals_exact": all(
            row["failure_signals"] == reference["failure_signals"] for row in rows
        ),
        "task_definition_identity_exact": all(
            row["task_definition_identity_sha256"]
            == expected_task_definition_sha256
            for row in rows
        ),
        "position_init_state_identity_exact": all(
            row["position_init_state_identity_sha256"]
            == expected_init_state_sha256
            for row in rows
        ),
        "execution_prefix_exact": all(
            int(row["steps_executed"]) == int(execution_prefix) for row in rows
        ),
    }
    checks["all_exact"] = all(checks.values())
    return checks
