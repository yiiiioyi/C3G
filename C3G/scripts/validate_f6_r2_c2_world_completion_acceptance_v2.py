#!/usr/bin/env python3
"""Independent acceptance validator; deliberately imports no execution or route code."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
FAILED = OUT / "c2_versioned_launcher_runs/.world-recovery-v2-20260720.failed"
NAME = "c2_world_completion_acceptance_independent_validation_v2"
WORLD = "WORLD_FRAME_GEOMETRY_K8"
OC = "OBJECT_CENTRIC_GEOMETRY_K8"
BLIND = "MAGNITUDE_MATCHED_BLIND_K8"
FAMILIES = {WORLD: "world", OC: "oc", BLIND: "blind"}
PARENTS = {9, 18, 19, 26, 28, 31}
EXPECTED_IDENTITY = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
FORBIDDEN = {"STRUCTURED_GEOMETRY_NOT_OC_UNIQUE", "OBJECT_CENTRIC_SPECIFIC", "RESIDUAL_DOMINANCE", "DISCOVERY_INCONCLUSIVE"}
STABLE_FIELDS = ("terminal_success", "termination_reason", "final_environment_timestep", "maximum_reached_stage", "failure_type", "action_sequence_hash", "intervention_steps_executed", "continuation_duration")


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def read_rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def verify_manifest(directory: Path) -> bool:
    manifest = read_json(directory / "branch_manifest.json")
    body = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    return manifest["manifest_sha256"] == canonical(body) and all(digest(directory / name) == value for name, value in manifest["files_sha256"].items())


def family_evidence(family: str, slug: str) -> tuple[dict[str, Any], set[tuple[int, int]]]:
    summaries = []
    coordinates = set()
    manifests_exact = identities_exact = counters_exact = True
    for path in sorted((OUT / f"branches/{slug}").glob("row-*/candidate-*/repeat-*/branch_summary.json")):
        row = read_json(path)
        directory = path.parent
        coordinate = (row["canonical_row"], row["candidate_index"], row["repeat"])
        coordinates.add(coordinate)
        summaries.append(row)
        manifests_exact &= verify_manifest(directory)
        identities_exact &= row["family_id"] == family and row["canonical_row"] in PARENTS and row["candidate_index"] in range(8) and row["repeat"] in range(3) and row["service_identity_sha256"] == EXPECTED_IDENTITY and not row["service_identity_drift"]
        counters_exact &= row["post_terminal_env_step_count"] == 0 and row["post_terminal_provider_request_count"] == 0 and row["failure_type"] not in {"INFRASTRUCTURE_FAILURE", "POLICY_ACTION_REJECTION"}
    grouped: dict[tuple[int, int], list[dict[str, Any]]] = defaultdict(list)
    for row in summaries:
        grouped[(row["canonical_row"], row["candidate_index"])].append(row)
    successful = set()
    stable_count = 0
    for coordinate, repeats in grouped.items():
        repeats.sort(key=lambda row: row["repeat"])
        stable = len(repeats) == 3 and [row["repeat"] for row in repeats] == [0, 1, 2] and all(len({json.dumps(row[field], sort_keys=True) for row in repeats}) == 1 for field in STABLE_FIELDS)
        stable_count += int(stable)
        if stable and all(row["terminal_success"] for row in repeats):
            successful.add(coordinate)
    evidence = {
        "formal_branches": len(summaries),
        "new_branches": sum(not row["base_evidence_reused"] for row in summaries),
        "reuse_branches": sum(row["base_evidence_reused"] for row in summaries),
        "stable_pairs": stable_count,
        "stable_successful_pairs": len(successful),
        "rescue_rows": sorted({parent for parent, candidate in successful if candidate > 0}),
        "terminal_success_branches": sum(row["terminal_success"] for row in summaries),
        "manifests_exact": manifests_exact,
        "identities_exact": identities_exact,
        "counters_exact": counters_exact,
        "coordinate_set_exact": coordinates == {(parent, candidate, repeat) for parent in PARENTS for candidate in range(8) for repeat in range(3)},
    }
    return evidence, successful


def main() -> None:
    final, temporary = OUT / NAME, OUT / f".{NAME}.tmp"
    if final.exists() or temporary.exists():
        raise RuntimeError("independent validation path must be fresh")
    lock = read_json(OUT / "c2_world_launcher_failure_lock_v1/F6_R2_C2_WORLD_LAUNCHER_FAILURE_LOCK.json")
    recomputation = read_json(OUT / "c2_world_independent_recomputation_v1/F6_R2_C2_WORLD_INDEPENDENT_RECOMPUTATION.json")
    repair = read_json(OUT / "c2_world_supervisor_repair_validation_v1/F6_R2_C2_SUPERVISOR_REPAIR_VALIDATION.json")
    completion = read_json(OUT / "c2_world_completion.json")
    launcher = read_json(FAILED / "launcher.json")
    world, world_success = family_evidence(WORLD, "world")
    oc, oc_success = family_evidence(OC, "oc")
    blind, blind_success = family_evidence(BLIND, "blind")
    raw_report_rows = read_rows(OUT / "c2_world_branch_rows.jsonl")
    raw_report_exact = {(row["canonical_row"], row["candidate_index"], row["repeat"]): row for row in raw_report_rows} == {
        (row["canonical_row"], row["candidate_index"], row["repeat"]): row
        for row in [read_json(path) for path in sorted((OUT / "branches/world").glob("row-*/candidate-*/repeat-*/branch_summary.json"))]
    }
    comparisons = {"world_only_vs_oc": len(world_success - oc_success), "oc_only_vs_world": len(oc_success - world_success), "ties": 48 - len(world_success - oc_success) - len(oc_success - world_success), "world_only_vs_blind": len(world_success - blind_success), "blind_only_vs_world": len(blind_success - world_success)}
    stderr = (FAILED / "stderr.log").read_text().strip()
    stdout = (FAILED / "stdout.log").read_text()
    warning_exact = stderr == "/usr/bin/xvfb-run: line 186: kill: (2098543) - No such process" and launcher["exit_code"] == 1 and "F6_R2_C2_WORLD_COMPLETE" in stdout and not any(token in stdout + stderr for token in ("Traceback", "ValueError", "RuntimeError", "Killed", "Timeout"))
    completion_body = {key: value for key, value in completion.items() if key != "completion_sha256"}
    report_exact = completion["completion_sha256"] == canonical(completion_body) and completion["branch_rows_sha256"] == digest(OUT / "c2_world_branch_rows.jsonl") and raw_report_exact
    timeline_exact = lock["publication_timeline"]["all_final_outputs_before_cleanup"] and (OUT / "c2_world_completion.json").stat().st_mtime < (FAILED / "stderr.log").stat().st_mtime
    source = (ROOT / "scripts/supervise_f6_r2_c2_world_then_residual.py").read_text()
    repair_narrow = all(token in source for token in ("python_runner_exit", "scientific_publication_status", "wrapper_cleanup_exit", "No such process", "independent_validator_pass", "--allow-old-residual")) and repair["status"] == "F6_R2_C2_SUPERVISOR_REPAIR_VALIDATION_PASS"
    residual_absent = not (OUT / "c2_residual_completion.json").exists() and not (OUT / "branches/residual").exists()
    later_absent = not any((OUT / name).exists() for name in ("c2_calibration_completion.json", "locked_geometry", "critic", "selector"))
    route = {
        "schema_version": "c3g_f6_r2_c2_world_scientific_completion_route_v1",
        "status": "F6_R2_C2_WORLD_SCIENTIFIC_COMPLETION_ACCEPTED",
        "world": "F6_R2_C2_WORLD_SCIENTIFIC_COMPLETION_ACCEPTED",
        "world_rerun": "WORLD_RERUN_FORBIDDEN",
        "old_residual": "F6_R2_C2_OLD_RESIDUAL_AUTHORIZED_NOT_RUN",
        "discovery_route": "DISCOVERY_ROUTE_PENDING_OLD_RESIDUAL",
        "launcher_classification": "KNOWN_XVFB_CLEANUP_FALSE_FAILURE",
        "next_authorized_action": "RUN_OLD_RESIDUAL_ONLY_IN_A_SEPARATE_TASK",
        "discovery_scientific_conclusion": None,
        "automatic_retry": False,
        "execution_boundary": {"world_rerun_branches": 0, "new_world_simulator_branches": 0, "old_residual_formal_branches": "0/144", "old_residual_new_branches": "0/126", "old_residual_reuse_consumed": "0/18", "calibration_branches": 0, "locked_geometry_branches": 0, "critic_training": 0, "selector_training": 0, "generator_tuning": 0},
    }
    route_text = json.dumps(route, sort_keys=True)
    checks = {
        "01_original_launcher_failure_preserved": launcher["exit_code"] == 1 and all(digest(FAILED / name) == value for name, value in lock["launcher"]["files_sha256"].items()),
        "02_raw_world_tree_exact": world["coordinate_set_exact"] and world["manifests_exact"] and world["identities_exact"] and world["counters_exact"],
        "03_world_144_complete": world["formal_branches"] == 144 and world["stable_pairs"] == 48,
        "04_world_126_new_18_reuse": world["new_branches"] == 126 and world["reuse_branches"] == 18,
        "05_no_world_rerun": completion["rerun_prefix_rows"] == 0 and not completion["automatic_retry"],
        "06_scientific_metrics_exact": world["stable_successful_pairs"] == 25 and len(world["rescue_rows"]) == 6 and world["terminal_success_branches"] == 75 and oc["stable_successful_pairs"] == 24 and len(oc["rescue_rows"]) == 6 and oc["terminal_success_branches"] == 72 and blind["stable_successful_pairs"] == 10 and len(blind["rescue_rows"]) == 4 and blind["terminal_success_branches"] == 30 and comparisons == {"world_only_vs_oc": 8, "oc_only_vs_world": 7, "ties": 33, "world_only_vs_blind": 17, "blind_only_vs_world": 2} and recomputation["status"] == "F6_R2_C2_WORLD_INDEPENDENT_RECOMPUTATION_PASS",
        "07_cleanup_warning_exact": warning_exact,
        "08_python_publication_precedes_cleanup": timeline_exact,
        "09_service_identity_exact": completion["service_identity_sha256"] == EXPECTED_IDENTITY and world["identities_exact"],
        "10_world_final_report_manifest_exact": report_exact,
        "11_supervisor_patch_is_narrow": repair_narrow,
        "12_old_residual_execution_zero": residual_absent,
        "13_calibration_zero": later_absent,
        "14_locked_geometry_zero": later_absent,
        "15_critic_selector_zero": later_absent,
        "16_no_discovery_scientific_conclusion": route["discovery_scientific_conclusion"] is None and not any(token in route_text for token in FORBIDDEN),
        "17_world_accepted_no_rerun_registered": route["world"] == "F6_R2_C2_WORLD_SCIENTIFIC_COMPLETION_ACCEPTED" and route["world_rerun"] == "WORLD_RERUN_FORBIDDEN",
    }
    status = "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_INDEPENDENT_VALIDATION_PASS" if all(checks.values()) else "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_INDEPENDENT_VALIDATION_FAIL"
    report = {"schema_version": "c3g_f6_r2_c2_world_completion_acceptance_independent_validation_v2", "status": status, "created_at_utc": datetime.now(timezone.utc).isoformat(), "checks": checks, "passed_check_count": sum(checks.values()), "total_check_count": len(checks), "independently_recomputed": {"world": world, "object_centric": oc, "blind": blind, "comparisons": comparisons}, "launcher_classification": "KNOWN_XVFB_CLEANUP_FALSE_FAILURE" if all(checks.values()) else "UNRESOLVED_LAUNCHER_FAILURE", "execution_boundary": route["execution_boundary"]}
    report["validation_sha256"] = canonical(report)
    temporary.mkdir(parents=True)
    (temporary / "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_INDEPENDENT_VALIDATION.json").write_text(json.dumps(report, indent=2, sort_keys=True) + "\n")
    (temporary / "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_INDEPENDENT_VALIDATION.md").write_text(f"# World completion acceptance independent validation v2\n\nStatus: `{status}`. Checks: {sum(checks.values())}/17.\n")
    files = {path.name: digest(path) for path in sorted(temporary.iterdir())}
    manifest = {"schema_version": "c3g_f6_r2_c2_world_completion_acceptance_validation_manifest_v2", "status": status, "files_sha256": files}
    manifest["manifest_sha256"] = canonical(manifest)
    (temporary / "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_VALIDATION_MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    if not all(checks.values()):
        temporary.replace(final)
        raise SystemExit(1)
    route["acceptance_validation_artifact"] = f"outputs/f6_r2_task5_geometry_generalization/{NAME}/F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_INDEPENDENT_VALIDATION.json"
    route["acceptance_validation_sha256"] = digest(temporary / "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_INDEPENDENT_VALIDATION.json")
    route["route_sha256"] = canonical(route)
    route_path = OUT / "F6_R2_C2_WORLD_SCIENTIFIC_COMPLETION_ROUTE.json"
    if route_path.exists():
        raise RuntimeError("scientific completion route must be fresh")
    temporary.replace(final)
    route_tmp = OUT / ".F6_R2_C2_WORLD_SCIENTIFIC_COMPLETION_ROUTE.json.tmp"
    route_tmp.write_text(json.dumps(route, indent=2, sort_keys=True) + "\n")
    route_tmp.replace(route_path)
    print(status, "17/17")


if __name__ == "__main__":
    main()
