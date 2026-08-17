#!/usr/bin/env python3
"""Independent validation for World completion acceptance without rerun."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
FAILED = OUT / "c2_versioned_launcher_runs/.world-recovery-v2-20260720.failed"
ATTEMPT = "c2_world_completion_acceptance_independent_validation_v1"
RESULT_NAME = "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_INDEPENDENT_VALIDATION.json"
ROUTE_NAME = "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_ROUTE.json"
WORLD = "WORLD_FRAME_GEOMETRY_K8"
PARENTS = [31, 26, 9, 19, 18, 28]
SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
STABLE_FIELDS = ("terminal_success", "termination_reason", "final_environment_timestep", "maximum_reached_stage", "failure_type", "action_sequence_hash", "intervention_steps_executed", "continuation_duration")
EXPECTED_FILES = {
    "world_completion": "4cfaffe23bda2df8adb8e7388abb9dc420559a3d4315c10f70a37ba01d5808cc",
    "world_rows": "b8e9a614bc6a52699554ad5295097cd1527da9ce8e2f5754f3d4acb17152860c",
    "launcher": "b97defa60fe5c4555a646daf50f848b159f6e909a91de705237db2c121965fd7",
    "stdout": "081c3896f552193d48e8a0e9534ae75df6a48c9e4493d52e6481cdda8e16360c",
    "stderr": "1e6a3495700e88d6bb4d876b69db5162e243ea955d0d045ee010a176f1a3be73",
    "recovery_lock": "daf6487544dbbf09893d6ee9e9c963749f8dedceb575da04185df38dd4f50f01",
    "attempt_1_failure": "be8f793242e67c5e045763154cf8dc491a262dc378544b7a048d4f4aca96cf80",
}


def h(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def f(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024): digest.update(chunk)
    return digest.hexdigest()


def j(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict): raise TypeError(f"object required: {path}")
    return value


def jl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def main() -> None:
    final, temporary = OUT / ATTEMPT, OUT / f".{ATTEMPT}.tmp"
    route_path, route_tmp = OUT / ROUTE_NAME, OUT / f".{ROUTE_NAME}.tmp"
    if final.exists() or temporary.exists() or route_path.exists() or route_tmp.exists(): raise RuntimeError("acceptance validation/route paths must be fresh")
    lock_path = OUT / "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_LOCK.json"
    lock = j(lock_path); completion = j(OUT / "c2_world_completion.json"); launcher = j(FAILED / "launcher.json")
    stdout = (FAILED / "stdout.log").read_text(encoding="utf-8"); stderr = (FAILED / "stderr.log").read_text(encoding="utf-8")
    mapping_rows = jl(OUT / "candidate_family_mapping.jsonl")
    mapping = {(int(row["canonical_row"]), int(row["candidate_index"])): row for row in mapping_rows if row["split"] == "discovery" and row["family_id"] == WORLD}
    checks: dict[str, bool] = {}
    checks["acceptance_lock_self_and_source_exact"] = lock["lock_sha256"] == h({k: v for k, v in lock.items() if k != "lock_sha256"}) and lock["source_sha256"]["scripts/validate_f6_r2_c2_world_completion_acceptance.py"] == f(Path(__file__))
    checks["registered_artifact_hashes_exact"] = (
        f(OUT / "c2_world_completion.json") == EXPECTED_FILES["world_completion"]
        and f(OUT / "c2_world_branch_rows.jsonl") == EXPECTED_FILES["world_rows"]
        and f(FAILED / "launcher.json") == EXPECTED_FILES["launcher"] and f(FAILED / "stdout.log") == EXPECTED_FILES["stdout"] and f(FAILED / "stderr.log") == EXPECTED_FILES["stderr"]
        and f(OUT / "F6_R2_C2_WORLD_RECOVERY_ATTEMPT_2_LOCK.json") == EXPECTED_FILES["recovery_lock"] and f(OUT / "F6_R2_C2_WORLD_ATTEMPT_1_FAILURE_LOCK.json") == EXPECTED_FILES["attempt_1_failure"]
    )
    stdout_lines = [line for line in stdout.splitlines() if line.strip()]
    allowed_prefixes = ("[robosuite WARNING]", "Local assets not found.", "Assets already downloaded at ")
    stdout_exact = bool(stdout_lines) and stdout_lines[-1] == "F6_R2_C2_WORLD_COMPLETE" and all(line.startswith(allowed_prefixes) for line in stdout_lines[:-1])
    checks["python_runner_atomic_completion_exact"] = stdout_exact and completion["status"] == "F6_R2_C2_WORLD_COMPLETE" and completion["completion_sha256"] == h({k: v for k, v in completion.items() if k != "completion_sha256"}) and completion["branch_rows_sha256"] == f(OUT / "c2_world_branch_rows.jsonl")
    checks["cleanup_only_exit_signature_exact"] = launcher["exit_code"] == 1 and launcher["completed_branch_count"] == 144 and launcher["operation"] == "c2_world_recovery" and "kill:" in stderr and "No such process" in stderr and not any(token in stdout + stderr for token in ("Traceback", "ValueError", "RuntimeError"))
    checks["completion_inventory_exact"] = completion["formal_branch_rows"] == 144 and completion["base_reuse_rows"] == 18 and completion["new_simulator_branches"] == 126 and completion["preserved_prefix_rows"] == 3 and completion["rerun_prefix_rows"] == 0 and completion["recovery_from_failed_attempt"] is True and completion["automatic_retry"] is False
    checks["mapping_exact"] = f(OUT / "candidate_family_mapping.jsonl") == "1aebc276dd94331d82983d56373b68fb6b36e222d20b112380d104f06b8a277d" and set(mapping) == {(parent, candidate) for parent in PARENTS for candidate in range(8)}
    expected = {(parent, candidate, repeat) for parent in PARENTS for candidate in range(8) for repeat in range(3)}
    actual: set[tuple[int, int, int]] = set(); summaries: list[dict[str, Any]] = []
    manifest_exact = identity_exact = runtime_exact = reuse_exact = isolation_exact = True
    for parent, candidate, repeat in sorted(expected):
        directory = OUT / f"branches/world/row-{parent:02d}/candidate-{candidate:02d}/repeat-{repeat}"
        if not directory.is_dir(): continue
        summary = j(directory / "branch_summary.json"); manifest = j(directory / "branch_manifest.json"); steps = jl(directory / "step_rows.jsonl"); providers = jl(directory / "provider_rows.jsonl")
        actual.add((parent, candidate, repeat)); summaries.append(summary)
        manifest_exact &= manifest["manifest_sha256"] == h({k: v for k, v in manifest.items() if k != "manifest_sha256"}) and all(f(directory / name) == value for name, value in manifest["files_sha256"].items())
        coordinate = mapping[(parent, candidate)]
        identity_exact &= summary["family_id"] == WORLD and summary["canonical_row"] == parent and summary["candidate_index"] == candidate and summary["repeat"] == repeat and summary["mapping_coordinate_sha256"] == coordinate["coordinate_sha256"] and summary["service_identity_sha256"] == SERVICE and summary["service_identity_drift"] is False and summary["automatic_retry"] is False and summary["locked_geometry_test"] is False and (summary["termination_reason"] == "SUCCESS") == bool(summary["terminal_success"])
        if candidate == 0:
            source_path = ROOT / summary["source_branch_summary_path"]
            reuse_exact &= summary["base_evidence_reused"] is True and summary["simulator_reset_count"] == summary["simulator_step_count"] == summary["provider_request_count"] == 0 and not steps and not providers and f(source_path) == summary["source_branch_summary_sha256"]
        else:
            runtime_exact &= summary["base_evidence_reused"] is False and summary["simulator_reset_count"] == 1 and summary["simulator_step_count"] == len(steps) and summary["provider_request_count"] == len(providers) and summary["post_terminal_env_step_count"] == summary["post_terminal_provider_request_count"] == 0 and all(row["identity_sha256"] == SERVICE for row in providers)
            intervention = [row for row in steps if row["phase"] == "family_intervention"]
            isolation_exact &= summary["action_path_object_pose_reads"] == summary["action_path_graph_target_reads"] == 0 and summary["action_path_source_world_target_reads"] == len(intervention) and all(not row["action_path_isolation"]["object_pose_read"] and not row["action_path_isolation"]["graph_target_read"] and row["action_path_isolation"]["source_world_target_read"] for row in intervention)
    checks["formal_world_cartesian_product_exact"] = actual == expected and len(summaries) == 144
    checks["branch_manifests_and_raw_files_exact"] = manifest_exact
    checks["branch_mapping_service_terminal_exact"] = identity_exact
    checks["reuse_18_exact_no_simulator"] = reuse_exact and sum(row["base_evidence_reused"] for row in summaries) == 18
    checks["new_126_runtime_counts_exact"] = runtime_exact and sum(not row["base_evidence_reused"] for row in summaries) == 126
    checks["world_action_path_isolation_exact"] = isolation_exact
    row_file = jl(OUT / "c2_world_branch_rows.jsonl"); checks["formal_report_matches_branch_summaries"] = len(row_file) == 144 and {row["branch_id"]: row for row in row_file} == {row["branch_id"]: row for row in summaries}
    grouped: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for row in summaries: grouped[(int(row["canonical_row"]), int(row["candidate_index"]))].append(row)
    stable = success = 0; rescue: set[int] = set()
    for (parent, candidate), rows in grouped.items():
        rows.sort(key=lambda row: int(row["repeat"])); exact = all(len({json.dumps(row[field], sort_keys=True) for row in rows}) == 1 for field in STABLE_FIELDS)
        pair_stable = len(rows) == 3 and [row["repeat"] for row in rows] == [0, 1, 2] and exact; pair_success = pair_stable and all(row["terminal_success"] for row in rows)
        stable += pair_stable; success += pair_success
        if pair_success and candidate != 0: rescue.add(parent)
    checks["stable_metrics_exact"] = stable == 48 and success == 25 and rescue == set(PARENTS) and sum(row["terminal_success"] for row in summaries) == completion["terminal_success_branches"] == 75
    failures = Counter(row["failure_type"] for row in summaries if not row["terminal_success"])
    checks["scientific_integrity_failures_zero"] = failures["INFRASTRUCTURE_FAILURE"] == failures["POLICY_ACTION_REJECTION"] == 0 and all(row["post_terminal_env_step_count"] == row["post_terminal_provider_request_count"] == 0 for row in summaries)
    checks["completion_totals_recomputed"] = sum(row["simulator_reset_count"] for row in summaries) == completion["simulator_resets"] == 126 and sum(row["simulator_step_count"] for row in summaries) == completion["simulator_steps"] == 33156 and sum(row["provider_request_count"] for row in summaries) == completion["provider_requests"] == 2241
    supervisor = (ROOT / "scripts/supervise_f6_r2_c2_world_then_residual.py").read_text(encoding="utf-8")
    checks["supervisor_specific_fix_frozen"] = f(ROOT / "scripts/supervise_f6_r2_c2_world_then_residual.py") == lock["source_sha256"]["scripts/supervise_f6_r2_c2_world_then_residual.py"] and all(token in supervisor for token in ("cleanup_exit_is_specific", "world_cleanup_exit_accepted", "WORLD_ACCEPTANCE_ROUTE", "--allow-old-residual", "WORLD_ACCEPTED_NO_RERUN_OLD_RESIDUAL_AUTHORIZED_NOT_RUN"))
    checks["world_no_rerun_and_later_stages_zero"] = completion["rerun_prefix_rows"] == 0 and not any((OUT / name).exists() for name in ("c2_residual_branch_rows.jsonl", "c2_residual_completion.json", "discovery_aggregate.json", "d_calibration_branch_rows.jsonl", "calibration_aggregate.json")) and not any((OUT / f"branches/{slug}").exists() for slug in ("residual", "locked"))
    passed = all(checks.values())
    result = {"schema_version": "c3g_f6_r2_c2_world_completion_acceptance_independent_validation_v1", "status": "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_INDEPENDENT_VALIDATION_PASS" if passed else "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_INDEPENDENT_VALIDATION_FAIL", "created_at_utc": datetime.now(timezone.utc).isoformat(), "checks": checks, "passed_check_count": sum(checks.values()), "total_check_count": len(checks), "world_metrics": {"formal_branches": 144, "new_simulator_branches": 126, "reuse_branches": 18, "terminal_success_branches": 75, "stable_candidate_pairs": 48, "stable_successful_pairs": 25, "stable_rescue_geometries": 6, "opportunity_at_8": 1.0}, "execution_boundary": {"world_rerun": 0, "old_residual": 0, "calibration": 0, "locked_geometry": 0, "critic": 0, "selector": 0}, "validator_imports_world_runner_or_supervisor": False, "automatic_retry": False}
    result["validation_sha256"] = h(result)
    temporary.mkdir(parents=True)
    try:
        (temporary / RESULT_NAME).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
        (temporary / "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_INDEPENDENT_VALIDATION.md").write_text(f"# World completion acceptance\n\nStatus: `{result['status']}`. Checks: {result['passed_check_count']}/{result['total_check_count']}. World is accepted without rerun; Old Residual remains authorized and not run.\n")
        files = {path.name: f(path) for path in sorted(temporary.iterdir())}
        manifest = {"schema_version": "c3g_f6_r2_c2_world_completion_acceptance_validation_manifest_v1", "status": result["status"], "files_sha256": files, "acceptance_lock_sha256": f(lock_path), "validator_source_sha256": f(Path(__file__)), "automatic_retry": False}; manifest["manifest_sha256"] = h(manifest)
        (temporary / "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_VALIDATION_MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n"); temporary.replace(final)
    except Exception:
        failed = OUT / f".{ATTEMPT}.failed"
        if temporary.exists() and not failed.exists(): temporary.replace(failed)
        raise
    if not passed:
        print(result["status"], result["passed_check_count"], result["total_check_count"]); raise SystemExit(1)
    route = {"schema_version": "c3g_f6_r2_c2_world_completion_acceptance_route_v1", "status": "WORLD_ACCEPTED_NO_RERUN / OLD_RESIDUAL_AUTHORIZED_NOT_RUN", "world": "WORLD_ACCEPTED_NO_RERUN", "old_residual": "OLD_RESIDUAL_AUTHORIZED_NOT_RUN", "world_formal_branches": "144/144", "world_rerun_branches": 0, "acceptance_validation": "PASS", "acceptance_validation_artifact": (final / RESULT_NAME).relative_to(ROOT).as_posix(), "acceptance_validation_sha256": f(final / RESULT_NAME), "calibration": "NOT_AUTHORIZED", "locked_geometry": "NOT_AUTHORIZED", "critic": "NOT_AUTHORIZED", "selector": "NOT_AUTHORIZED", "next_authorized_action": "RUN_OLD_RESIDUAL_ONLY_IN_A_SEPARATE_TASK", "automatic_retry": False}; route["route_sha256"] = h(route)
    route_tmp.write_text(json.dumps(route, indent=2, sort_keys=True) + "\n"); route_tmp.replace(route_path)
    print(result["status"], result["passed_check_count"], result["total_check_count"], route["status"])


if __name__ == "__main__": main()
