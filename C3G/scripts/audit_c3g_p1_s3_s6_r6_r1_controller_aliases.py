#!/usr/bin/env python3
"""One-shot alias-aware controller restore audit; never repairs restore."""

from __future__ import annotations

import hashlib
import json
import tempfile
import traceback
from pathlib import Path
from typing import Any

import numpy as np

import c3g.sim.libero_state as state_module
from c3g.experiments.c3g_p1_s3_parent import build_s3_adapter, load_snapshot
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S3 = P1 / "p1_s3_s6_execution_v1"
V5 = P1 / "p1_s3_s6_r6_r1_last_writer_audit_recovery_v5"
OUT = P1 / "p1_s3_s6_r6_r1_alias_aware_audit_v1"
AUTH = OUT / "P1_S3_S6_R6_R1_ALIAS_AWARE_AUDIT_AUTHORIZATION.json"
REPORT = OUT / "P1_S3_S6_R6_R1_ALIAS_AWARE_LAST_WRITER_AUDIT.json"
INVENTORY = S3 / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
BASE_PROTOCOL = ROOT / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"
PARENT_ID = "P1S3P-046"
TARGETS = ("ee_ori_mat", "ee_pos", "initial_joint")


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
    ]


def atomic_json(path: Path, value: dict[str, Any]) -> None:
    with tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def array_record(value: Any) -> dict[str, Any]:
    array = np.ascontiguousarray(np.asarray(value))
    interface = np.asarray(value).__array_interface__
    return {
        "dtype": array.dtype.str,
        "shape": list(array.shape),
        "bytes_sha256": hashlib.sha256(array.tobytes()).hexdigest(),
        "object_id": id(value),
        "data_pointer": int(interface["data"][0]),
        "strides": list(np.asarray(value).strides),
    }


def target_records(controller: Any) -> dict[str, dict[str, Any]]:
    return {name: array_record(getattr(controller, name)) for name in TARGETS}


def ndarray_fields(controller: Any) -> dict[str, np.ndarray]:
    return {
        name: value
        for name, value in sorted(controller.__dict__.items())
        if isinstance(value, np.ndarray)
    }


def alias_graph(controller: Any) -> list[dict[str, Any]]:
    fields = ndarray_fields(controller)
    rows = []
    names = list(fields)
    for index, left in enumerate(names):
        for right in names[index + 1 :]:
            if np.shares_memory(fields[left], fields[right]):
                rows.append(
                    {
                        "left": left,
                        "right": right,
                        "same_object": fields[left] is fields[right],
                        "left_record": array_record(fields[left]),
                        "right_record": array_record(fields[right]),
                    }
                )
    return rows


def main() -> int:
    if not AUTH.is_file() or REPORT.exists():
        raise SystemExit("ALIAS_AUDIT_NOT_FRESH_OR_UNAUTHORIZED")
    auth = load(AUTH)
    if auth["status"] != "P1_S3_S6_R6_R1_ALIAS_AWARE_LAST_WRITER_AUDIT_AUTHORIZED":
        raise SystemExit("ALIAS_AUDIT_AUTHORITY_INVALID")
    if sha256_file(V5 / "P1_S3_S6_R6_R1_LIFECYCLE_PROBE.json") != auth[
        "source_authority"
    ]["v5_lifecycle_probe_sha256"]:
        raise SystemExit("V5_LIFECYCLE_AUTHORITY_DRIFT")
    if sha256_file(
        V5 / "P1_S3_S6_R6_R1_CONTROLLER_LAST_WRITER_UNRESOLVED_STATUS.json"
    ) != auth["source_authority"]["v5_unresolved_status_sha256"]:
        raise SystemExit("V5_UNRESOLVED_AUTHORITY_DRIFT")

    item = next(row for row in jsonl(INVENTORY) if row["formal_parent_id"] == PARENT_ID)
    snapshot = load_snapshot(
        ROOT / item["parent_closure_file"], item["parent_state_closure_sha256"]
    )
    expected = {
        name: np.asarray(snapshot.closure.payload[f"controller/0/{name}"])
        for name in TARGETS
    }
    controller_payload_names = [
        key.removeprefix("controller/0/")
        for key in snapshot.closure.payload
        if key.startswith("controller/0/")
    ]
    adapter = build_s3_adapter(
        root=ROOT,
        base_protocol=load(BASE_PROTOCOL),
        synthetic_row=int(item["synthetic_row"]),
        reset_seed=int(item["reset_seed"]),
        snapshot=None,
    )
    events: list[dict[str, Any]] = []
    error = None
    before_graph: list[dict[str, Any]] = []
    after_graph: list[dict[str, Any]] = []
    end_targets: dict[str, dict[str, Any]] = {}
    original_assign = state_module._assign_numeric
    controller_assignment_count = 0
    try:
        adapter._new_environment()
        env = adapter.env
        controller = env.robots[0].controller
        for robot_index, robot in enumerate(env.robots):
            key = f"robot/{robot_index}/gripper_current_action"
            if key in snapshot.closure.payload:
                current = np.asarray(robot.gripper.current_action)
                frozen = np.asarray(snapshot.closure.payload[key])
                if current.shape != frozen.shape:
                    robot.gripper.current_action = np.zeros(
                        frozen.shape, dtype=current.dtype
                    )
        before_graph = alias_graph(controller)

        def audited_assign(obj: Any, attribute: str, value: np.ndarray) -> None:
            nonlocal controller_assignment_count
            if obj is not controller:
                return original_assign(obj, attribute, value)
            controller_assignment_count += 1
            before = target_records(controller)
            assigned_before = array_record(getattr(controller, attribute))
            aliases_before = {
                target: bool(
                    np.shares_memory(
                        np.asarray(getattr(controller, attribute)),
                        np.asarray(getattr(controller, target)),
                    )
                )
                for target in TARGETS
            }
            result = original_assign(obj, attribute, value)
            after = target_records(controller)
            changed_targets = [
                target
                for target in TARGETS
                if before[target]["bytes_sha256"] != after[target]["bytes_sha256"]
            ]
            events.append(
                {
                    "controller_assignment_index": controller_assignment_count,
                    "replay_batch": (
                        (controller_assignment_count - 1)
                        // len(controller_payload_names)
                    )
                    + 1,
                    "assigned_attribute": attribute,
                    "assigned_before": assigned_before,
                    "assigned_after": array_record(getattr(controller, attribute)),
                    "assigned_payload": array_record(value),
                    "target_state_before": before,
                    "target_state_after": after,
                    "changed_targets": changed_targets,
                    "shares_memory_with_target_before": aliases_before,
                    "indirect_target_writes": [
                        target
                        for target in changed_targets
                        if target != attribute
                    ],
                    "stack": [
                        f"{frame.filename}:{frame.lineno}:{frame.name}"
                        for frame in traceback.extract_stack(limit=8)[:-1]
                    ],
                }
            )
            return result

        state_module._assign_numeric = audited_assign
        state_module.restore_libero_state(
            env,
            snapshot.closure.payload,
            expected_environment_seed=adapter.config.seed,
        )
        end_targets = target_records(controller)
        after_graph = alias_graph(controller)
    except Exception as exception:
        error = {
            "type": type(exception).__name__,
            "message": str(exception),
            "traceback": traceback.format_exc(),
        }
    finally:
        state_module._assign_numeric = original_assign
        if getattr(adapter, "_env", None) is not None:
            adapter.close()

    expected_event_count = 3 * len(controller_payload_names)
    indirect_by_target: dict[str, list[dict[str, Any]]] = {}
    unique_last_writers: dict[str, dict[str, Any] | None] = {}
    for target in TARGETS:
        rows = [
            event
            for event in events
            if target in event["indirect_target_writes"]
        ]
        indirect_by_target[target] = rows
        unique_last_writers[target] = rows[-1] if rows else None
    causal_exact = all(
        unique_last_writers[target] is not None
        and unique_last_writers[target]["shares_memory_with_target_before"][target]
        and unique_last_writers[target]["target_state_after"][target]["bytes_sha256"]
        == end_targets[target]["bytes_sha256"]
        and unique_last_writers[target]["assigned_attribute"] != target
        for target in TARGETS
    )
    expected_exact = {
        target: end_targets.get(target, {}).get("bytes_sha256")
        == hashlib.sha256(np.ascontiguousarray(expected[target]).tobytes()).hexdigest()
        for target in TARGETS
    }
    report = {
        "schema_version": "c3g_p1_s3_s6_r6_r1_alias_aware_last_writer_audit_v1",
        "status": (
            "P1_S3_S6_R6_R1_ALIAS_AWARE_LAST_WRITER_IDENTIFIED"
            if error is None
            and len(events) == expected_event_count
            and causal_exact
            else "P1_S3_S6_R6_R1_ALIAS_AWARE_AUDIT_FAILED"
        ),
        "parent_id": PARENT_ID,
        "classification": (
            "CONTROLLER_NDARRAY_ALIAS_IN_PLACE_RESTORE_OVERWRITE"
            if causal_exact
            else "ALIAS_CAUSAL_CHAIN_UNRESOLVED"
        ),
        "controller_payload_field_count": len(controller_payload_names),
        "expected_controller_assignment_events": expected_event_count,
        "actual_controller_assignment_events": len(events),
        "alias_graph_before_restore": before_graph,
        "alias_graph_after_restore": after_graph,
        "assignment_events": events,
        "indirect_events_by_target": indirect_by_target,
        "unique_last_writer_by_target": unique_last_writers,
        "end_target_records": end_targets,
        "end_targets_exact": expected_exact,
        "causal_chain_exact": causal_exact,
        "probe_error": error,
        "simulator_resets": 1,
        "restore_calls": 1,
        "formal_rollout_env_steps": 0,
        "provider_inferences": 0,
        "candidate_executions": 0,
        "outcome_reads": 0,
        "restore_repairs": 0,
        "p1s3p046_formal_revalidations": 0,
        "parent_preflight_54_runs": 0,
        "formal_s4_branches": 0,
        "automatic_retry": False,
        "source_sha256": {
            "authorization": sha256_file(AUTH),
            "v5_unresolved": sha256_file(
                V5
                / "P1_S3_S6_R6_R1_CONTROLLER_LAST_WRITER_UNRESOLVED_STATUS.json"
            ),
            "restore_implementation": sha256_file(ROOT / "c3g/sim/libero_state.py"),
            "parent_snapshot": sha256_file(ROOT / item["parent_closure_file"]),
            "runner": sha256_file(Path(__file__)),
        },
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(REPORT, report)
    print(report["status"])
    print(report["classification"])
    return 0 if report["status"].endswith("_IDENTIFIED") else 2


if __name__ == "__main__":
    raise SystemExit(main())
