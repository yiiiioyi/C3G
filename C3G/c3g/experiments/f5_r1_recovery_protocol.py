"""Freeze the F5-R1 exact-prefix recovery protocol without running simulation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from c3g.experiments.f2_r2_instrumented_replay import _json
from c3g.experiments.f5_task5_family_protocol import OUT_NAME, atomic_bytes, atomic_json, atomic_jsonl, jsonl
from c3g.utils.hashing import sha256_file, sha256_json


PREFIX_COUNT = 50
REMAINING_COUNT = 250
RECOVERY_WORK_NAME = "f5_task5_generator_family_evaluation_recovery_1"
ATTEMPT_1_MANIFEST = "F5_TASK5_FAMILY_MANIFEST_ATTEMPT_1.json"
ATTEMPT_1_LOG = "F5_TASK5_FAMILY_EXECUTION_ATTEMPT_1.log"
RECOVERY_PROTOCOL = "F5_R1_RECOVERY_PROTOCOL.json"
PREFIX_INVENTORY = "F5_R1_PREFIX_INVENTORY.json"
REMAINING_ROWS = "F5_R1_REMAINING_COORDINATES.jsonl"
FAMILIES = (
    "OBJECT_CENTRIC_GEOMETRY_ONLY_K8",
    "WORLD_FRAME_GEOMETRY_ONLY_K8",
    "MAGNITUDE_MATCHED_BLIND_K8",
    "TIME_MATCHED_HOLD",
)
SLUGS = {
    "OBJECT_CENTRIC_GEOMETRY_ONLY_K8": "oc_geometry_only",
    "WORLD_FRAME_GEOMETRY_ONLY_K8": "world_frame",
    "MAGNITUDE_MATCHED_BLIND_K8": "blind",
    "TIME_MATCHED_HOLD": "hold",
}


class F5R1ProtocolError(RuntimeError):
    pass


def expected_rows(protocol: Mapping[str, Any], mapping: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    mapping_by = {(int(row["parent_id"]), int(row["candidate_id"])): row for row in mapping}
    rows: list[dict[str, Any]] = []
    sequence = 0
    for family in FAMILIES[:3]:
        for parent in (1, 2, 3, 5):
            for candidate in range(8):
                coordinate = mapping_by[(parent, candidate)]
                for repeat in range(3):
                    rows.append({
                        "sequence_index": sequence,
                        "branch_id": f"{SLUGS[family]}-row-{parent:02d}-candidate-{candidate:02d}-repeat-{repeat}",
                        "family_id": family,
                        "parent_id": parent,
                        "candidate_id": candidate,
                        "repeat": repeat,
                        "duration": int(coordinate["duration"]),
                        "mapping_fingerprint": coordinate["mapping_fingerprint"],
                    })
                    sequence += 1
    for parent in (1, 2, 3, 5):
        duration = int(protocol["hold_duration_authority"]["durations_by_parent"][str(parent)])
        for repeat in range(3):
            rows.append({
                "sequence_index": sequence,
                "branch_id": f"hold-row-{parent:02d}-canonical-hold-repeat-{repeat}",
                "family_id": "TIME_MATCHED_HOLD",
                "parent_id": parent,
                "candidate_id": None,
                "repeat": repeat,
                "duration": duration,
                "mapping_fingerprint": None,
            })
            sequence += 1
    if len(rows) != 300 or [row["sequence_index"] for row in rows] != list(range(300)):
        raise F5R1ProtocolError("expected coordinate construction drift")
    return rows


def branch_directory(output: Path, row: Mapping[str, Any]) -> Path:
    candidate = f"candidate-{int(row['candidate_id']):02d}" if row["candidate_id"] is not None else "canonical-hold"
    return output / "branches" / SLUGS[str(row["family_id"])] / f"row-{int(row['parent_id']):02d}" / candidate / f"repeat-{int(row['repeat'])}"


def audit(root: Path) -> dict[str, Any]:
    output = root / "outputs" / OUT_NAME
    protocol = _json(output / "family_protocol.json")
    mapping = jsonl(output / "candidate_family_mapping.jsonl")
    expected = expected_rows(protocol, mapping)
    completed_summaries = sorted(output.rglob("branch_summary.json"))
    summaries = {_json(path)["branch_id"]: path for path in completed_summaries}
    completed_ids = set(summaries)
    prefix_ids = [row["branch_id"] for row in expected[:PREFIX_COUNT]]
    exact_prefix = completed_ids == set(prefix_ids) and len(completed_ids) == PREFIX_COUNT
    prefix_inventory = []
    manifests_exact = True
    for row in expected[:PREFIX_COUNT]:
        directory = branch_directory(output, row)
        summary = _json(directory / "branch_summary.json")
        manifest = _json(directory / "branch_manifest.json")
        canonical = sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"}) == manifest["manifest_sha256"]
        files_exact = all((directory / path).is_file() and sha256_file(directory / path) == digest for path, digest in manifest["files_sha256"].items())
        identity = summary["branch_id"] == row["branch_id"] and int(summary["parent_id"]) == int(row["parent_id"]) and summary["candidate_id"] == row["candidate_id"] and int(summary["repeat"]) == int(row["repeat"])
        manifests_exact &= canonical and files_exact and identity
        prefix_inventory.append({
            **row,
            "branch_directory": str(directory.relative_to(root)),
            "terminal_success": bool(summary["terminal_success"]),
            "termination_reason": summary["termination_reason"],
            "branch_manifest_path": str((directory / "branch_manifest.json").relative_to(root)),
            "branch_manifest_file_sha256": sha256_file(directory / "branch_manifest.json"),
            "branch_manifest_embedded_sha256": manifest["manifest_sha256"],
            "branch_files_sha256": manifest["files_sha256"],
        })
    interrupted = output / "branches/oc_geometry_only/row-03/candidate-00/.repeat-2.tmp"
    attempt_manifest = output / "F5_TASK5_FAMILY_MANIFEST.json"
    manifest = _json(attempt_manifest)
    partial_manifest_exact = (
        manifest["status"] == "F5_TASK5_FAMILY_PIPELINE_BLOCKED"
        and sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"}) == manifest["manifest_sha256"]
        and all((output / path).is_file() and sha256_file(output / path) == digest for path, digest in manifest["files_sha256"].items())
    )
    failure = _json(root / "F5_TASK5_FAMILY_ATTEMPT_1_FAILURE.json")
    checks = {
        "failure_record_exact": failure["status"] == "F5_TASK5_FAMILY_PIPELINE_BLOCKED" and failure["completed_new_branches"] == PREFIX_COUNT and failure["retry_count"] == 0,
        "completed_exact_prefix_50": exact_prefix,
        "prefix_branch_manifests_exact": manifests_exact,
        "remaining_exact_250": len(expected[PREFIX_COUNT:]) == REMAINING_COUNT,
        "first_remaining_exact": expected[PREFIX_COUNT]["branch_id"] == "oc_geometry_only-row-03-candidate-00-repeat-2",
        "last_remaining_exact": expected[-1]["branch_id"] == "hold-row-05-canonical-hold-repeat-2",
        "interrupted_tmp_exists_empty": interrupted.is_dir() and not any(interrupted.iterdir()),
        "partial_manifest_canonical_and_files_exact": partial_manifest_exact,
        "attempt_1_log_exists": (output / "F5_TASK5_FAMILY_EXECUTION.log").is_file(),
        "recovery_outputs_fresh": not any((output / name).exists() for name in (RECOVERY_PROTOCOL, PREFIX_INVENTORY, REMAINING_ROWS, ATTEMPT_1_MANIFEST, ATTEMPT_1_LOG)),
    }
    checks["all_checks_pass"] = all(checks.values())
    return {
        "status": "PASS" if checks["all_checks_pass"] else "F5_R1_PROTOCOL_BLOCKED",
        "checks": checks,
        "protocol": protocol,
        "mapping": mapping,
        "expected": expected,
        "prefix_inventory": prefix_inventory,
        "attempt_1_manifest_file_sha256": sha256_file(attempt_manifest),
        "attempt_1_manifest_embedded_sha256": manifest["manifest_sha256"],
        "attempt_1_log_file_sha256": sha256_file(output / "F5_TASK5_FAMILY_EXECUTION.log"),
    }


def build(root: Path) -> dict[str, Any]:
    result = audit(root)
    if result["status"] != "PASS":
        raise F5R1ProtocolError(f"recovery audit failed: {result['checks']}")
    output = root / "outputs" / OUT_NAME
    atomic_bytes(output / ATTEMPT_1_MANIFEST, (output / "F5_TASK5_FAMILY_MANIFEST.json").read_bytes())
    atomic_bytes(output / ATTEMPT_1_LOG, (output / "F5_TASK5_FAMILY_EXECUTION.log").read_bytes())
    prefix_record = {
        "schema_version": "c3g_f5_r1_prefix_inventory_v1",
        "status": "ATTEMPT_1_PREFIX_LOCKED",
        "prefix_count": PREFIX_COUNT,
        "exact_global_sequence_start": 0,
        "exact_global_sequence_end": PREFIX_COUNT - 1,
        "rows": result["prefix_inventory"],
    }
    atomic_json(output / PREFIX_INVENTORY, prefix_record)
    remaining = result["expected"][PREFIX_COUNT:]
    atomic_jsonl(output / REMAINING_ROWS, remaining)
    recovery = {
        "schema_version": "c3g_f5_r1_recovery_protocol_v1",
        "status": "F5_R1_FROZEN_AUTHORIZED_NOT_RUN",
        "authorization": "保留 attempt-1 的 50 个完整 branches，仅执行剩余 250，统一 300 后独立验证；不得重跑已完成分支。",
        "attempt_1_failure_path": "F5_TASK5_FAMILY_ATTEMPT_1_FAILURE.json",
        "attempt_1_failure_sha256": sha256_file(root / "F5_TASK5_FAMILY_ATTEMPT_1_FAILURE.json"),
        "attempt_1_manifest_preserved_path": f"outputs/{OUT_NAME}/{ATTEMPT_1_MANIFEST}",
        "attempt_1_manifest_preserved_sha256": sha256_file(output / ATTEMPT_1_MANIFEST),
        "attempt_1_manifest_embedded_sha256": result["attempt_1_manifest_embedded_sha256"],
        "attempt_1_log_preserved_path": f"outputs/{OUT_NAME}/{ATTEMPT_1_LOG}",
        "attempt_1_log_preserved_sha256": sha256_file(output / ATTEMPT_1_LOG),
        "prefix_inventory_path": f"outputs/{OUT_NAME}/{PREFIX_INVENTORY}",
        "prefix_inventory_sha256": sha256_file(output / PREFIX_INVENTORY),
        "remaining_coordinates_path": f"outputs/{OUT_NAME}/{REMAINING_ROWS}",
        "remaining_coordinates_sha256": sha256_file(output / REMAINING_ROWS),
        "prefix_count": PREFIX_COUNT,
        "remaining_count": REMAINING_COUNT,
        "unified_final_count": 300,
        "first_remaining_branch_id": remaining[0]["branch_id"],
        "last_remaining_branch_id": remaining[-1]["branch_id"],
        "interrupted_empty_tmp_source": f"outputs/{OUT_NAME}/branches/oc_geometry_only/row-03/candidate-00/.repeat-2.tmp",
        "interrupted_empty_tmp_isolation_destination": f"outputs/{OUT_NAME}/attempt_1_failure_evidence/oc_geometry_only-row-03-candidate-00-repeat-2.empty_tmp",
        "recovery_work_name": RECOVERY_WORK_NAME,
        "execution_order": "exact remaining sequence_index 50..299, no skip and no reorder",
        "aggregation": "load locked attempt-1 prefix 50 plus recovery 250; require exact 300 before family aggregation",
        "independent_validation": "validate prefix hashes, exact recovery suffix, unified 300, metrics, route, service, forbidden counts and final manifest",
        "formal_full_graph_reruns": 0,
        "automatic_retry": False,
        "attempt_1_completed_branch_reruns": 0,
        "critic_training_runs": 0,
        "selector_training_runs": 0,
        "generator_parameter_tuning": 0,
        "new_task_count": 0,
        "new_source_trajectory_count": 0,
        "new_candidate_family_after_result_inspection": 0,
    }
    recovery["protocol_fingerprint"] = sha256_json(recovery)
    atomic_json(output / RECOVERY_PROTOCOL, recovery)
    return recovery


if __name__ == "__main__":
    print(json.dumps(build(Path(__file__).resolve().parents[2]), sort_keys=True))
