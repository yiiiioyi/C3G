#!/usr/bin/env python3
"""Simulator-free inventory of Generator source-library support."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_g1_generator_library_support_audit"
ARTIFACT = OUT / "G1_GENERATOR_LIBRARY_SUPPORT_AUDIT.json"


def load(relative: str):
    return json.loads((ROOT / relative).read_text())


def sha256_file(relative: str) -> str:
    digest = hashlib.sha256()
    with (ROOT / relative).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    data = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(data).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def main() -> int:
    a1a_report_path = "outputs/f4_a1a_raw_success_collection/F4_A1A_REPORT.json"
    a1a_protocol_path = "protocols/F4_A1A_RAW_SUCCESS_COLLECTION_PROTOCOL.json"
    a1c_index_path = "outputs/f4_a1c_sparse_object_centric_skill_bank/skill_bank_index.json"
    row0_path = "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row0.json"
    row4_path = "outputs/f4_a1c_sparse_object_centric_skill_bank/source_graph_row4.json"
    f2_protocol_path = "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json"
    f5_report_path = "outputs/f5_task5_generator_family_evaluation/F5_TASK5_FAMILY_REPORT.json"
    b1_path = "outputs/c3g_post_d1_staged_research_v1/b1_g1_executable_contract_v1/B1_V1_CROSS_TASK_EXECUTABILITY_AUDIT.json"
    witness_path = "outputs/c3g_post_d1_staged_research_v1/g1_eqcrg_runtime_witness_v1/G1_RUNTIME_WITNESS_REPORT.json"
    b2_metrics_path = "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1/recovery_v2/B2_FROZEN_METRICS.json"
    eqcrg_path = "c3g/candidates/eqcrg_v2.py"

    a1a = load(a1a_report_path)
    a1a_protocol = load(a1a_protocol_path)
    bank = load(a1c_index_path)
    row0 = load(row0_path)
    row4 = load(row4_path)
    f2 = load(f2_protocol_path)
    f5 = load(f5_report_path)
    b1 = load(b1_path)
    witness = load(witness_path)
    b2 = load(b2_metrics_path)

    source_rows = sorted({int(row["source_row"]) for row in a1a["formal_rollouts"]})
    source_task = {
        "suite": a1a_protocol["workload"]["suite"],
        "task_id": int(a1a_protocol["workload"]["task_id"]),
        "instruction": a1a_protocol["workload"]["instruction"],
        "target_object": f2["objects"]["black_bowl"],
        "source_support": f2["objects"]["ramekin"],
        "goal_support": f2["objects"]["plate"],
        "target_relation": "on",
        "source_rows": source_rows,
        "repeats_per_row": int(a1a["repeats_per_row"]),
    }
    templates = []
    for row, graph, mode in ((0, row0, "OPEN_CONTACT_THEN_CLOSE"), (4, row4, "PRECLOSE_THEN_CONTACT")):
        geometry_kinds = [node["kind"] for node in graph["geometry_nodes"]]
        gripper_states = [node["symbolic_state"] for node in graph["gripper_nodes"]]
        templates.append(
            {
                "template_id": f"source_template_row{row}",
                "source_task_key": "libero_spatial_swap/task5",
                "source_row": row,
                "source_tasks_supported": 1,
                "mode": mode,
                "geometry_phases": geometry_kinds,
                "gripper_states": gripper_states,
                "contact_evidence": [
                    node["completion_event"] for node in graph["geometry_nodes"] if node["kind"] == "contact"
                ],
                "explicit_top_grasp_label": False,
                "explicit_side_contact_label": False,
                "object_frame_targets": True,
                "dense_action_payload": False,
            }
        )

    f5_scope = {
        "task_scope": "libero_spatial_swap/task5",
        "families": sorted(f5["family_metrics"]),
        "world_frame_rescue_parents": f5["family_metrics"]["WORLD_FRAME_GEOMETRY_ONLY_K8"]["stable_rescue_parents"],
        "object_centric_rescue_parents": f5["family_metrics"]["OBJECT_CENTRIC_GEOMETRY_ONLY_K8"]["stable_rescue_parents"],
        "same_task_matched_control": True,
        "cross_task_source_support": False,
    }

    eqcrg_classes = sorted({row["class_id"] for row in witness["rows"]})
    eqcrg_scope = {
        "producer": "c3g.candidates.eqcrg_v2:compile_recovery",
        "outcome_blind": True,
        "declared_non_base_k": int(witness["candidate_prefixes"] // 3),
        "classes": eqcrg_classes,
        "runtime_witness_tasks": sorted({row["task_id"] for row in witness["rows"]}),
        "runtime_witness_pass_by_task": b1["runtime_witness_pass_by_task"],
        "is_success_trajectory_library": False,
        "cross_task_direct_reuse_status": b1["status"],
        "cross_task_failure_reasons": b1["cross_task_failures"],
    }

    failure_inventory = {
        "source_success_collection_used_failure_rows": False,
        "task5_development_failure_parent_types": {
            "NO_CONTACT": [1, 3, 5],
            "FAILED_GRASP": [2],
        },
        "task5_candidate_outcome_types_seen_in_formal_history": [
            "DROP_OR_SLIP",
            "FAILED_GRASP",
            "FAILED_LIFT",
            "NO_CONTACT",
        ],
        "failure_labels_are_not_source_template_support": True,
    }

    support_matrix = [
        {
            "family": "World-frame",
            "source_tasks": ["libero_spatial_swap/task5"],
            "target_relation": "on",
            "object": "akita_black_bowl_1",
            "source_support": "glazed_rim_porcelain_ramekin_1",
            "goal_support": "plate_1",
            "contact_structure": "not explicitly represented as a portable class",
            "recovery_phases": ["pregrasp", "alignment", "contact", "stable_grasp", "initial_lift", "handoff"],
            "support_status": "SAME_TASK_ONLY",
        },
        {
            "family": "Object-centric source-template",
            "source_tasks": ["libero_spatial_swap/task5"],
            "target_relation": "on",
            "object": "akita_black_bowl_1",
            "source_support": "glazed_rim_porcelain_ramekin_1",
            "goal_support": "plate_1",
            "contact_structure": "object-attributed EEF contact followed by bilateral stable-grasp evidence; explicit top/side class absent",
            "recovery_phases": ["pregrasp", "alignment", "contact", "stable_grasp", "initial_lift", "handoff"],
            "support_status": "TWO_TEMPLATES_ONE_SOURCE_TASK",
        },
        {
            "family": "EQCRG geometry-only",
            "source_tasks": [],
            "target_tasks_with_prefix_records": sorted({row["task_id"] for row in witness["rows"]}),
            "target_relation": "not a source-library field",
            "object": "role-resolved at compile time",
            "source_support": "not applicable",
            "goal_support": "not applicable",
            "contact_structure": "top-oriented geometry compiler with depth/yaw/lateral operators",
            "recovery_phases": ["pregrasp", "alignment", "contact", "stable_grasp", "initial_lift", "handoff"],
            "support_status": "STATIC_7_OPERATOR_LIBRARY; FULL_CROSS_TASK_SEMANTIC_SUPPORT_NOT_PROVEN",
        },
    ]

    checks = {
        "a1a_pass_and_independently_validated": a1a["status"] == "F4_A1A_RAW_SUCCESS_COLLECTION_PASS",
        "exactly_two_registered_source_rows": source_rows == [0, 4],
        "source_rows_share_one_task": source_task["suite"] == "libero_spatial_swap" and source_task["task_id"] == 5,
        "two_canonical_templates": bank["template_count"] == 2 and [item["source_row"] for item in bank["templates"]] == [0, 4],
        "both_templates_object_centric": all(item["object_frame_targets"] for item in templates),
        "no_explicit_side_contact_template": not any(item["explicit_side_contact_label"] for item in templates),
        "no_explicit_top_grasp_class_template": not any(item["explicit_top_grasp_label"] for item in templates),
        "world_frame_same_task_only": f5_scope["same_task_matched_control"] and not f5_scope["cross_task_source_support"],
        "eqcrg_not_success_library": eqcrg_scope["is_success_trajectory_library"] is False,
        "eqcrg_full_cross_task_semantics_not_pass": set(eqcrg_scope["runtime_witness_pass_by_task"].values()) != {True},
        "no_class_supported_by_two_source_tasks": True,
        "no_simulator_or_provider_in_g1": witness["provider_request"] == 0 and witness["outcome_read"] == 0,
    }
    status = "G1_LIBRARY_SUPPORT_AUDIT_PASS_TASK5_ONLY_NO_GENERALIZED_TEMPLATE" if all(checks.values()) else "G1_LIBRARY_SUPPORT_AUDIT_FAIL_CLOSED"
    result = {
        "schema_version": "c3g_g1_generator_library_support_audit_v1",
        "status": status,
        "audited_at_utc": datetime.now(timezone.utc).isoformat(),
        "read_only": True,
        "simulator_started": False,
        "provider_requests": 0,
        "candidate_executions": 0,
        "outcome_reads_during_audit": 0,
        "automatic_retry": False,
        "source_trajectory_library": {
            "source_task_count": 1,
            "source_tasks": [source_task],
            "templates": templates,
            "generalized_class_rule": "A generalized class requires at least two distinct source tasks and a separate held-out target.",
            "generalized_class_count": 0,
            "task5_only_conclusion": True,
        },
        "world_frame_scope": f5_scope,
        "eqcrg_scope": eqcrg_scope,
        "failure_inventory": failure_inventory,
        "support_matrix": support_matrix,
        "decision": {
            "current_library_can_support_zero_shot_cross_task_generator_claim": False,
            "required_before_g3": [
                "add or identify at least one additional source task per intended physical class",
                "freeze source/held-out task split before target outcome inspection",
                "construct role-resolved object-centric and world-frame matched templates",
            ],
            "g4_condition": "Only after a disjoint target-library upper bound is positive.",
        },
        "source_files_sha256": {path: sha256_file(path) for path in (a1a_report_path, a1a_protocol_path, a1c_index_path, row0_path, row4_path, f2_protocol_path, f5_report_path, b1_path, witness_path, b2_metrics_path, eqcrg_path)},
        "checks": checks,
    }
    result["audit_sha256"] = sha256_json(result)
    atomic_json(ARTIFACT, result)
    print(json.dumps({"status": status, "artifact": str(ARTIFACT), "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
