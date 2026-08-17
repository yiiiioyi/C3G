#!/usr/bin/env python3
"""R0 six-stage, field-complete exact-closure diagnosis for P1S3P-046."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path
from typing import Mapping

import numpy as np

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.experiments.c3g_p1_perturbation import PerturbationSpec
from c3g.experiments.c3g_p1_s3_parent import build_s3_adapter, load_snapshot
from c3g.experiments.c3g_p1_t5_r5_runtime import runtime_identity
from c3g.sim import libero_state as libero_state_module
from c3g.sim.libero_state import LiberoStateClosure, restore_libero_state
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S = P1 / "p1_s3_s6_execution_v1"
OUT = P1 / "p1_s3_s6_r0_exact_closure_recovery_v1"
T0 = OUT / "P1_S3_S6_R0_T0_EVIDENCE_LOCK.json"
INVENTORY = S / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
BASE_PROTOCOL = ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"
ROWS = OUT / "P1_S3_S6_R0_CLOSURE_FIELD_INVENTORY.jsonl"
REPORT = OUT / "P1_S3_S6_R0_ROOT_CAUSE_DIAGNOSIS.json"
STAGES = OUT / "closure_stages"
PARENT_ID = "P1S3P-046"
ROOT_CAUSE_CLASSIFICATION_AUTHORIZED = True


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def diagnostic_json_value(value):
    """Convert only NumPy integer scalars at the diagnostic JSON boundary."""

    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, dict):
        return {
            key: diagnostic_json_value(item) for key, item in value.items()
        }
    if isinstance(value, list):
        return [diagnostic_json_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(diagnostic_json_value(item) for item in value)
    return value


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    value = diagnostic_json_value(value)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_jsonl(path: Path, values: list[dict]) -> None:
    values = diagnostic_json_value(values)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        for value in values:
            handle.write(json.dumps(value, sort_keys=True) + "\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_npz(path: Path, payload: Mapping[str, np.ndarray]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        suffix=".npz", dir=path.parent, delete=False
    ) as handle:
        temporary = Path(handle.name)
    np.savez(
        temporary,
        **{key: np.asarray(value) for key, value in sorted(payload.items())},
    )
    temporary.replace(path)


def bootstrap_gripper(adapter, payload: Mapping[str, np.ndarray]) -> None:
    for robot_index, robot in enumerate(adapter.env.robots):
        key = f"robot/{robot_index}/gripper_current_action"
        if key not in payload:
            continue
        current = np.asarray(robot.gripper.current_action)
        frozen = np.asarray(payload[key])
        if current.shape == frozen.shape:
            continue
        if (
            type(robot.gripper).__name__ != "PandaGripper"
            or current.shape != (1,)
            or frozen.shape != (2,)
        ):
            raise RuntimeError("P1_S3_S6_R0_UNSUPPORTED_GRIPPER_BOOTSTRAP")
        robot.gripper.current_action = np.zeros(
            frozen.shape, dtype=current.dtype
        )


def capture(adapter) -> LiberoStateClosure:
    return LiberoStateClosure.capture(
        adapter.env, environment_seed=adapter.config.seed
    )


def capture_available_pre_restore(adapter) -> dict[str, np.ndarray]:
    """Capture available fresh-reset fields without fabricating missing caches."""

    env = adapter.env
    sim = env.sim
    inner = env.env
    payload: dict[str, np.ndarray] = {
        "sim/flattened_state": np.asarray(env.get_sim_state()).copy(),
        "model/body_pos": np.asarray(sim.model.body_pos).copy(),
        "model/body_quat": np.asarray(sim.model.body_quat).copy(),
        "wrapper/done": np.asarray(
            int(bool(getattr(inner, "done", False))), dtype=np.int64
        ),
        "wrapper/timestep": np.asarray(
            int(getattr(inner, "timestep", 0)), dtype=np.int64
        ),
        "wrapper/cur_time": np.asarray(float(getattr(inner, "cur_time", 0.0))),
        "task/success": np.asarray(int(bool(env.check_success())), dtype=np.int64),
        "task/goal_identity": libero_state_module._encoded_json(
            getattr(inner, "parsed_problem", {}).get("goal_state", [])
        ),
        "rng/environment_seed": np.asarray(
            int(adapter.config.seed), dtype=np.int64
        ),
        "renderer/offsamples": np.asarray(
            int(sim.model.vis.quality.offsamples), dtype=np.int64
        ),
    }
    for field in libero_state_module.SIM_DATA_FIELDS:
        value = getattr(sim.data, field, None)
        if value is not None:
            payload[f"sim/data/{field}"] = np.asarray(value).copy()
    for robot_index, robot in enumerate(env.robots):
        for name, value in sorted(robot.controller.__dict__.items()):
            if isinstance(value, np.ndarray) or isinstance(
                value, (bool, int, float, np.number)
            ):
                payload[f"controller/{robot_index}/{name}"] = np.asarray(
                    value
                ).copy()
        torques = getattr(robot, "torques", None)
        if torques is not None and np.asarray(torques).dtype.kind in "biufc":
            payload[f"robot/{robot_index}/torques"] = np.asarray(torques).copy()
        gripper = getattr(robot, "gripper", None)
        if gripper is not None and hasattr(gripper, "current_action"):
            payload[f"robot/{robot_index}/gripper_current_action"] = np.asarray(
                gripper.current_action
            ).copy()
        for name in libero_state_module.ROBOT_DELTA_BUFFERS:
            buffer = getattr(robot, name, None)
            if buffer is None:
                continue
            for attribute in ("last", "current"):
                value = getattr(buffer, attribute, None)
                if value is not None and np.asarray(value).dtype.kind in "biufc":
                    payload[
                        f"robot/{robot_index}/{name}/{attribute}"
                    ] = np.asarray(value).copy()
        for name in libero_state_module.ROBOT_RING_BUFFERS:
            buffer = getattr(robot, name, None)
            if buffer is None:
                continue
            for attribute in ("buf", "ptr", "_size"):
                value = getattr(buffer, attribute, None)
                if value is not None and np.asarray(value).dtype.kind in "biufc":
                    payload[
                        f"robot/{robot_index}/{name}/{attribute}"
                    ] = np.asarray(value).copy()
    for observable_name, observable in sorted(inner._observables.items()):
        for field in libero_state_module.OBSERVABLE_FIELDS:
            value = getattr(observable, field, None)
            if value is not None and np.asarray(value).dtype.kind in "biufc":
                payload[f"observable/{observable_name}/{field}"] = np.asarray(
                    value
                ).copy()
    tracked = getattr(inner, "tracking_object_states_change", ())
    for index, state_object in enumerate(tracked):
        for name, value in sorted(getattr(state_object, "__dict__", {}).items()):
            if isinstance(value, np.ndarray) or isinstance(
                value, (bool, int, float, np.number)
            ):
                payload[f"task/tracked_state/{index}/{name}"] = np.asarray(
                    value
                ).copy()
    rng_state = libero_state_module._rng_state(env)
    if rng_state is None:
        payload["rng/local_state_absent"] = np.asarray(1, dtype=np.int64)
    else:
        kind, state = rng_state
        payload["rng/local_kind"] = libero_state_module._encoded_json(kind)
        payload["rng/local_state"] = libero_state_module._encoded_json(state)
    return payload


def observation_sha(adapter) -> str:
    observation = adapter.env.env._get_observations()
    return hashlib.sha256(stable_observation_bytes(observation)).hexdigest()


def byte_hash(value: np.ndarray) -> str:
    return hashlib.sha256(np.ascontiguousarray(value).tobytes()).hexdigest()


def byte_order(value: np.ndarray) -> str:
    order = np.asarray(value).dtype.byteorder
    if order == "=":
        return f"native-{sys.byteorder}"
    if order == "|":
        return "not-applicable"
    return "little" if order == "<" else "big"


def first_mismatch(expected: np.ndarray, actual: np.ndarray) -> dict | None:
    expected = np.asarray(expected)
    actual = np.asarray(actual)
    if expected.shape != actual.shape or expected.dtype != actual.dtype:
        return None
    expected_bytes = np.ascontiguousarray(expected).view(np.uint8).reshape(-1)
    actual_bytes = np.ascontiguousarray(actual).view(np.uint8).reshape(-1)
    different = np.flatnonzero(expected_bytes != actual_bytes)
    if different.size == 0:
        return None
    byte_index = int(different[0])
    itemsize = int(expected.dtype.itemsize)
    element_index = byte_index // itemsize
    expected_flat = expected.reshape(-1)
    actual_flat = actual.reshape(-1)
    expected_raw = np.ascontiguousarray(expected_flat[element_index]).tobytes()
    actual_raw = np.ascontiguousarray(actual_flat[element_index]).tobytes()
    return {
        "flat_element_index": element_index,
        "multi_index": list(np.unravel_index(element_index, expected.shape))
        if expected.shape
        else [],
        "expected_value": expected_flat[element_index].item(),
        "actual_value": actual_flat[element_index].item(),
        "expected_uint_bit_pattern": (
            f"0x{int.from_bytes(expected_raw, sys.byteorder):0{itemsize * 2}x}"
        ),
        "actual_uint_bit_pattern": (
            f"0x{int.from_bytes(actual_raw, sys.byteorder):0{itemsize * 2}x}"
        ),
        "first_mismatching_byte_in_field": byte_index,
    }


def assignment_metadata(key: str) -> tuple[str, int]:
    if key.startswith("renderer/"):
        return "configure_deterministic_renderer", 1
    if key.startswith("model/"):
        return "restore_libero_state:model assignment", 2
    if key == "sim/flattened_state":
        return "restore_libero_state:env.set_state", 3
    if key.startswith("sim/data/"):
        return "restore_libero_state:sim.data assignment", 4
    if key.startswith("controller/"):
        return "restore_libero_state:controller reapply after refresh", 10
    if key.startswith("wrapper/"):
        return "restore_libero_state:wrapper assignment", 6
    if key.startswith("robot/"):
        return "restore_libero_state:robot cache assignment", 11
    if key.startswith("observable/"):
        return "restore_libero_state:observable assignment", 12
    if key.startswith("task/tracked_state/"):
        return "restore_libero_state:tracked task assignment", 13
    if key.startswith("task/"):
        return "capture_libero_state:task identity/success", 7
    if key.startswith("rng/"):
        return "restore_libero_state:RNG assignment", 14
    return "unclassified", 99


def compare_stage(
    *,
    stage: str,
    source_artifact: str,
    authority: Mapping[str, np.ndarray],
    actual: Mapping[str, np.ndarray],
) -> list[dict]:
    rows = []
    for key in sorted(set(authority) | set(actual)):
        expected = authority.get(key)
        observed = actual.get(key)
        producing_function, order = assignment_metadata(key)
        row = {
            "schema_version": "c3g_p1_s3_s6_r0_closure_field_row_v1",
            "parent_id": PARENT_ID,
            "stage": stage,
            "key_path": key,
            "category": key.split("/", 1)[0],
            "source_artifact": source_artifact,
            "producing_function": producing_function,
            "assignment_order": order,
            "expected_present": expected is not None,
            "actual_present": observed is not None,
        }
        if expected is not None:
            expected_array = np.asarray(expected)
            row.update(
                {
                    "expected_dtype": expected_array.dtype.str,
                    "expected_shape": list(expected_array.shape),
                    "expected_element_count": int(expected_array.size),
                    "expected_byte_order": byte_order(expected_array),
                    "expected_bytes_sha256": byte_hash(expected_array),
                }
            )
        if observed is not None:
            actual_array = np.asarray(observed)
            row.update(
                {
                    "actual_dtype": actual_array.dtype.str,
                    "actual_shape": list(actual_array.shape),
                    "actual_element_count": int(actual_array.size),
                    "actual_byte_order": byte_order(actual_array),
                    "actual_bytes_sha256": byte_hash(actual_array),
                }
            )
        if expected is not None and observed is not None:
            expected_array = np.asarray(expected)
            actual_array = np.asarray(observed)
            row["dtype_exact"] = expected_array.dtype == actual_array.dtype
            row["shape_exact"] = expected_array.shape == actual_array.shape
            row["bytes_exact"] = (
                row["dtype_exact"]
                and row["shape_exact"]
                and row["expected_bytes_sha256"] == row["actual_bytes_sha256"]
            )
            if (
                row["shape_exact"]
                and expected_array.dtype.kind in "biufc"
                and actual_array.dtype.kind in "biufc"
                and expected_array.size
            ):
                row["numeric_max_absolute_difference"] = float(
                    np.max(
                        np.abs(
                            expected_array.astype(np.complex128)
                            - actual_array.astype(np.complex128)
                        )
                    )
                )
            else:
                row["numeric_max_absolute_difference"] = None
            row["first_mismatch"] = (
                None
                if row["bytes_exact"]
                else first_mismatch(expected_array, actual_array)
            )
        else:
            row.update(
                {
                    "dtype_exact": False,
                    "shape_exact": False,
                    "bytes_exact": False,
                    "numeric_max_absolute_difference": None,
                    "first_mismatch": None,
                }
            )
        row = diagnostic_json_value(row)
        row["row_sha256"] = sha256_json(row)
        rows.append(row)
    return rows


def main() -> int:
    if ROWS.exists() or REPORT.exists() or STAGES.exists():
        raise SystemExit("P1_S3_S6_R0_DIAGNOSIS_NOT_FRESH")
    if load(T0)["status"] != "P1_S3_S6_R0_T0_EVIDENCE_LOCK_PASS":
        raise SystemExit("P1_S3_S6_R0_T0_NOT_PASS")
    item = {
        row["formal_parent_id"]: row for row in jsonl(INVENTORY)
    }[PARENT_ID]
    protocol = load(BASE_PROTOCOL)
    snapshot = load_snapshot(
        ROOT / item["parent_closure_file"],
        item["parent_state_closure_sha256"],
    )
    authority = snapshot.closure
    vector = np.load(ROOT / item["perturbation_vector_file"], allow_pickle=False)
    if (
        sha256_file(ROOT / item["perturbation_vector_file"])
        != item["perturbation_vector_file_sha256"]
        or sha256_json(vector.tolist()) != item["perturbation_vector_sha256"]
    ):
        raise SystemExit("P1_S3_S6_R0_VECTOR_MAPPING_INVALID")

    stages: dict[str, LiberoStateClosure | Mapping[str, np.ndarray]] = {
        "s3_authoritative_snapshot": authority,
        "s4_expected_closure_authority": authority,
    }
    observation_hashes: dict[str, str] = {}
    reconstruction_env_steps = 0

    materializer = build_s3_adapter(
        root=ROOT,
        base_protocol=protocol,
        synthetic_row=int(item["synthetic_row"]),
        reset_seed=int(item["reset_seed"]),
        perturbation=PerturbationSpec(
            perturbation_type=item["perturbation_type"],
            translation_xyz_m=tuple(float(value) for value in vector),
        ),
    )
    try:
        materializer.reset()
        reconstruction_env_steps += int(item["parent_environment_timestep"])
        stages["s4_perturbation_applied_closure"] = capture(materializer)
        observation_hashes["s4_perturbation_applied_closure"] = observation_sha(
            materializer
        )
        bootstrap_gripper(materializer, authority.payload)
        restore_libero_state(
            materializer.env,
            authority.payload,
            expected_environment_seed=materializer.config.seed,
        )
        stages["s3_validation_restore_closure"] = capture(materializer)
        observation_hashes["s3_validation_restore_closure"] = observation_sha(
            materializer
        )
    finally:
        materializer.close()

    formal_actuals = []
    for probe in range(2):
        formal = build_s3_adapter(
            root=ROOT,
            base_protocol=protocol,
            synthetic_row=int(item["synthetic_row"]),
            reset_seed=int(item["reset_seed"]),
            snapshot=snapshot,
        )
        try:
            formal._new_environment()
            before = capture_available_pre_restore(formal)
            if probe == 0:
                stages["s4_reconstruction_pre_base_closure"] = before
            bootstrap_gripper(formal, authority.payload)
            restore_libero_state(
                formal.env,
                authority.payload,
                expected_environment_seed=formal.config.seed,
            )
            restored = capture(formal)
            formal_actuals.append(restored)
            if probe == 0:
                stages["s4_actual_reconstructed_closure"] = restored
                observation_hashes["s4_actual_reconstructed_closure"] = (
                    observation_sha(formal)
                )
        finally:
            formal.close()

    stage_order = [
        "s3_authoritative_snapshot",
        "s3_validation_restore_closure",
        "s4_reconstruction_pre_base_closure",
        "s4_perturbation_applied_closure",
        "s4_expected_closure_authority",
        "s4_actual_reconstructed_closure",
    ]
    source_artifacts = {
        "s3_authoritative_snapshot": item["parent_closure_file"],
        "s3_validation_restore_closure": "R0 live reproduction of S3 same-runtime restore",
        "s4_reconstruction_pre_base_closure": "R0 formal fresh-runtime pre-restore capture",
        "s4_perturbation_applied_closure": "R0 deterministic rematerialization with frozen vector",
        "s4_expected_closure_authority": item["parent_closure_file"],
        "s4_actual_reconstructed_closure": "R0 formal fresh-runtime post-restore capture",
    }
    STAGES.mkdir(parents=True)
    all_rows = []
    stage_summaries = {}
    for stage in stage_order:
        closure = stages[stage]
        payload = (
            closure.payload
            if isinstance(closure, LiberoStateClosure)
            else closure
        )
        state_hash = (
            closure.state_hash
            if isinstance(closure, LiberoStateClosure)
            else None
        )
        path = STAGES / f"{stage}.npz"
        atomic_npz(path, payload)
        rows = compare_stage(
            stage=stage,
            source_artifact=source_artifacts[stage],
            authority=authority.payload,
            actual=payload,
        )
        all_rows.extend(rows)
        stage_summaries[stage] = {
            "closure_sha256": state_hash,
            "closure_exact": state_hash == authority.state_hash,
            "field_count": len(payload),
            "mismatch_fields": [
                row["key_path"] for row in rows if not row["bytes_exact"]
            ],
            "mismatch_field_count": sum(
                not row["bytes_exact"] for row in rows
            ),
            "payload_file": str(path.relative_to(ROOT)),
            "payload_file_sha256": sha256_file(path),
            "observation_sha256": observation_hashes.get(stage),
        }
    atomic_jsonl(ROWS, all_rows)

    actual_mismatches = stage_summaries[
        "s4_actual_reconstructed_closure"
    ]["mismatch_fields"]
    formal_deterministic = (
        formal_actuals[0].state_hash == formal_actuals[1].state_hash
    )
    runtime = runtime_identity(import_modules=True)
    runtime_exact = (
        runtime["python_executable"]
        == "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python"
        and runtime["python_version"] == "3.10.19"
    )
    if not ROOT_CAUSE_CLASSIFICATION_AUTHORIZED:
        report = {
            "schema_version": (
                "c3g_p1_s3_s6_r0_r1_field_inventory_report_v1"
            ),
            "status": (
                "P1_S3_S6_R0_T1_FIELD_INVENTORY_COMPLETE_"
                "ROOT_CAUSE_CLASSIFICATION_NOT_AUTHORIZED"
            ),
            "parent_id": PARENT_ID,
            "root_cause_classification": "NOT_AUTHORIZED",
            "authority_closure_sha256": authority.state_hash,
            "authority_observation_sha256": item[
                "parent_observation_sha256"
            ],
            "stage_order": stage_order,
            "stage_summaries": stage_summaries,
            "formal_actual_probe_hashes": [
                closure.state_hash for closure in formal_actuals
            ],
            "formal_actual_deterministic": formal_deterministic,
            "runtime_identity": runtime,
            "runtime_identity_exact": runtime_exact,
            "field_inventory_rows": len(all_rows),
            "field_inventory_file": str(ROWS.relative_to(ROOT)),
            "field_inventory_sha256": sha256_file(ROWS),
            "reconstruction_env_steps": reconstruction_env_steps,
            "formal_rollout_env_steps": 0,
            "provider_inferences": 0,
            "candidate_executions": 0,
            "candidate_outcome_reads": 0,
            "automatic_retry": False,
            "source_sha256": {
                "t0": sha256_file(T0),
                "inventory": sha256_file(INVENTORY),
                "parent_snapshot": sha256_file(
                    ROOT / item["parent_closure_file"]
                ),
                "perturbation_vector": sha256_file(
                    ROOT / item["perturbation_vector_file"]
                ),
                "libero_state": sha256_file(
                    ROOT / "c3g/sim/libero_state.py"
                ),
                "parent_adapter": sha256_file(
                    ROOT / "c3g/experiments/c3g_p1_s3_parent.py"
                ),
                "runner": sha256_file(Path(__file__)),
            },
        }
        report = diagnostic_json_value(report)
        report["report_sha256"] = sha256_json(report)
        atomic_json(REPORT, report)
        print(report["status"])
        return 0
    if not runtime_exact:
        classification = "F. FORMAL_RUNTIME_IDENTITY_DRIFT"
    elif stage_summaries["s4_perturbation_applied_closure"]["closure_exact"] is False:
        classification = "H. S3_PARENT_AUTHORITY_INCONSISTENT"
    elif not formal_deterministic:
        classification = "G. NONDETERMINISTIC_CLOSURE_FIELD"
    elif (
        stage_summaries["s3_validation_restore_closure"]["closure_exact"]
        and actual_mismatches
    ):
        classification = "C. RESTORE_ASSIGNMENT_OR_ORDER_MISMATCH"
    elif not actual_mismatches:
        classification = "C. RESTORE_ASSIGNMENT_OR_ORDER_MISMATCH"
    else:
        classification = "I. UNRESOLVED_EXACT_CLOSURE_FAILURE"

    report = {
        "schema_version": "c3g_p1_s3_s6_r0_root_cause_diagnosis_v1",
        "status": "P1_S3_S6_R0_ROOT_CAUSE_DIAGNOSIS_COMPLETE",
        "parent_id": PARENT_ID,
        "root_cause_classification": classification,
        "authority_closure_sha256": authority.state_hash,
        "authority_observation_sha256": item["parent_observation_sha256"],
        "stage_order": stage_order,
        "stage_summaries": stage_summaries,
        "formal_actual_probe_hashes": [
            closure.state_hash for closure in formal_actuals
        ],
        "formal_actual_deterministic": formal_deterministic,
        "runtime_identity": runtime,
        "runtime_identity_exact": runtime_exact,
        "field_inventory_rows": len(all_rows),
        "field_inventory_file": str(ROWS.relative_to(ROOT)),
        "field_inventory_sha256": sha256_file(ROWS),
        "reconstruction_env_steps": reconstruction_env_steps,
        "formal_rollout_env_steps": 0,
        "provider_inferences": 0,
        "candidate_executions": 0,
        "candidate_outcome_reads": 0,
        "automatic_retry": False,
        "source_sha256": {
            "t0": sha256_file(T0),
            "inventory": sha256_file(INVENTORY),
            "parent_snapshot": sha256_file(ROOT / item["parent_closure_file"]),
            "perturbation_vector": sha256_file(
                ROOT / item["perturbation_vector_file"]
            ),
            "libero_state": sha256_file(ROOT / "c3g/sim/libero_state.py"),
            "parent_adapter": sha256_file(
                ROOT / "c3g/experiments/c3g_p1_s3_parent.py"
            ),
            "runner": sha256_file(Path(__file__)),
        },
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(REPORT, report)
    print(report["status"])
    print(json.dumps({"classification": classification}, sort_keys=True))
    print(
        json.dumps(
            {
                "formal_actual_mismatches": actual_mismatches,
                "formal_actual_deterministic": formal_deterministic,
            },
            sort_keys=True,
        )
    )
    if classification.startswith("I."):
        raise SystemExit(3)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
