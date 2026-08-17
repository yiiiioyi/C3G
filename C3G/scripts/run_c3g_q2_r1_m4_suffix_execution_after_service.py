#!/usr/bin/env python3
"""Run exactly the frozen 275-coordinate M4 suffix once, fail-closed."""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.data.real_fresh_lineage import action_array_hash
from c3g.experiments.f6_r2_execution import (
    _atomic_json,
    _atomic_jsonl,
    _branch_directory,
    _branch_manifest,
    _json,
    _jsonl,
    _preflight,
    _run_branch,
)
from c3g.utils.hashing import sha256_file, sha256_json

M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
ATTEMPT = M4 / "suffix_execution_after_service_recovery_v1"
EXECUTION = ATTEMPT / "execution"
FAMILY = "OBJECT_CENTRIC_GEOMETRY_K8"
EXPECTED_IDENTITY = (
    "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
)


def self_hash(value, field):
    return sha256_json(
        {key: item for key, item in value.items() if key != field}
    ) == value[field]


def provisional_label(base_side: str, success: bool) -> str:
    if base_side == "BASE_FAILURE":
        return "RESCUE" if success else "SAME_FAILURE"
    if base_side == "BASE_SUCCESS":
        return "SAME_SUCCESS" if success else "HARM"
    raise RuntimeError(f"unknown base side: {base_side}")


def finalize_branch(summary: dict) -> dict:
    directory = _branch_directory(
        EXECUTION,
        FAMILY,
        int(summary["canonical_row"]),
        int(summary["candidate_index"]),
        int(summary["repeat"]),
    )
    steps = _jsonl(directory / "step_rows.jsonl")
    intervention = [
        np.asarray(row["environment_action"], dtype=np.float64)
        for row in steps
        if row["phase"] == "family_intervention"
    ]
    intervention_array = (
        np.stack(intervention) if intervention else np.empty((0, 7), dtype=np.float64)
    )
    evidence = [row["evidence"] for row in steps]
    collision_pairs = sorted(
        {
            tuple(pair)
            for row in evidence
            for pair in (row.get("object_attributed_collision_pairs") or [])
        }
    )
    summary = dict(summary)
    summary.update(
        {
            "same_parent_restore_closure_exact": (
                summary["parent_state_closure_sha256"]
                == _json(M4 / "C3G_Q2_R1_M4_PARENT_INVENTORY.json")["rows"][
                    next(
                        index
                        for index, row in enumerate(
                            _json(M4 / "C3G_Q2_R1_M4_PARENT_INVENTORY.json")[
                                "rows"
                            ]
                        )
                        if int(row["canonical_row"])
                        == int(summary["canonical_row"])
                    )
                ]["parent_state_closure_sha256"]
            ),
            "candidate_intervention_action_hash": action_array_hash(
                intervention_array
            ),
            "candidate_intervention_action_count": len(intervention),
            "quarter_checkpoint_captured": (
                summary["intervention_checkpoints_captured"] == ["025"]
            ),
            "provisional_label": provisional_label(
                summary["base_side"], bool(summary["terminal_success"])
            ),
            "object_event_evidence": {
                "contact_seen": any(bool(row.get("gripper_to_bowl_contact")) for row in evidence),
                "grasp_seen": any(bool(row.get("bowl_grasp_state")) for row in evidence),
                "maximum_lift_m": max(
                    [
                        float(row.get("bowl_vertical_displacement_from_initial") or 0.0)
                        for row in evidence
                    ]
                    or [0.0]
                ),
                "drop_seen": any(bool(row.get("drop_slip_event")) for row in evidence),
                "collision_pairs": [list(pair) for pair in collision_pairs],
            },
        }
    )
    _atomic_json(directory / "branch_summary.json", summary)
    _branch_manifest(directory, summary["branch_id"])
    manifest = _json(directory / "branch_manifest.json")
    if (
        not self_hash(manifest, "manifest_sha256")
        or not all(
            sha256_file(directory / name) == expected
            for name, expected in manifest["files_sha256"].items()
        )
    ):
        raise RuntimeError("new branch manifest failed after provenance closure")
    return {
        **summary,
        "m4_suffix_source_directory": directory.relative_to(ROOT).as_posix(),
        "m4_suffix_branch_manifest_sha256": sha256_file(
            directory / "branch_manifest.json"
        ),
        "m4_suffix_branch_summary_sha256": sha256_file(
            directory / "branch_summary.json"
        ),
    }


def validate_complete(row: dict, planned: dict) -> None:
    expected_coordinate = (
        int(planned["canonical_row"]),
        int(planned["candidate_index"]),
        int(planned["repeat"]),
    )
    actual_coordinate = (
        int(row["canonical_row"]),
        int(row["candidate_index"]),
        int(row["repeat"]),
    )
    checks = {
        "coordinate": actual_coordinate == expected_coordinate,
        "status": row["status"] == "COMPLETE",
        "family": row["family_id"] == FAMILY,
        "fraction": row["formal_fraction"] == 0.5,
        "same_parent": row["same_parent_restore_closure_exact"] is True,
        "mapping": (
            row["m4_mapping_coordinate_sha256"]
            == planned["m4_coordinate_sha256"]
        ),
        "service_identity": (
            row["service_identity_sha256"] == EXPECTED_IDENTITY
            and row["service_identity_drift"] is False
        ),
        "handoff": row["handoff_snapshot_captured"] is True,
        "quarter": row["quarter_checkpoint_captured"] is True,
        "terminal": (
            isinstance(row["terminal_success"], bool)
            and row["termination_reason"] in {"SUCCESS", "TIME_LIMIT"}
        ),
        "post_terminal": (
            row["post_terminal_env_step_count"] == 0
            and row["post_terminal_provider_request_count"] == 0
        ),
        "no_infrastructure_failure": row["infrastructure_failure"] is False,
        "no_action_rejection": row["action_rejection"] is False,
        "no_retry": row["automatic_retry"] is False,
        "provisional_label": row["provisional_label"]
        in {"RESCUE", "HARM", "SAME_SUCCESS", "SAME_FAILURE"},
    }
    if not all(checks.values()):
        raise RuntimeError(
            "completed suffix branch failed hard gate: "
            + json.dumps(
                {
                    "coordinate": expected_coordinate,
                    "failed": [name for name, value in checks.items() if not value],
                },
                sort_keys=True,
            )
        )


def main():
    evidence_path = ATTEMPT / "M4_SUFFIX_EXECUTION_EVIDENCE_LOCK.json"
    plan_path = ATTEMPT / "M4_SUFFIX_EXECUTION_PLAN.json"
    manifest_path = ATTEMPT / "M4_SUFFIX_EXECUTION_MANIFEST.json"
    evidence = _json(evidence_path)
    plan = _json(plan_path)
    manifest = _json(manifest_path)
    if (
        evidence["status"] != "M4_SUFFIX_EXECUTION_EVIDENCE_LOCK_PASS"
        or evidence["passed"] != evidence["total"]
        or not self_hash(evidence, "evidence_lock_sha256")
        or plan["status"] != "M4_SUFFIX_EXECUTION_PLAN_FROZEN"
        or plan["coordinate_count"] != 275
        or not self_hash(plan, "plan_sha256")
        or manifest["status"] != "M4_SUFFIX_EXECUTION_MANIFEST_PASS"
        or not self_hash(manifest, "manifest_sha256")
        or not all(
            sha256_file(ATTEMPT / name) == expected
            for name, expected in manifest["files_sha256"].items()
        )
    ):
        raise RuntimeError("M4 suffix execution authority is not canonical PASS")
    if EXECUTION.exists():
        raise RuntimeError("M4 suffix execution path is not fresh; retry forbidden")
    plan_coordinates = [
        (
            int(item["canonical_row"]),
            int(item["candidate_index"]),
            int(item["repeat"]),
        )
        for item in plan["coordinates"]
    ]
    if (
        len(plan_coordinates) != len(set(plan_coordinates)) != 0
        or plan_coordinates[0] != (8, 7, 1)
    ):
        raise RuntimeError("frozen suffix execution order is invalid")

    started = datetime.now(timezone.utc).isoformat()
    rows = []
    current_planned = None
    try:
        service = _preflight(ROOT, "c1_oc")
        if service["identity_sha"] != EXPECTED_IDENTITY:
            raise RuntimeError("service identity drift before simulator reset")
        parents = {
            int(item["canonical_row"]): item
            for item in _json(M4 / "C3G_Q2_R1_M4_PARENT_INVENTORY.json")["rows"]
        }
        mapping = _jsonl(M4 / "C3G_Q2_R1_M4_MAPPING.jsonl")
        mapping_by = {
            (int(item["canonical_row"]), int(item["candidate_index"])): item
            for item in mapping
        }
        controller = _json(
            ROOT / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json"
        )["closed_loop_controller"]
        graphs = {
            "source_template_row0": _json(
                ROOT
                / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"
            ),
            "source_template_row4": _json(
                ROOT
                / "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"
            ),
        }
        collector_commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
        EXECUTION.mkdir(parents=True)
        runtime = {
            key: os.environ.get(key)
            for key in [
                "DISPLAY",
                "CUDA_VISIBLE_DEVICES",
                "C3G_DEVICE",
                "OMP_NUM_THREADS",
                "MKL_NUM_THREADS",
                "MUJOCO_GL",
                "PYOPENGL_PLATFORM",
                "LIBGL_ALWAYS_SOFTWARE",
                "MESA_LOADER_DRIVER_OVERRIDE",
            ]
        }
        _atomic_json(
            EXECUTION / "M4_SUFFIX_EXECUTION_RUNTIME.json",
            {
                "schema_version": "c3g_q2_r1_m4_suffix_runtime_v1",
                "started_at_utc": started,
                "runtime": runtime,
                "service_health": service["health"],
                "service_identity_sha256": service["identity_sha"],
                "plan_sha256": plan["plan_sha256"],
                "automatic_retry": False,
            },
        )
        for planned in plan["coordinates"]:
            current_planned = planned
            parent = int(planned["canonical_row"])
            candidate = int(planned["candidate_index"])
            repeat = int(planned["repeat"])
            coordinate = dict(mapping_by[(parent, candidate)])
            coordinate["coordinate_sha256"] = coordinate["m4_coordinate_sha256"]
            checkpoint = math.ceil(int(coordinate["full_duration_steps"]) * 0.25)
            summary = _run_branch(
                root=ROOT,
                output=EXECUTION,
                family=FAMILY,
                parent=parents[parent],
                coordinate=coordinate,
                repeat=repeat,
                base_protocol=service["base_protocol"],
                schema=service["schema"],
                client=service["client"],
                identity=service["identity"],
                identity_sha=service["identity_sha"],
                graphs=graphs,
                controller=controller,
                collector_commit=collector_commit,
                temporary_namespace="c3g-q2-r1-m4-suffix-recovery-v1",
                summary_extras={
                    "schema_version": "c3g_q2_r1_m4_suffix_new_branch_v1",
                    "formal_fraction": 0.5,
                    "full_duration_steps": coordinate["full_duration_steps"],
                    "evidence_mode": "NEW_SIMULATOR_SUFFIX_RECOVERY",
                    "base_side": parents[parent]["base_side"],
                    "m4_mapping_coordinate_sha256": coordinate[
                        "m4_coordinate_sha256"
                    ],
                    "quarter_checkpoint_step": checkpoint,
                    "infrastructure_failure": False,
                    "action_rejection": False,
                    "suffix_recovery_version": 1,
                    "request_namespace": plan["request_namespace"],
                },
                write_branch_launcher_artifacts=True,
                capture_handoff_snapshot=True,
                capture_intervention_checkpoints={"025": checkpoint},
                request_namespace=(
                    f"{plan['request_namespace']}-candidate-{candidate:02d}"
                ),
            )
            row = finalize_branch(summary)
            validate_complete(row, planned)
            rows.append(row)
            _atomic_jsonl(EXECUTION / "M4_SUFFIX_BRANCH_ROWS.jsonl", rows)
            progress = {
                "schema_version": "c3g_q2_r1_m4_suffix_progress_v1",
                "status": "RUNNING",
                "completed": len(rows),
                "target": 275,
                "last_complete_coordinate": {
                    "canonical_row": parent,
                    "candidate_index": candidate,
                    "repeat": repeat,
                },
                "next_coordinate": (
                    None
                    if len(rows) == 275
                    else {
                        "canonical_row": int(
                            plan["coordinates"][len(rows)]["canonical_row"]
                        ),
                        "candidate_index": int(
                            plan["coordinates"][len(rows)]["candidate_index"]
                        ),
                        "repeat": int(plan["coordinates"][len(rows)]["repeat"]),
                    }
                ),
                "suffix_rows_sha256": sha256_file(
                    EXECUTION / "M4_SUFFIX_BRANCH_ROWS.jsonl"
                ),
                "automatic_retry": False,
            }
            progress["progress_sha256"] = sha256_json(progress)
            _atomic_json(EXECUTION / "M4_SUFFIX_EXECUTION_PROGRESS.json", progress)
            print(
                json.dumps(
                    {
                        "complete": len(rows),
                        "of": 275,
                        "row": parent,
                        "candidate": candidate,
                        "repeat": repeat,
                        "success": row["terminal_success"],
                        "label": row["provisional_label"],
                        "wall_time_seconds": row["wall_time_seconds"],
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
    except Exception as error:
        failure = {
            "schema_version": "c3g_q2_r1_m4_suffix_failure_scene_v1",
            "status": "M4_SUFFIX_EXECUTION_FAIL_CLOSED",
            "completed_suffix_prefix": len(rows),
            "failed_coordinate": (
                None
                if current_planned is None
                else {
                    "canonical_row": int(current_planned["canonical_row"]),
                    "candidate_index": int(current_planned["candidate_index"]),
                    "repeat": int(current_planned["repeat"]),
                }
            ),
            "error_type": type(error).__name__,
            "error": str(error),
            "complete_rows_sha256": (
                None
                if not (EXECUTION / "M4_SUFFIX_BRANCH_ROWS.jsonl").exists()
                else sha256_file(EXECUTION / "M4_SUFFIX_BRANCH_ROWS.jsonl")
            ),
            "aggregation_run": False,
            "scientific_route_published": False,
            "automatic_retry": False,
        }
        failure["failure_scene_sha256"] = sha256_json(failure)
        _atomic_json(ATTEMPT / "M4_SUFFIX_EXECUTION_FAILURE_SCENE.json", failure)
        raise

    if len(rows) != 275:
        raise RuntimeError("suffix execution incomplete after frozen plan exhausted")
    completion = {
        "schema_version": "c3g_q2_r1_m4_suffix_completion_v1",
        "status": "M4_SUFFIX_EXECUTION_275_COMPLETE_PENDING_AGGREGATION",
        "completed_suffix": 275,
        "expected_suffix": 275,
        "first_coordinate": {
            "canonical_row": 8,
            "candidate_index": 7,
            "repeat": 1,
        },
        "simulator_resets": sum(row["simulator_reset_count"] for row in rows),
        "simulator_steps": sum(row["simulator_step_count"] for row in rows),
        "provider_requests": sum(row["provider_request_count"] for row in rows),
        "quarter_checkpoints": sum(row["quarter_checkpoint_captured"] for row in rows),
        "handoff_snapshots": sum(row["handoff_snapshot_captured"] for row in rows),
        "infrastructure_failures": sum(row["infrastructure_failure"] for row in rows),
        "action_rejections": sum(row["action_rejection"] for row in rows),
        "post_terminal_env_steps": sum(
            row["post_terminal_env_step_count"] for row in rows
        ),
        "post_terminal_provider_requests": sum(
            row["post_terminal_provider_request_count"] for row in rows
        ),
        "service_identity_sha256": EXPECTED_IDENTITY,
        "plan_sha256": plan["plan_sha256"],
        "suffix_rows_sha256": sha256_file(
            EXECUTION / "M4_SUFFIX_BRANCH_ROWS.jsonl"
        ),
        "started_at_utc": started,
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
        "prefix_reruns": 0,
        "reuse_reruns": 0,
        "automatic_retry": False,
        "m5": 0,
        "critic": 0,
        "selector": 0,
        "carq_training": 0,
        "calibration": 0,
        "locked": 0,
    }
    completion["completion_sha256"] = sha256_json(completion)
    _atomic_json(ATTEMPT / "M4_SUFFIX_EXECUTION_COMPLETION.json", completion)
    progress = _json(EXECUTION / "M4_SUFFIX_EXECUTION_PROGRESS.json")
    progress["status"] = "COMPLETE"
    progress["next_coordinate"] = None
    progress["progress_sha256"] = sha256_json(
        {key: item for key, item in progress.items() if key != "progress_sha256"}
    )
    _atomic_json(EXECUTION / "M4_SUFFIX_EXECUTION_PROGRESS.json", progress)
    print(json.dumps(completion, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
