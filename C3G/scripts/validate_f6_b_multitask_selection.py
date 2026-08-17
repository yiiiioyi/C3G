"""Independent validator for the F6-B Base-only multi-task selection hard gate."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from c3g.utils.hashing import sha256_file, sha256_json


OUT = "outputs/f6_multitask_selection"


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def canonical_manifest(root: Path, path: str) -> bool:
    manifest_path = root / path
    manifest = load(manifest_path)
    directory = manifest_path.parent
    return sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"}) == manifest["manifest_sha256"] and all((directory / name).is_file() and sha256_file(directory / name) == digest for name, digest in manifest["files_sha256"].items())


def validate(root: Path) -> dict[str, Any]:
    output = root / OUT
    protocol = load(root / "F6_B_MULTITASK_SELECTION_PROTOCOL.json")
    report = load(root / "F2_R1_T6_POSITION_BASE_SCREEN_REPORT.json")
    rows = jsonl(root / "outputs/f2_r1_t6_position_base_screen_restart_v1/F2_R1_T6_PER_EPISODE_ROWS.jsonl")
    historical = load(root / "outputs/f0_t4_base_only_task_screen_v3/F0_T4_REPORT.json")
    inventory = jsonl(output / "candidate_task_inventory.jsonl")
    qualification = load(output / "all_qualification_metrics.json")
    decision = load(output / "selection_decision.json")
    gates = protocol["qualification_gates"]
    position_inventory = [item for item in inventory if item["evidence_source"] == "F2_R1_T6_POSITION_BASE_SCREEN"]
    historical_inventory = [item for item in inventory if item["evidence_source"] == "F0_T4_BASE_ONLY_TASK_SCREEN_V3"]
    inventory_by = {(item["suite"], int(item["task_id"])): item for item in position_inventory}
    exact_rows = True
    exact_numeric = True
    for summary in report["task_summaries"]:
        key = (summary["suite"], int(summary["task_id"]))
        item = inventory_by[key]
        task_rows = [row for row in rows if (row["suite"], int(row["task_id"])) == key]
        success_ids = sorted(int(row["episode_index"]) for row in task_rows if row["terminal_success"])
        failure_ids = sorted(int(row["episode_index"]) for row in task_rows if not row["terminal_success"])
        exact_rows &= item["observed_success_init_rows"] == success_ids and item["observed_failure_init_rows"] == failure_ids and item["success_count"] == len(success_ids) and item["failure_count"] == len(failure_ids)
        numeric = {
            "base_success_rate_20_to_70_percent": gates["minimum_base_success_rate"] <= float(summary["success_rate"]) <= gates["maximum_base_success_rate"],
            "successful_init_rows_at_least_2": int(summary["success_count"]) >= gates["minimum_successful_init_rows"],
            "failure_init_rows_at_least_4": int(summary["failure_count"]) >= gates["minimum_failure_init_rows"],
        }
        exact_numeric &= item["numeric_checks"] == numeric and item["numeric_gate_pass"] == all(numeric.values())
    numeric_position = [item["candidate_key"] for item in position_inventory if item["numeric_gate_pass"]]
    reference_key = "position::libero_spatial_swap::task-05"
    checks = {
        "f6_a_gate_pass": load(root / "F6_A_INDEPENDENT_VALIDATION.json")["validation_pass"] is True,
        "selection_protocol_evidence_hashes_exact": all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in protocol["locked_evidence_sha256"].items()),
        "source_base_manifests_canonical_and_exact": canonical_manifest(root, "outputs/f2_r1_t6_position_base_screen_restart_v1/F2_R1_T6_POSITION_BASE_SCREEN_MANIFEST.json") and canonical_manifest(root, "outputs/f0_t4_base_only_task_screen_v3/F0_T4_MANIFEST.json"),
        "base_screen_only_no_candidate_outcomes": report["task_selection_used_base_only"] is True and report["candidate_generation_used"] is False and report["candidate_outcomes_available_to_selector"] is False and report["opportunity_run"] is False and historical["candidate_generation_used"] is False and historical["critic_used"] is False,
        "service_identity_same_as_task5": report["service_identity_sha256"] == historical["service_identity_sha256"] == protocol["compatible_environment_contract"]["service_identity_sha256"],
        "candidate_inventory_complete_18": len(inventory) == 18 and len(position_inventory) == len(report["task_summaries"]) == 12 and len(historical_inventory) == len(historical["task_summaries"]) == 6,
        "position_task_identity_and_outcomes_exact": bool(exact_rows) and set(inventory_by) == {(item["suite"], int(item["task_id"])) for item in report["task_summaries"]},
        "all_qualification_metrics_recomputed": bool(exact_numeric),
        "only_task5_passes_numeric_count_gate": numeric_position == [reference_key] and inventory_by[("libero_spatial_swap", 5)]["reference_task5"] is True,
        "no_eligible_new_task": qualification["numeric_eligible_new_task_count"] == qualification["fully_eligible_new_task_count"] == qualification["selected_new_task_count"] == 0 and qualification["selected_task_ids"] == [],
        "all_historical_tasks_rejected_contract_mismatch": all(item["same_task5_environment_contract"] is False and item["rejection_reasons"] == ["ENVIRONMENT_CONTRACT_MISMATCH_WITH_TASK5_POSITION_RUNTIME"] for item in historical_inventory),
        "no_posthoc_stage_or_recovery_inference": all(item["failure_stage_gate"] == item["intermediate_recovery_gate"] == "NOT_ASSESSED_AFTER_NUMERIC_GATE" for item in position_inventory if not item["numeric_gate_pass"]),
        "selection_used_no_candidate_or_generator_outcomes": qualification["selection_used_base_evidence_only"] is True and qualification["candidate_outcome_files_read"] == qualification["generator_outcome_files_read"] == 0 and all(item["candidate_outcome_fields_read"] == item["generator_outcome_fields_read"] == 0 for item in inventory),
        "blocked_hard_stop_exact": decision["status"] == qualification["status"] == "F6_MULTITASK_SELECTION_BLOCKED" and decision["actual_selected_new_tasks"] == 0 and decision["required_selected_new_tasks"] == 2 and decision["hard_stop_triggered"] is True and decision["f6_c_authorized"] is False and decision["f6_d_authorized"] is False,
        "forbidden_runs_zero_and_no_retry": qualification["simulator_runs"] == qualification["provider_requests"] == qualification["candidate_generation_runs"] == 0 and all(decision[key] == 0 for key in ("critic_training_runs", "selector_training_runs", "visual_student_training_runs", "world_model_training_runs", "generator_outcome_guided_tuning", "new_family_after_result_inspection")) and decision["automatic_retry"] is False,
    }
    manifest = load(output / "F6_B_MANIFEST.json")
    expected_files = {str(path.relative_to(output)): sha256_file(path) for path in sorted(output.rglob("*")) if path.is_file() and path.name not in {"F6_B_MANIFEST.json", "F6_B_INDEPENDENT_VALIDATION.json"}}
    checks["selection_manifest_canonical_and_files_exact"] = sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"}) == manifest["manifest_sha256"] and manifest["files_sha256"] == expected_files
    checks["all_checks_pass"] = all(checks.values())
    result = {
        "schema_version": "c3g_f6_b_independent_validation_v1",
        "status": "F6_MULTITASK_SELECTION_BLOCKED" if checks["all_checks_pass"] else "F6_B_SELECTION_VALIDATION_FAILED",
        "validation_pass": checks["all_checks_pass"],
        "checks": checks,
        "recomputed": {"numeric_position_task_ids": numeric_position, "eligible_new_task_ids": [], "selected_task_ids": []},
        "f6_c_authorized": False,
        "f6_d_authorized": False,
        "material_passport": {"origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "validate", "verification_status": "VERIFIED" if checks["all_checks_pass"] else "RED_FLAG"},
    }
    path = output / "F6_B_INDEPENDENT_VALIDATION.json"
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)
    return result


if __name__ == "__main__":
    result = validate(Path(__file__).resolve().parents[1])
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["validation_pass"] else 1)
