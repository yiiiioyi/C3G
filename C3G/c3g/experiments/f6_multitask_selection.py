"""Execute the F6-B Base-evidence-only multi-task selection hard gate."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from c3g.experiments.f5_task5_family_protocol import atomic_json, atomic_jsonl
from c3g.utils.hashing import sha256_file, sha256_json


PROTOCOL = "F6_B_MULTITASK_SELECTION_PROTOCOL.json"
OUT = "outputs/f6_multitask_selection"
BLOCKED = "F6_MULTITASK_SELECTION_BLOCKED"
PASS = "F6_MULTITASK_SELECTION_PASS"


class F6SelectionError(RuntimeError):
    pass


def load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def _numeric_checks(summary: Mapping[str, Any], gates: Mapping[str, Any]) -> dict[str, bool]:
    return {
        "base_success_rate_20_to_70_percent": gates["minimum_base_success_rate"] <= float(summary["success_rate"]) <= gates["maximum_base_success_rate"],
        "successful_init_rows_at_least_2": int(summary["success_count"]) >= gates["minimum_successful_init_rows"],
        "failure_init_rows_at_least_4": int(summary["failure_count"]) >= gates["minimum_failure_init_rows"],
    }


def _position_inventory(protocol: Mapping[str, Any], report: Mapping[str, Any], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    gates = protocol["qualification_gates"]
    reference = protocol["task5_reference"]
    result = []
    for summary in report["task_summaries"]:
        task_rows = [row for row in rows if row["suite"] == summary["suite"] and int(row["task_id"]) == int(summary["task_id"])]
        successes = sorted(int(row["episode_index"]) for row in task_rows if row["terminal_success"])
        failures = sorted(int(row["episode_index"]) for row in task_rows if not row["terminal_success"])
        numeric = _numeric_checks(summary, gates)
        numeric_pass = all(numeric.values())
        reference_task = summary["suite"] == reference["suite"] and int(summary["task_id"]) == int(reference["task_id"])
        rejection = []
        if reference_task:
            rejection.append("REFERENCE_TASK5_NOT_A_NEW_TASK")
        rejection.extend(name.upper() for name, passed in numeric.items() if not passed)
        # The old Base screen records only a generic simulator contact signal, not object-attributed stage labels.
        # No new task reaches this downstream gate, so the missing label is reported without post-hoc inference.
        stage_status = "NOT_ASSESSED_AFTER_NUMERIC_GATE"
        recovery_status = "NOT_ASSESSED_AFTER_NUMERIC_GATE"
        if numeric_pass:
            stage_status = "BASE_SCREEN_HAS_GENERIC_CONTACT_SIGNAL_ONLY_NO_OBJECT_ATTRIBUTED_APPROACH_CONTACT_GRASP_LABEL"
            recovery_status = "BASE_SCREEN_HAS_NO_VERIFIED_INTERMEDIATE_RECOVERY_PARENT"
            if not reference_task:
                rejection.extend(["FAILURE_STAGE_EVIDENCE_INSUFFICIENT", "INTERMEDIATE_RECOVERY_EVIDENCE_INSUFFICIENT"])
        preferred = gates["preferred_minimum_base_success_rate"] <= float(summary["success_rate"]) <= gates["preferred_maximum_base_success_rate"]
        result.append({
            "schema_version": "c3g_f6_b_candidate_task_inventory_v1",
            "evidence_source": "F2_R1_T6_POSITION_BASE_SCREEN",
            "candidate_key": f"position::{summary['suite']}::task-{int(summary['task_id']):02d}",
            "suite": summary["suite"],
            "task_id": int(summary["task_id"]),
            "task_instruction": summary["task_instruction"],
            "task_definition_identity_sha256": summary["task_definition_identity_sha256"],
            "same_task5_policy_checkpoint": report["service_identity_sha256"] == protocol["compatible_environment_contract"]["service_identity_sha256"],
            "same_task5_environment_contract": summary["suite"] in protocol["compatible_environment_contract"]["suite_names"],
            "base_episode_count": len(task_rows),
            "observed_success_init_rows": successes,
            "observed_failure_init_rows": failures,
            "screening_row_outcome_count_authority": "one registered deterministic Base rollout per distinct init row; F6-C repeat verification not inferred",
            "success_count": int(summary["success_count"]),
            "failure_count": int(summary["failure_count"]),
            "base_success_rate": float(summary["success_rate"]),
            "preferred_success_rate": preferred,
            "numeric_checks": numeric,
            "numeric_gate_pass": numeric_pass,
            "generic_contact_signal_failure_count": sum(bool(row["failure_signals"]["contact_present"]) for row in task_rows if not row["terminal_success"]),
            "failure_stage_gate": stage_status,
            "intermediate_recovery_gate": recovery_status,
            "candidate_outcome_fields_read": 0,
            "generator_outcome_fields_read": 0,
            "reference_task5": reference_task,
            "selected": False,
            "rejection_reasons": rejection,
        })
    return result


def _historical_inventory(protocol: Mapping[str, Any], report: Mapping[str, Any]) -> list[dict[str, Any]]:
    return [{
        "schema_version": "c3g_f6_b_candidate_task_inventory_v1",
        "evidence_source": "F0_T4_BASE_ONLY_TASK_SCREEN_V3",
        "candidate_key": f"historical::libero_spatial::task-{int(summary['task_id']):02d}",
        "suite": "libero_spatial",
        "task_id": int(summary["task_id"]),
        "task_instruction": summary["task_instruction"],
        "task_definition_identity_sha256": None,
        "same_task5_policy_checkpoint": report["service_identity_sha256"] == protocol["compatible_environment_contract"]["service_identity_sha256"],
        "same_task5_environment_contract": False,
        "base_episode_count": int(summary["parent_count"]),
        "observed_success_init_rows": None,
        "observed_failure_init_rows": None,
        "screening_row_outcome_count_authority": "historical inventory only",
        "success_count": int(summary["success_count"]),
        "failure_count": int(summary["failure_count"]),
        "base_success_rate": float(summary["success_rate"]),
        "preferred_success_rate": False,
        "numeric_checks": None,
        "numeric_gate_pass": False,
        "generic_contact_signal_failure_count": None,
        "failure_stage_gate": "NOT_ASSESSED_ENVIRONMENT_CONTRACT_MISMATCH",
        "intermediate_recovery_gate": "NOT_ASSESSED_ENVIRONMENT_CONTRACT_MISMATCH",
        "candidate_outcome_fields_read": 0,
        "generator_outcome_fields_read": 0,
        "reference_task5": False,
        "selected": False,
        "rejection_reasons": [protocol["historical_base_screen_policy"]["rejection_reason"]],
    } for summary in report["task_summaries"]]


def run(root: Path) -> dict[str, Any]:
    protocol = load(root / PROTOCOL)
    if not all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in protocol["locked_evidence_sha256"].items()):
        raise F6SelectionError("locked Base selection evidence drift")
    output = root / OUT
    if output.exists():
        raise F6SelectionError("F6-B output is not fresh")
    output.mkdir(parents=True)
    position_report = load(root / "F2_R1_T6_POSITION_BASE_SCREEN_REPORT.json")
    position_rows = load_jsonl(root / "outputs/f2_r1_t6_position_base_screen_restart_v1/F2_R1_T6_PER_EPISODE_ROWS.jsonl")
    historical_report = load(root / "outputs/f0_t4_base_only_task_screen_v3/F0_T4_REPORT.json")
    inventory = _position_inventory(protocol, position_report, position_rows) + _historical_inventory(protocol, historical_report)
    compatible = [row for row in inventory if row["same_task5_environment_contract"]]
    new_tasks = [row for row in compatible if not row["reference_task5"]]
    numeric_eligible = [row for row in new_tasks if row["numeric_gate_pass"]]
    fully_eligible = [row for row in numeric_eligible if not row["rejection_reasons"]]
    selected = fully_eligible[:2]
    for item in inventory:
        item["selected"] = item["candidate_key"] in {row["candidate_key"] for row in selected}
    status = PASS if len(selected) >= protocol["qualification_gates"]["minimum_selected_new_tasks"] else BLOCKED
    atomic_jsonl(output / "candidate_task_inventory.jsonl", inventory)
    qualification = {
        "schema_version": "c3g_f6_b_qualification_report_v1",
        "status": status,
        "inventory_entry_count": len(inventory),
        "compatible_position_task_count": len(compatible),
        "new_compatible_task_count": len(new_tasks),
        "numeric_eligible_new_task_count": len(numeric_eligible),
        "fully_eligible_new_task_count": len(fully_eligible),
        "selected_new_task_count": len(selected),
        "numeric_eligible_new_task_ids": [row["candidate_key"] for row in numeric_eligible],
        "selected_task_ids": [row["candidate_key"] for row in selected],
        "rejected_task_ids_and_reasons": {row["candidate_key"]: row["rejection_reasons"] for row in inventory if not row["selected"]},
        "qualification_gates": protocol["qualification_gates"],
        "selection_used_base_evidence_only": True,
        "candidate_outcome_files_read": 0,
        "generator_outcome_files_read": 0,
        "candidate_generation_runs": 0,
        "simulator_runs": 0,
        "provider_requests": 0,
    }
    atomic_json(output / "all_qualification_metrics.json", qualification)
    decision = {
        "schema_version": "c3g_f6_b_selection_decision_v1",
        "status": status,
        "selected_task_ids": qualification["selected_task_ids"],
        "required_selected_new_tasks": 2,
        "actual_selected_new_tasks": len(selected),
        "hard_stop_triggered": status == BLOCKED,
        "f6_c_authorized": status == PASS,
        "f6_d_authorized": False,
        "reason": "FEWER_THAN_TWO_NEW_TASKS_SATISFY_FROZEN_BASE_SELECTION_GATES" if status == BLOCKED else "TWO_NEW_TASKS_SELECTED",
        "automatic_retry": False,
        "critic_training_runs": 0,
        "selector_training_runs": 0,
        "visual_student_training_runs": 0,
        "world_model_training_runs": 0,
        "generator_outcome_guided_tuning": 0,
        "new_family_after_result_inspection": 0,
    }
    atomic_json(output / "selection_decision.json", decision)
    atomic_json(output / "selection_evidence_hashes.json", protocol["locked_evidence_sha256"])
    report_md = (
        "# F6-B Multi-task Selection\n\n"
        f"Status: `{status}`\n\n"
        f"Compatible new tasks: {len(new_tasks)}; numeric-eligible: {len(numeric_eligible)}; fully eligible: {len(fully_eligible)}; selected: {len(selected)}/2.\n\n"
        "Selection used only frozen Base-screen evidence. Candidate/Generator outcomes, simulation, provider requests, Critic and Selector runs are zero.\n"
    )
    (output / "F6_B_SELECTION_REPORT.md").write_text(report_md)
    excluded = {"F6_B_MANIFEST.json", "F6_B_INDEPENDENT_VALIDATION.json"}
    files = {str(path.relative_to(output)): sha256_file(path) for path in sorted(output.rglob("*")) if path.is_file() and path.name not in excluded}
    manifest = {"schema_version": "c3g_f6_b_selection_manifest_v1", "status": status, "files_sha256": files, "excluded_self_and_independent_validation": sorted(excluded)}
    manifest["manifest_sha256"] = sha256_json(manifest)
    atomic_json(output / "F6_B_MANIFEST.json", manifest)
    return decision


if __name__ == "__main__":
    print(json.dumps(run(Path(__file__).resolve().parents[2]), sort_keys=True))
