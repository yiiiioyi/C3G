"""Independent F5-R1 lineage validator layered over the frozen F5 scientific validator."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from c3g.experiments.f2_r2_instrumented_replay import _json
from c3g.utils.hashing import sha256_file, sha256_json
from scripts.validate_f5_task5_family_evaluation import jsonl, validate as validate_science


OUT = "outputs/f5_task5_generator_family_evaluation"


def validate(root: Path) -> dict[str, Any]:
    scientific = validate_science(root)
    output = root / OUT
    execution = _json(root / "F5_R1_EXECUTION_PROTOCOL.json")
    recovery = _json(output / "F5_R1_RECOVERY_PROTOCOL.json")
    prefix = _json(output / "F5_R1_PREFIX_INVENTORY.json")
    remaining = jsonl(output / "F5_R1_REMAINING_COORDINATES.jsonl")
    report = _json(output / "F5_TASK5_FAMILY_REPORT.json")
    branches = []
    for name in ("oc_geometry_only_branch_rows.jsonl", "world_frame_branch_rows.jsonl", "blind_branch_rows.jsonl", "hold_branch_rows.jsonl"):
        branches.extend(jsonl(output / name))
    checks: dict[str, bool] = {
        "frozen_scientific_validation_pass": bool(scientific["validation_pass"]),
        "recovery_execution_locked_inputs_exact": all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in execution["locked_input_sha256"].items()),
        "recovery_execution_locked_sources_exact": all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in execution["locked_source_sha256"].items()),
        "recovery_source_lock_ancestor": subprocess.run(["git", "merge-base", "--is-ancestor", execution["source_lock_commit"], "HEAD"], cwd=root).returncode == 0,
        "recovery_protocol_and_evidence_exact": (
            sha256_file(output / "F5_R1_RECOVERY_PROTOCOL.json") == execution["recovery_protocol_sha256"]
            and sha256_file(output / "F5_R1_PREFIX_INVENTORY.json") == recovery["prefix_inventory_sha256"]
            and sha256_file(output / "F5_R1_REMAINING_COORDINATES.jsonl") == recovery["remaining_coordinates_sha256"]
            and sha256_file(output / "F5_TASK5_FAMILY_MANIFEST_ATTEMPT_1.json") == recovery["attempt_1_manifest_preserved_sha256"]
            and sha256_file(output / "F5_TASK5_FAMILY_EXECUTION_ATTEMPT_1.log") == recovery["attempt_1_log_preserved_sha256"]
            and sha256_file(root / "F5_TASK5_FAMILY_ATTEMPT_1_FAILURE.json") == recovery["attempt_1_failure_sha256"]
            and sha256_json({key: value for key, value in recovery.items() if key != "protocol_fingerprint"}) == recovery["protocol_fingerprint"]
        ),
    }
    prefix_exact = len(prefix["rows"]) == 50
    for item in prefix["rows"]:
        directory = root / item["branch_directory"]
        manifest_path = root / item["branch_manifest_path"]
        manifest = _json(manifest_path)
        prefix_exact &= sha256_file(manifest_path) == item["branch_manifest_file_sha256"]
        prefix_exact &= manifest["manifest_sha256"] == item["branch_manifest_embedded_sha256"]
        prefix_exact &= sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"}) == manifest["manifest_sha256"]
        prefix_exact &= manifest["files_sha256"] == item["branch_files_sha256"]
        prefix_exact &= all((directory / name).is_file() and sha256_file(directory / name) == digest for name, digest in item["branch_files_sha256"].items())
    checks["attempt_1_prefix_50_hashes_unchanged"] = bool(prefix_exact)
    prefix_ids = [row["branch_id"] for row in prefix["rows"]]
    remaining_ids = [row["branch_id"] for row in remaining]
    branch_ids = {row["branch_id"] for row in branches}
    checks["recovery_exact_suffix_250_and_unified_300"] = (
        len(prefix_ids) == 50
        and len(remaining_ids) == 250
        and [row["sequence_index"] for row in prefix["rows"]] == list(range(50))
        and [row["sequence_index"] for row in remaining] == list(range(50, 300))
        and len(set(prefix_ids + remaining_ids)) == 300
        and branch_ids == set(prefix_ids + remaining_ids)
    )
    execution_log = (output / "F5_TASK5_FAMILY_EXECUTION.log").read_text().splitlines()
    completed_log_ids = [line.split("recovery_branch_complete=", 1)[1].split(" ", 1)[0] for line in execution_log if line.startswith("recovery_branch_complete=")]
    checks["no_attempt_1_branch_rerun_and_recovery_log_exact"] = (
        completed_log_ids == remaining_ids
        and not (set(completed_log_ids) & set(prefix_ids))
        and report["attempt_1_preserved_branches"] == 50
        and report["recovery_completed_branches"] == 250
        and report["attempt_1_completed_branch_reruns"] == 0
        and execution["attempt_1_completed_branch_reruns"] == 0
    )
    evidence = output / "attempt_1_failure_evidence/oc_geometry_only-row-03-candidate-00-repeat-2.empty_tmp"
    checks["interrupted_empty_temp_preserved_isolated"] = evidence.is_dir() and not any(evidence.iterdir()) and not (output / "branches/oc_geometry_only/row-03/candidate-00/.repeat-2.tmp").exists()
    checks["recovery_forbidden_counts_zero"] = (
        report["formal_full_graph_reruns"]
        == report["critic_training_runs"]
        == report["selector_training_runs"]
        == report["generator_parameter_tuning"]
        == report["new_task_count"]
        == report["new_source_trajectory_count"]
        == report["new_candidate_family_after_result_inspection"]
        == report["attempt_1_completed_branch_reruns"]
        == 0
        and report["automatic_retry"] is False
    )
    passed = all(checks.values())
    result = {
        "schema_version": "c3g_f5_r1_independent_validation_v1",
        "status": report["status"] if passed else "F5_R1_INDEPENDENT_VALIDATION_FAILED",
        "validation_pass": passed,
        "checks": checks,
        "scientific_validation": scientific,
        "attempt_1_preserved_branches": 50,
        "recovery_completed_branches": 250,
        "unified_completed_branches": 300,
        "attempt_1_completed_branch_reruns": 0,
        "material_passport": {"origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "validate", "verification_status": "VERIFIED" if passed else "RED_FLAG"},
    }
    path = output / "F5_TASK5_FAMILY_INDEPENDENT_VALIDATION.json"
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)
    return result


if __name__ == "__main__":
    result = validate(Path(__file__).resolve().parents[1])
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["validation_pass"] else 1)
