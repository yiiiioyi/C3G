#!/usr/bin/env python3
"""Independent raw-artifact validation of OLD_TEMPORAL_RESIDUAL_K8."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
NAME = "c2_old_residual_independent_validation_v1"
FAMILY = "OLD_TEMPORAL_RESIDUAL_K8"
PARENTS = [31, 26, 9, 19, 18, 28]
SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
STABLE = ("terminal_success", "termination_reason", "final_environment_timestep", "maximum_reached_stage", "failure_type", "action_sequence_hash", "intervention_steps_executed", "continuation_duration")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def obj(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def action_hash(step_rows: list[dict[str, Any]]) -> str:
    value = np.ascontiguousarray(np.asarray([row["environment_action"] for row in step_rows], dtype=np.float64), dtype=np.float64)
    result = hashlib.sha256(); result.update(str(value.shape).encode("ascii")); result.update(value.tobytes())
    return result.hexdigest()


def main() -> None:
    final, temporary = OUT / NAME, OUT / f".{NAME}.tmp"
    if final.exists() or temporary.exists():
        raise RuntimeError("Residual validation path must be fresh")
    t0 = obj(OUT / "c2_old_residual_t0_v1/F6_R2_C2_OLD_RESIDUAL_T0_EVIDENCE_LOCK.json")
    mapping_rows = rows(OUT / "candidate_family_mapping.jsonl")
    mapping = {(row["canonical_row"], row["candidate_index"]): row for row in mapping_rows if row["family_id"] == FAMILY and row["split"] == "discovery"}
    actual = set(); branch_rows = []
    manifest_exact = identity_exact = action_exact = runtime_exact = isolation_exact = True
    for parent in PARENTS:
        for candidate in range(8):
            coordinate = mapping[(parent, candidate)]
            for repeat in range(3):
                directory = OUT / f"branches/residual/row-{parent:02d}/candidate-{candidate:02d}/repeat-{repeat}"
                summary = obj(directory / "branch_summary.json"); manifest = obj(directory / "branch_manifest.json")
                step_rows, provider_rows = rows(directory / "step_rows.jsonl"), rows(directory / "provider_rows.jsonl")
                actual.add((parent, candidate, repeat)); branch_rows.append(summary)
                manifest_exact &= manifest["manifest_sha256"] == canonical({key: value for key, value in manifest.items() if key != "manifest_sha256"}) and all(digest(directory / name) == value for name, value in manifest["files_sha256"].items())
                identity_exact &= summary["family_id"] == FAMILY and summary["canonical_row"] == parent and summary["candidate_index"] == candidate and summary["repeat"] == repeat and summary["mapping_coordinate_sha256"] == coordinate["coordinate_sha256"] and summary["service_identity_sha256"] == SERVICE and not summary["service_identity_drift"] and not summary["automatic_retry"] and (summary["termination_reason"] == "SUCCESS") == bool(summary["terminal_success"])
                if candidate == 0:
                    source = obj(ROOT / summary["source_branch_summary_path"])
                    action_exact &= summary["action_sequence_hash"] == source["action_sequence_hash"]
                    runtime_exact &= summary["base_evidence_reused"] and summary["simulator_reset_count"] == summary["simulator_step_count"] == summary["provider_request_count"] == 0 and not step_rows and not provider_rows and digest(ROOT / summary["source_branch_summary_path"]) == summary["source_branch_summary_sha256"]
                else:
                    action_exact &= summary["action_sequence_hash"] == action_hash(step_rows)
                    runtime_exact &= not summary["base_evidence_reused"] and summary["simulator_reset_count"] == 1 and summary["simulator_step_count"] == len(step_rows) and summary["provider_request_count"] == len(provider_rows) and summary["post_terminal_env_step_count"] == summary["post_terminal_provider_request_count"] == 0 and all(row["identity_sha256"] == SERVICE for row in provider_rows)
                    intervention = [row for row in step_rows if row["phase"] == "family_intervention"]
                    isolation_exact &= summary["action_path_object_pose_reads"] == summary["action_path_graph_target_reads"] == summary["action_path_source_world_target_reads"] == 0 and all(row["action_path_isolation"].get("old_temporal_residual") is True and not row["action_path_isolation"]["object_pose_read"] and not row["action_path_isolation"]["graph_target_read"] and not row["action_path_isolation"]["source_world_target_read"] for row in intervention)
    grouped: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for row in branch_rows:
        grouped[(row["canonical_row"], row["candidate_index"])].append(row)
    successful = set(); stable_count = 0; per_parent = {}
    for coordinate, repeats in grouped.items():
        repeats.sort(key=lambda row: row["repeat"])
        stable = len(repeats) == 3 and [row["repeat"] for row in repeats] == [0, 1, 2] and all(len({json.dumps(row[field], sort_keys=True) for row in repeats}) == 1 for field in STABLE)
        stable_count += int(stable)
        if stable and all(row["terminal_success"] for row in repeats): successful.add(coordinate)
    for parent in PARENTS:
        per_parent[str(parent)] = sorted(candidate for row, candidate in successful if row == parent)
    rescue = sorted({parent for parent, candidate in successful if candidate > 0})
    completion = obj(OUT / "c2_residual_completion.json")
    report_rows = rows(OUT / "c2_residual_branch_rows.jsonl")
    launcher_dirs = [path for path in (OUT / "c2_versioned_launcher_runs").iterdir() if path.name in {"residual-v1-20260721", ".residual-v1-20260721.failed"}]
    launcher_exact = len(launcher_dirs) == 1
    classification = "UNRESOLVED_LAUNCHER_FAILURE"
    if launcher_exact:
        launcher_dir = launcher_dirs[0]; launcher = obj(launcher_dir / "launcher.json"); stdout = (launcher_dir / "stdout.log").read_text(); stderr = (launcher_dir / "stderr.log").read_text()
        clean_exit = launcher["exit_code"] == 0 and not stderr.strip()
        cleanup_exit = launcher["exit_code"] == 1 and re.fullmatch(r"/usr/bin/xvfb-run: line \d+: kill: \(\d+\) - No such process\n?", stderr) is not None
        scientific = stdout.splitlines()[-1:] == ["F6_R2_C2_RESIDUAL_COMPLETE"] and "Traceback" not in stdout + stderr and completion["formal_branch_rows"] == 144 and manifest_exact and identity_exact and runtime_exact
        if scientific and clean_exit: classification = "LAUNCHER_AND_SCIENTIFIC_PASS"
        elif scientific and cleanup_exit and (OUT / "c2_residual_completion.json").stat().st_mtime < (launcher_dir / "stderr.log").stat().st_mtime: classification = "KNOWN_XVFB_CLEANUP_FALSE_FAILURE"
    metrics = {"formal_branches": len(branch_rows), "new_simulator_branches": sum(not row["base_evidence_reused"] for row in branch_rows), "reuse_branches": sum(row["base_evidence_reused"] for row in branch_rows), "stable_candidate_pairs": stable_count, "stable_successful_pairs": len(successful), "stable_rescue_geometries": len(rescue), "rescue_geometry_rows": rescue, "terminal_success_branches": sum(row["terminal_success"] for row in branch_rows), "opportunity_at_8": len(rescue) / 6, "successful_candidates_by_parent": per_parent, "infrastructure_failures": sum(row["failure_type"] == "INFRASTRUCTURE_FAILURE" for row in branch_rows), "action_rejections": sum(row["failure_type"] == "POLICY_ACTION_REJECTION" for row in branch_rows), "post_terminal_violations": sum(bool(row["post_terminal_env_step_count"] or row["post_terminal_provider_request_count"]) for row in branch_rows), "failure_mechanisms": dict(Counter(str(row["failure_type"]) for row in branch_rows if not row["terminal_success"]))}
    checks = {"formal_cartesian_144_exact": actual == {(parent, candidate, repeat) for parent in PARENTS for candidate in range(8) for repeat in range(3)}, "new_126_reuse_18_exact": metrics["new_simulator_branches"] == 126 and metrics["reuse_branches"] == 18, "branch_manifests_exact": manifest_exact, "identities_exact": identity_exact, "candidate_action_hashes_exact": action_exact, "runtime_and_post_terminal_exact": runtime_exact, "residual_action_path_isolation_exact": isolation_exact, "all_48_pairs_stable": stable_count == 48, "infrastructure_rejection_postterminal_zero": metrics["infrastructure_failures"] == metrics["action_rejections"] == metrics["post_terminal_violations"] == 0, "phase_report_exact": len(report_rows) == 144 and completion["formal_branch_rows"] == 144 and completion["new_simulator_branches"] == 126 and completion["base_reuse_rows"] == 18 and completion["branch_rows_sha256"] == digest(OUT / "c2_residual_branch_rows.jsonl"), "launcher_scientific_completion_accepted": classification in {"LAUNCHER_AND_SCIENTIFIC_PASS", "KNOWN_XVFB_CLEANUP_FALSE_FAILURE"}, "world_immutable": t0["authority"]["world_tree_sha256"] == canonical([{"path": item.relative_to(OUT / "branches/world").as_posix(), "sha256": digest(item)} for item in sorted((OUT / "branches/world").rglob("*")) if item.is_file()]), "later_stages_zero": not (OUT / "d_calibration_branch_rows.jsonl").exists() and not (OUT / "branches/locked").exists()}
    status = "F6_R2_C2_OLD_RESIDUAL_INDEPENDENT_VALIDATION_PASS" if all(checks.values()) else "F6_R2_C2_OLD_RESIDUAL_INDEPENDENT_VALIDATION_FAIL"
    result = {"schema_version": "c3g_f6_r2_c2_old_residual_independent_validation_v1", "status": status, "created_at_utc": datetime.now(timezone.utc).isoformat(), "checks": checks, "passed_check_count": sum(checks.values()), "total_check_count": len(checks), "metrics": metrics, "launcher_classification": classification, "validator_imports_runner_aggregate_or_route": False, "execution_counts": {"world_rerun": 0, "old_residual_formal": 144, "old_residual_new": 126, "old_residual_reuse": 18, "calibration": 0, "locked_geometry": 0, "critic": 0, "selector": 0, "generator_tuning": 0, "bank_mutation": 0}, "automatic_retry": False}
    result["validation_sha256"] = canonical(result)
    temporary.mkdir(parents=True)
    (temporary / "F6_R2_C2_OLD_RESIDUAL_INDEPENDENT_VALIDATION.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    (temporary / "F6_R2_C2_OLD_RESIDUAL_COMPLETION.json").write_text(json.dumps({"status": "F6_R2_C2_OLD_RESIDUAL_COMPLETE", "metrics": metrics, "launcher_classification": classification, "completion_sha256": digest(OUT / "c2_residual_completion.json"), "branch_rows_sha256": digest(OUT / "c2_residual_branch_rows.jsonl"), "automatic_retry": False}, indent=2, sort_keys=True) + "\n")
    (temporary / "F6_R2_C2_OLD_RESIDUAL_REPORT.md").write_text(f"# Old Temporal Residual completion\n\nStatus: `{status}`. Formal/new/reuse: 144/126/18. Stable successful pairs: {len(successful)}/48; rescue geometries: {len(rescue)}/6; terminal successes: {metrics['terminal_success_branches']}/144.\n")
    files = {path.name: digest(path) for path in sorted(temporary.iterdir())}
    manifest = {"schema_version": "c3g_f6_r2_c2_old_residual_manifest_v1", "status": status, "files_sha256": files}
    manifest["manifest_sha256"] = canonical(manifest)
    (temporary / "F6_R2_C2_OLD_RESIDUAL_MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    temporary.replace(final)
    print(status, f"{sum(checks.values())}/{len(checks)}", metrics)
    if not all(checks.values()): raise SystemExit(1)


if __name__ == "__main__":
    main()
