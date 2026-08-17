#!/usr/bin/env python3
"""Independent, zero-execution recovery validator for the frozen F6-R2 C1 gate.

This module intentionally does not import the C1 collector, runner, or aggregator.
It reconstructs the C1 result directly from immutable branch artifacts and publishes a
versioned result bundle only after every file and its manifest have been completed.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

import numpy as np


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
ATTEMPT_NAME = "c1_independent_validation_recovery_attempt_2"
OC = "OBJECT_CENTRIC_GEOMETRY_K8"
BLIND = "MAGNITUDE_MATCHED_BLIND_K8"
FAMILIES = (OC, BLIND)
SLUGS = {OC: "oc", BLIND: "blind"}
SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
STABLE_FIELDS = (
    "terminal_success", "termination_reason", "final_environment_timestep",
    "maximum_reached_stage", "failure_type", "action_sequence_hash",
    "intervention_steps_executed", "continuation_duration",
)
RESULT_NAME = "F6_R2_C1_INDEPENDENT_VALIDATION.json"
MARKDOWN_NAME = "F6_R2_C1_INDEPENDENT_VALIDATION.md"
MANIFEST_NAME = "F6_R2_C1_VALIDATION_MANIFEST.json"


class ValidationError(RuntimeError):
    """A fail-closed validation/preflight error."""


def canonical_hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def json_value(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def json_object(path: Path) -> dict[str, Any]:
    value = json_value(path)
    if not isinstance(value, dict):
        raise ValidationError(f"JSON object required: {path}")
    return value


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def tree_hash(root: Path) -> tuple[str, int]:
    rows = [
        {"path": path.relative_to(root).as_posix(), "sha256": file_hash(path)}
        for path in sorted(root.rglob("*")) if path.is_file()
    ]
    return canonical_hash(rows), len(rows)


def source_hashes(root: Path) -> dict[str, str]:
    return {
        "scripts/validate_f6_r2_c1.py": file_hash(root / "scripts/validate_f6_r2_c1.py"),
        "scripts/audit_f6_r2_c1_validation_recovery.py": file_hash(root / "scripts/audit_f6_r2_c1_validation_recovery.py"),
        "tests/test_f6_r2_c1_validation.py": file_hash(root / "tests/test_f6_r2_c1_validation.py"),
    }


def old_validator_hash(root: Path) -> str:
    payload = subprocess.check_output(["git", "show", "HEAD:scripts/validate_f6_r2_c1.py"], cwd=root)
    return hashlib.sha256(payload).hexdigest()


def atomic_publish(temporary: Path, final: Path) -> None:
    if final.exists() or temporary.exists():
        raise ValidationError(f"fresh attempt path required: final={final} temporary={temporary}")
    temporary.mkdir(parents=True)


def branch_dir(family: str, parent: int, candidate: int, repeat: int) -> Path:
    return OUT / "branches" / SLUGS[family] / f"row-{parent:02d}" / f"candidate-{candidate:02d}" / f"repeat-{repeat}"


def expected_inputs(root: Path) -> tuple[list[int], dict[tuple[str, int, int], dict[str, Any]], dict[str, Any]]:
    parents_doc = json_object(OUT / "selected_parent_inventory.json")
    parents = [int(row["canonical_row"]) for row in parents_doc["rows"] if row["split"] == "discovery"]
    if parents != [31, 26, 9, 19, 18, 28] or len(set(parents)) != 6:
        raise ValidationError(f"unexpected discovery parents: {parents}")
    mapping = {
        (row["family_id"], int(row["canonical_row"]), int(row["candidate_index"])): row
        for row in jsonl(OUT / "candidate_family_mapping.jsonl")
        if row["split"] == "discovery" and row["family_id"] in FAMILIES
    }
    expected_mapping = {(family, parent, candidate) for family in FAMILIES for parent in parents for candidate in range(8)}
    if set(mapping) != expected_mapping:
        raise ValidationError("frozen C1 mapping is not the exact 2x6x8 coordinate set")
    protocol = json_object(OUT / "F6_R2_PROTOCOL.json")
    return parents, mapping, protocol


def _stable_pair(rows: list[dict[str, Any]]) -> dict[str, Any]:
    rows = sorted(rows, key=lambda row: int(row["repeat"]))
    exact_fields = {
        field: len({json.dumps(row[field], sort_keys=True) for row in rows}) == 1
        for field in STABLE_FIELDS
    }
    stable = len(rows) == 3 and [int(row["repeat"]) for row in rows] == [0, 1, 2] and all(exact_fields.values())
    success = stable and all(bool(row["terminal_success"]) for row in rows)
    return {
        "family_id": rows[0]["family_id"] if rows else None,
        "canonical_row": rows[0]["canonical_row"] if rows else None,
        "candidate_index": rows[0]["candidate_index"] if rows else None,
        "repeat_count": len(rows), "exact_fields": exact_fields, "stable": stable,
        "stable_success": success,
        "truth": "STABLE_SUCCESS" if success else "STABLE_FAILURE" if stable else "NONDETERMINISTIC",
    }


def _metrics(family: str, pairs: list[dict[str, Any]], branches: list[dict[str, Any]], parents: list[int]) -> dict[str, Any]:
    success = [row for row in pairs if row["family_id"] == family and row["stable_success"]]
    rescue = sorted({int(row["canonical_row"]) for row in success if int(row["candidate_index"]) != 0})
    effective = {str(parent): sum(row["stable"] for row in pairs if row["family_id"] == family and int(row["canonical_row"]) == parent) for parent in parents}
    family_rows = [row for row in branches if row["family_id"] == family]
    return {
        "formal_branch_rows": len(family_rows),
        "new_simulator_branches": sum(not row["base_evidence_reused"] for row in family_rows),
        "stable_candidate_pairs": sum(row["stable"] for row in pairs if row["family_id"] == family),
        "stable_successful_pairs": len(success),
        "stable_rescue_geometries": len(rescue), "rescue_geometry_rows": rescue,
        "opportunity_at_8": len(rescue) / len(parents),
        "oracle_at_8": len({int(row["canonical_row"]) for row in success}) / len(parents),
        "oracle_geometry_rows": sorted({int(row["canonical_row"]) for row in success}),
        "mean_effective_k": sum(effective.values()) / len(parents), "effective_k_by_parent": effective,
        "branch_success_rate": sum(row["terminal_success"] for row in family_rows) / len(family_rows),
        "terminal_success_branches": sum(row["terminal_success"] for row in family_rows),
    }


def _read_branch(directory: Path) -> tuple[dict[str, Any], dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    summary = json_object(directory / "branch_summary.json")
    manifest = json_object(directory / "branch_manifest.json")
    steps = jsonl(directory / "step_rows.jsonl")
    providers = jsonl(directory / "provider_rows.jsonl")
    return summary, manifest, steps, providers


def recompute(root: Path) -> dict[str, Any]:
    parents, mapping, protocol = expected_inputs(root)
    expected = {(family, parent, candidate, repeat) for family in FAMILIES for parent in parents for candidate in range(8) for repeat in range(3)}
    branches: list[dict[str, Any]] = []
    checks: dict[str, bool] = {
        "offline_validation_still_pass": json_object(OUT / "F6_R2_OFFLINE_INDEPENDENT_VALIDATION.json")["status"] == "F6_R2_OFFLINE_INDEPENDENT_VALIDATION_PASS",
        "task_identity_exact": protocol.get("task") == {"suite": "libero_spatial_swap", "task_id": 5},
        "frozen_k_and_repeats_exact": protocol.get("k") == 8 and protocol.get("repeats") == 3,
        "no_later_phase_or_locked_execution": not any((OUT / name).exists() for name in ("c2_world_branch_rows.jsonl", "c2_residual_branch_rows.jsonl", "d_calibration_branch_rows.jsonl")) and not (OUT / "branches/locked").exists(),
    }
    manifest_exact = raw_exact = branch_identity_exact = no_infra = no_rejection = no_post_terminal = True
    base_reuse_exact = mapping_exact = isolation_exact = magnitude_exact = True
    oc_actions: dict[tuple[int, int, int], list[tuple[float, float, float]]] = {}
    actual: set[tuple[str, int, int, int]] = set()
    for family in FAMILIES:
        for parent in parents:
            for candidate in range(8):
                for repeat in range(3):
                    key = (family, parent, candidate, repeat)
                    directory = branch_dir(family, parent, candidate, repeat)
                    if not directory.is_dir():
                        continue
                    summary, manifest, steps, providers = _read_branch(directory)
                    actual.add(key); branches.append(summary)
                    manifest_exact &= manifest.get("manifest_sha256") == canonical_hash({k: v for k, v in manifest.items() if k != "manifest_sha256"})
                    raw_exact &= all(file_hash(directory / name) == expected_hash for name, expected_hash in manifest.get("files_sha256", {}).items())
                    coordinate = mapping[(family, parent, candidate)]
                    mapping_exact &= (
                        summary.get("mapping_coordinate_sha256") == coordinate["coordinate_sha256"]
                        and summary.get("family_id") == family and int(summary.get("canonical_row", -1)) == parent
                        and int(summary.get("candidate_index", -1)) == candidate and int(summary.get("repeat", -1)) == repeat
                        and summary.get("split") == "discovery" and summary.get("geometry_fingerprint") == coordinate["geometry_fingerprint"]
                    )
                    branch_identity_exact &= (
                        summary.get("service_identity_sha256") == SERVICE and summary.get("service_identity_drift") is False
                        and summary.get("automatic_retry") is False and summary.get("locked_geometry_test") is False
                        and (summary.get("termination_reason") == "SUCCESS") == bool(summary.get("terminal_success"))
                    )
                    no_post_terminal &= summary.get("post_terminal_env_step_count") == 0 and summary.get("post_terminal_provider_request_count") == 0
                    no_infra &= summary.get("failure_type") != "INFRASTRUCTURE_FAILURE"
                    no_rejection &= summary.get("failure_type") != "POLICY_ACTION_REJECTION"
                    if candidate == 0:
                        source = root / summary["source_branch_summary_path"]
                        source_summary = json_object(source)
                        base_reuse_exact &= (
                            summary.get("base_evidence_reused") is True and summary.get("simulator_reset_count") == 0
                            and summary.get("simulator_step_count") == 0 and summary.get("provider_request_count") == 0
                            and not steps and not providers and file_hash(source) == summary.get("source_branch_summary_sha256")
                            and source_summary.get("terminal_success") == summary.get("terminal_success")
                            and source_summary.get("action_sequence_hash") == summary.get("action_sequence_hash")
                        )
                        continue
                    intervention = [row for row in steps if row.get("phase") == "family_intervention"]
                    branch_identity_exact &= (
                        summary.get("base_evidence_reused") is False and summary.get("simulator_reset_count") == 1
                        and summary.get("simulator_step_count") == len(steps) and summary.get("provider_request_count") == len(providers)
                        and summary.get("intervention_steps_executed") == len(intervention)
                        and all(row.get("identity_sha256") == SERVICE for row in providers)
                    )
                    action_profile = [(float(np.linalg.norm(np.asarray(row["environment_action"][:3], dtype=np.float64))), float(np.linalg.norm(np.asarray(row["environment_action"][3:6], dtype=np.float64))), float(row["environment_action"][6])) for row in intervention]
                    if family == OC:
                        oc_actions[(parent, candidate, repeat)] = action_profile
                        isolation_exact &= all(row["action_path_isolation"]["object_pose_read"] and row["action_path_isolation"]["graph_target_read"] and not row["action_path_isolation"]["source_world_target_read"] for row in intervention)
                    else:
                        isolation_exact &= summary.get("paired_oc_outcome_reads") == 0 and all(
                            not row["action_path_isolation"]["object_pose_read"] and not row["action_path_isolation"]["graph_target_read"]
                            and not row["action_path_isolation"]["source_world_target_read"] and not row["action_path_isolation"].get("paired_oc_outcome_read", False)
                            for row in intervention
                        )
                        reference = oc_actions.get((parent, candidate, repeat), [])
                        magnitude_exact &= len(reference) == len(action_profile) and all(
                            np.isclose(a[0], b[0], atol=1e-12) and np.isclose(a[1], b[1], atol=1e-12) and a[2] == b[2]
                            for a, b in zip(reference, action_profile)
                        )
    checks.update({
        "formal_coordinate_cartesian_product_exact": actual == expected and len(branches) == 288 and len({row["branch_id"] for row in branches}) == 288,
        "all_branch_manifests_and_raw_hashes_exact": manifest_exact and raw_exact,
        "branch_mapping_init_task_service_controller_success_identity_exact": mapping_exact and branch_identity_exact,
        "base_outcomes_reused_without_rerun": base_reuse_exact,
        "infrastructure_failure_zero": no_infra,
        "policy_action_rejection_zero": no_rejection,
        "post_terminal_actions_zero": no_post_terminal,
        "oc_and_blind_action_path_isolation_exact": isolation_exact,
        "blind_magnitudes_duration_and_gripper_match_oc": magnitude_exact,
    })
    grouped: dict[tuple[str, int, int], list[dict[str, Any]]] = defaultdict(list)
    for row in branches:
        grouped[(row["family_id"], int(row["canonical_row"]), int(row["candidate_index"]))].append(row)
    pair_rows = [_stable_pair(grouped[(family, parent, candidate)]) for family in FAMILIES for parent in parents for candidate in range(8)]
    metrics = {family: _metrics(family, pair_rows, branches, parents) for family in FAMILIES}
    success = {family: {(int(row["canonical_row"]), int(row["candidate_index"])) for row in pair_rows if row["family_id"] == family and row["stable_success"]} for family in FAMILIES}
    wins, losses = sorted(success[OC] - success[BLIND]), sorted(success[BLIND] - success[OC])
    paired = {"paired_coordinates": 48, "oc_only_success_pairs": len(wins), "blind_only_success_pairs": len(losses), "ties": 48 - len(wins) - len(losses), "oc_only_coordinates": [list(row) for row in wins], "blind_only_coordinates": [list(row) for row in losses]}
    expected_metrics = (metrics[OC]["terminal_success_branches"] == 72 and metrics[BLIND]["terminal_success_branches"] == 30 and metrics[OC]["stable_successful_pairs"] == 24 and metrics[BLIND]["stable_successful_pairs"] == 10 and metrics[OC]["stable_rescue_geometries"] == 6 and metrics[BLIND]["stable_rescue_geometries"] == 4 and metrics[OC]["opportunity_at_8"] == 1.0 and metrics[BLIND]["opportunity_at_8"] == 2 / 3 and paired["oc_only_success_pairs"] == 15 and paired["blind_only_success_pairs"] == 1 and paired["ties"] == 32)
    checks["raw_metrics_exact"] = expected_metrics
    gate = {
        "minimum_oc_rescue_2_of_6": metrics[OC]["stable_rescue_geometries"] >= 2,
        "alternative_checks": {
            "oc_rescue_advantage_at_least_1": metrics[OC]["stable_rescue_geometries"] >= metrics[BLIND]["stable_rescue_geometries"] + 1,
            "oc_pair_advantage_at_least_3": metrics[OC]["stable_successful_pairs"] >= metrics[BLIND]["stable_successful_pairs"] + 3,
            "at_least_2_oc_success_blind_failure_pairs": len(wins) >= 2,
        },
    }
    gate["pass"] = gate["minimum_oc_rescue_2_of_6"] and any(gate["alternative_checks"].values())
    gate["status"] = "F6_R2_DISCOVERY_C1_PASS" if gate["pass"] else "F6_R2_DISCOVERY_OC_NOT_BETTER_THAN_BLIND"
    gate["next"] = "F6_R2_C2_WORLD_RESIDUAL_AUTHORIZED_NOT_RUN" if gate["pass"] else "F6_R2_HARD_STOP"
    checks["c1_gate_recomputed"] = gate["status"] == "F6_R2_DISCOVERY_C1_PASS"
    return {"checks": checks, "parents": parents, "branch_count": len(branches), "pair_rows": pair_rows, "family_metrics": metrics, "paired_comparison": paired, "gate": gate}


def failure_lock(root: Path) -> dict[str, Any]:
    branches_root = OUT / "branches"
    branch_sha, branch_files = tree_hash(branches_root)
    lock = {
        "schema_version": "c3g_f6_r2_c1_validation_failure_lock_v1", "task_id": "F6-R2-C1-VR",
        "status": "FAILED_INDEPENDENT_VALIDATION_ATTEMPT_ARCHIVE", "classification": "VALIDATOR_OUTPUT_NOT_PUBLISHED",
        "formal_branches": "C1_FORMAL_BRANCHES_READ_ONLY", "not_a_scientific_failure_until_recomputed": True,
        "attempt_1": {
            "command": "C3G_DEVICE=cpu CUDA_VISIBLE_DEVICES= OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 /home/yixiuhong/.conda/envs/pi0lerobot/bin/python scripts/validate_f6_r2_c1.py",
            "exit_code": "NOT_CAPTURED_BY_ORIGINAL_LAUNCHER", "stdout": "NOT_CAPTURED_BY_ORIGINAL_LAUNCHER", "stderr": "NOT_CAPTURED_BY_ORIGINAL_LAUNCHER",
            "temporary_output_directory": "NONE", "partial_json_or_manifest": "NONE", "python_exception": "NONE_CAPTURED", "xvfb_cleanup_exception": "NOT_APPLICABLE",
            "observed_runtime_state": "validator observed in uninterruptible D wait; process later absent without published artifact",
            "publication_design": "original validator wrote its sole result directly at end; no temporary bundle or atomic directory rename",
            "root_cause_disposition": "ENGINEERING_PUBLICATION_GAP_WITH_UNCAPTURED_PROCESS_TERMINATION; not a scientific result",
        },
        "authority_before_recovery": {"git_head": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip(), "original_validator_sha256": old_validator_hash(root), "branch_tree_sha256": branch_sha, "branch_file_count": branch_files},
        "execution_boundaries": {"simulator_resets": 0, "environment_steps": 0, "provider_requests": 0, "locked_geometry_branches": 0, "c2_branches": 0, "calibration_branches": 0},
    }
    lock["failure_lock_sha256"] = canonical_hash(lock)
    write_json(OUT / "F6_R2_C1_VALIDATION_FAILURE_LOCK.json", lock)
    (OUT / "F6_R2_C1_VALIDATION_FAILURE_LOCK.md").write_text("# F6-R2 C1 validation failure lock\n\nAttempt 1 did not publish a validator result. The C1 branch tree is read-only and this is not a scientific failure.\n", encoding="utf-8")
    return lock


def prepare(root: Path) -> dict[str, Any]:
    lock = json_object(OUT / "F6_R2_C1_VALIDATION_FAILURE_LOCK.json")
    branch_sha, branch_files = tree_hash(OUT / "branches")
    if branch_sha != lock["authority_before_recovery"]["branch_tree_sha256"] or branch_files != lock["authority_before_recovery"]["branch_file_count"]:
        raise ValidationError("C1 branch tree drifted after failure lock")
    final = OUT / ATTEMPT_NAME
    temporary = OUT / f".{ATTEMPT_NAME}.tmp"
    if final.exists() or temporary.exists():
        raise ValidationError("attempt-2 path is not fresh")
    protocol = {
        "schema_version": "c3g_f6_r2_c1_validation_recovery_protocol_v1", "task_id": "F6-R2-C1-VR",
        "status": "F6_R2_C1_INDEPENDENT_VALIDATION_RECOVERY_ATTEMPT_2_AUTHORIZED_NOT_RUN", "recovery_authorized": True,
        "automatic_retry": False, "attempt_index": 2, "attempt_output_directory": final.relative_to(root).as_posix(),
        "failure_lock_sha256": file_hash(OUT / "F6_R2_C1_VALIDATION_FAILURE_LOCK.json"),
        "authority": {"branch_tree_sha256": branch_sha, "branch_file_count": branch_files, "source_sha256": source_hashes(root)},
        "prohibitions": ["simulator reset", "environment step", "policy provider request", "C2", "calibration", "locked geometry", "candidate mapping mutation"],
        "execution_boundaries": {"simulator_resets": 0, "environment_steps": 0, "provider_requests": 0, "locked_geometry_branches": 0, "c2_branches": 0, "calibration_branches": 0},
    }
    protocol["protocol_sha256"] = canonical_hash(protocol)
    write_json(OUT / "F6_R2_C1_VALIDATION_RECOVERY_PROTOCOL.json", protocol)
    (OUT / "F6_R2_C1_VALIDATION_RECOVERY_PROTOCOL.md").write_text("# F6-R2 C1 independent-validation recovery\n\nAttempt 2 is a single, validator-only, zero-execution recovery from raw C1 artifacts.\n", encoding="utf-8")
    return protocol


def validate_attempt(root: Path) -> dict[str, Any]:
    protocol = json_object(OUT / "F6_R2_C1_VALIDATION_RECOVERY_PROTOCOL.json")
    if protocol.get("status") != "F6_R2_C1_INDEPENDENT_VALIDATION_RECOVERY_ATTEMPT_2_AUTHORIZED_NOT_RUN" or protocol.get("automatic_retry") is not False:
        raise ValidationError("attempt-2 authorization/protocol mismatch")
    if source_hashes(root) != protocol["authority"]["source_sha256"]:
        raise ValidationError("validator source drift before attempt-2")
    branch_sha, branch_files = tree_hash(OUT / "branches")
    if (branch_sha, branch_files) != (protocol["authority"]["branch_tree_sha256"], protocol["authority"]["branch_file_count"]):
        raise ValidationError("C1 branch tree drift before attempt-2")
    final = OUT / ATTEMPT_NAME; temporary = OUT / f".{ATTEMPT_NAME}.tmp"
    atomic_publish(temporary, final)
    try:
        raw = recompute(root)
        checks = raw["checks"]
        result = {
            "schema_version": "c3g_f6_r2_c1_independent_validation_v2", "task_id": "F6-R2-C1-VR", "attempt_index": 2,
            "status": "F6_R2_C1_INDEPENDENT_VALIDATION_PASS" if all(checks.values()) else "F6_R2_C1_SCIENTIFIC_VALIDATION_FAIL",
            "validator_imports_c1_collector_runner_or_aggregation": False, "created_at_utc": datetime.now(timezone.utc).isoformat(),
            "checks": checks, "passed_check_count": sum(checks.values()), "total_check_count": len(checks),
            "parents": raw["parents"], "formal_branch_count": raw["branch_count"], "family_metrics": raw["family_metrics"],
            "paired_comparison": raw["paired_comparison"], "recomputed_gate": raw["gate"],
            "execution_boundaries": {"simulator_resets": 0, "environment_steps": 0, "provider_requests": 0, "locked_geometry_branches": 0, "c2_branches": 0, "calibration_branches": 0},
            "input_branch_tree_sha256": branch_sha,
        }
        result["validation_sha256"] = canonical_hash(result)
        write_json(temporary / RESULT_NAME, result)
        (temporary / MARKDOWN_NAME).write_text(
            "# F6-R2 C1 independent validation\n\n"
            f"Status: `{result['status']}`. Checks: {result['passed_check_count']}/{result['total_check_count']}.\n\n"
            "This validator read frozen branch artifacts only; simulator, policy provider, C2, calibration, and locked geometry execution were all zero.\n",
            encoding="utf-8",
        )
        files = {path.name: file_hash(path) for path in sorted(temporary.iterdir()) if path.is_file()}
        manifest = {"schema_version": "c3g_f6_r2_c1_validation_manifest_v1", "attempt_index": 2, "status": result["status"], "files_sha256": files, "input_branch_tree_sha256": branch_sha, "automatic_retry": False}
        manifest["manifest_sha256"] = canonical_hash(manifest)
        write_json(temporary / MANIFEST_NAME, manifest)
        temporary.replace(final)
        return result
    except Exception:
        failed = temporary.with_name(f".{ATTEMPT_NAME}.failed")
        if temporary.exists() and not failed.exists():
            temporary.replace(failed)
        raise


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("failure-lock", "prepare", "attempt-2"))
    args = parser.parse_args()
    result = {"failure-lock": failure_lock, "prepare": prepare, "attempt-2": validate_attempt}[args.operation](ROOT)
    print(result.get("status", result.get("classification")))


if __name__ == "__main__":
    main()
