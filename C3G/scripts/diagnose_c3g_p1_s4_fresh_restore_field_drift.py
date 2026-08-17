#!/usr/bin/env python3
"""One-shot field-level diagnosis of the S4 fresh-runtime restore drift."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.experiments.c3g_p1_perturbation import contact_pairs
from c3g.experiments.c3g_p1_s3_parent import build_s3_adapter, load_snapshot
from c3g.sim.libero_state import LiberoStateClosure, restore_libero_state
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_s3_s6_execution_v1"
INVENTORY = OUT / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
BASE_PROTOCOL = ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"
AUTH = OUT / "P1_S4_FRESH_RESTORE_FIELD_DRIFT_DIAGNOSIS_AUTHORIZATION.json"
DETAIL = OUT / "P1_S4_FRESH_RESTORE_FIELD_DRIFT_ROWS.jsonl"
REPORT = OUT / "P1_S4_FRESH_RESTORE_FIELD_DRIFT_DIAGNOSIS.json"
PARENT_ID = "P1S3P-046"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_jsonl(path: Path, values: list[dict]) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        for value in values:
            handle.write(json.dumps(value, sort_keys=True) + "\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def byte_hash(value: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(value).tobytes()).hexdigest()


def compact_values(value: np.ndarray):
    array = np.asarray(value)
    if array.size <= 16:
        return array.tolist()
    return None


def semantic_contacts(adapter) -> list[list[str]]:
    return [
        list(value)
        for value in sorted(
            {
                tuple(sorted((str(pair["object_a"]), str(pair["object_b"]))))
                for pair in contact_pairs(adapter)
            }
        )
    ]


def main() -> int:
    if DETAIL.exists() or REPORT.exists():
        raise SystemExit("P1_S4_FIELD_DRIFT_DIAGNOSIS_NOT_FRESH")
    authorization = load(AUTH)
    if (
        authorization["status"]
        != "P1_S4_FRESH_RESTORE_FIELD_DRIFT_DIAGNOSIS_EXPLICITLY_AUTHORIZED"
        or authorization["authorized_executions"] != 1
        or authorization["parent_id"] != PARENT_ID
    ):
        raise SystemExit("P1_S4_FIELD_DRIFT_AUTHORITY_INVALID")
    inventory = {row["formal_parent_id"]: row for row in jsonl(INVENTORY)}
    item = inventory[PARENT_ID]
    protocol = load(BASE_PROTOCOL)
    snapshot = load_snapshot(
        ROOT / item["parent_closure_file"],
        item["parent_state_closure_sha256"],
    )
    adapter = build_s3_adapter(
        root=ROOT,
        base_protocol=protocol,
        synthetic_row=int(item["synthetic_row"]),
        reset_seed=int(item["reset_seed"]),
        snapshot=snapshot,
    )
    try:
        adapter._new_environment()
        bootstrap_rows = []
        for robot_index, robot in enumerate(adapter.env.robots):
            key = f"robot/{robot_index}/gripper_current_action"
            if key not in snapshot.closure.payload:
                continue
            current = np.asarray(robot.gripper.current_action)
            frozen = np.asarray(snapshot.closure.payload[key])
            bootstrap_rows.append(
                {
                    "field": key,
                    "runtime_shape_before": list(current.shape),
                    "frozen_shape": list(frozen.shape),
                    "runtime_dtype_before": str(current.dtype),
                    "frozen_dtype": str(frozen.dtype),
                }
            )
            if current.shape != frozen.shape:
                if (
                    type(robot.gripper).__name__ != "PandaGripper"
                    or current.shape != (1,)
                    or frozen.shape != (2,)
                ):
                    raise RuntimeError("UNSUPPORTED_BOOTSTRAP_SHAPE")
                robot.gripper.current_action = np.zeros(
                    frozen.shape, dtype=current.dtype
                )
        restore_libero_state(
            adapter.env,
            snapshot.closure.payload,
            expected_environment_seed=adapter.config.seed,
        )
        restored = LiberoStateClosure.capture(
            adapter.env, environment_seed=adapter.config.seed
        )
        expected_keys = set(snapshot.closure.payload)
        actual_keys = set(restored.payload)
        details = []
        for field in sorted(expected_keys | actual_keys):
            expected = snapshot.closure.payload.get(field)
            actual = restored.payload.get(field)
            if expected is None or actual is None:
                details.append(
                    {
                        "field": field,
                        "status": "MISSING_ACTUAL"
                        if actual is None
                        else "EXTRA_ACTUAL",
                    }
                )
                continue
            expected_array = np.asarray(expected)
            actual_array = np.asarray(actual)
            shape_exact = expected_array.shape == actual_array.shape
            dtype_exact = expected_array.dtype == actual_array.dtype
            bytes_exact = (
                shape_exact
                and dtype_exact
                and byte_hash(expected_array) == byte_hash(actual_array)
            )
            if bytes_exact:
                continue
            row = {
                "field": field,
                "status": "DRIFT",
                "expected_shape": list(expected_array.shape),
                "actual_shape": list(actual_array.shape),
                "expected_dtype": str(expected_array.dtype),
                "actual_dtype": str(actual_array.dtype),
                "expected_bytes_sha256": byte_hash(expected_array),
                "actual_bytes_sha256": byte_hash(actual_array),
                "shape_exact": shape_exact,
                "dtype_exact": dtype_exact,
                "bytes_exact": False,
                "expected_values_if_small": compact_values(expected_array),
                "actual_values_if_small": compact_values(actual_array),
            }
            if (
                shape_exact
                and np.issubdtype(expected_array.dtype, np.number)
                and np.issubdtype(actual_array.dtype, np.number)
            ):
                row["maximum_absolute_difference"] = float(
                    np.max(
                        np.abs(
                            expected_array.astype(np.float64)
                            - actual_array.astype(np.float64)
                        )
                    )
                )
            details.append(row)
        observation = adapter.env.env._get_observations()
        observation_sha = hashlib.sha256(
            stable_observation_bytes(observation)
        ).hexdigest()
        contacts = semantic_contacts(adapter)
        atomic_jsonl(DETAIL, details)
        report = {
            "schema_version": "c3g_p1_s4_fresh_restore_field_drift_diagnosis_v1",
            "status": "P1_S4_FRESH_RESTORE_FIELD_DRIFT_DIAGNOSIS_COMPLETE",
            "parent_id": PARENT_ID,
            "synthetic_row": int(item["synthetic_row"]),
            "reset_seed": int(item["reset_seed"]),
            "expected_closure_sha256": snapshot.state_hash,
            "actual_closure_sha256": restored.state_hash,
            "closure_exact": restored.state_hash == snapshot.state_hash,
            "expected_field_count": len(expected_keys),
            "actual_field_count": len(actual_keys),
            "drift_field_count": len(details),
            "drift_fields": [row["field"] for row in details],
            "bootstrap_rows": bootstrap_rows,
            "expected_observation_sha256": item["parent_observation_sha256"],
            "actual_observation_sha256": observation_sha,
            "observation_exact": observation_sha
            == item["parent_observation_sha256"],
            "expected_contact_classes": item["baseline_contact_classes"],
            "actual_contact_classes": contacts,
            "contacts_exact": contacts == item["baseline_contact_classes"],
            "simulator_resets": 1,
            "low_level_restore_calls": 1,
            "env_steps": 0,
            "provider_requests": 0,
            "candidate_executions": 0,
            "candidate_outcome_reads": 0,
            "automatic_retry": False,
            "automatic_s4_launch": False,
            "source_sha256": {
                "authorization": sha256_file(AUTH),
                "detail_rows": sha256_file(DETAIL),
                "inventory": sha256_file(INVENTORY),
                "parent_closure": sha256_file(ROOT / item["parent_closure_file"]),
                "runner": sha256_file(Path(__file__)),
            },
        }
        report["report_sha256"] = sha256_json(report)
        atomic_json(REPORT, report)
        print(report["status"])
        print(json.dumps({"drift_fields": report["drift_fields"]}, sort_keys=True))
    finally:
        adapter.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
