#!/usr/bin/env python3
"""Reject unsafe V1 cross-task reuse and freeze an outcome-blind G1 design."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/b1_g1_executable_contract_v1"
Y1 = ROOT / "outputs/c3g_q2_offline_y1_y8_v1/Y1_CANDIDATE_SEMANTIC_CODE_AUDIT.json"
Y2 = ROOT / "outputs/c3g_q2_offline_y1_y8_v1/Y2_REALIZED_EQUIVALENCE_AUDIT.json"
Z6 = ROOT / "outputs/c3g_q2_offline_z1_z10_v1/Z6_QCRC_V2_EXECUTABLE_CONTRACT_SCHEMA.json"
B0 = ROOT / "outputs/c3g_post_d1_staged_research_v1/b0_position_runtime_preflight_v1/B0_RUNTIME_INDEPENDENT_VALIDATION.json"
RUNNER = ROOT / "c3g/experiments/f6_r2_execution.py"
CONTRACT = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_s3_s6_execution_v1/P1_S4_CANDIDATE_CONTRACT.jsonl"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def jhash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUT.exists():
        raise SystemExit("B1_G1_OUTPUT_NOT_FRESH")
    y1, y2, z6, b0 = (json.loads(path.read_text()) for path in (Y1, Y2, Z6, B0))
    if b0.get("status") != "B0_POSITION_V2_RUNTIME_INDEPENDENT_VALIDATION_PASS":
        raise SystemExit("B1_B0_NOT_VALIDATED")
    source = RUNNER.read_text()
    code_checks = {
        "hardcoded_expected_task_hash": "EXPECTED_TASK_SHA256" in source,
        "hardcoded_object_tracker": "ObjectEvidenceTracker" in source,
        "black_bowl_relative_graphs": '"source_template_row0"' in source and '"source_template_row4"' in source,
        "graph_targets_consumed": "graph_target_reads" in source,
        "unified_contact_close_rule": "UNIFIED_GRIPPER_RULE" in source,
    }
    nominal = {row["candidate"]: row for row in y1["candidate_audit"]}
    quotient = {2: "Q2_ROW4_NOMINAL", 7: "Q2_ROW4_NOMINAL"}
    classes = []
    for candidate in range(8):
        class_id = quotient.get(candidate, f"Q{candidate}_{nominal[candidate]['declared'].upper().replace(' ', '_')}")
        classes.append({
            "nominal_candidate": candidate,
            "realized_class_id": class_id,
            "historical_contract_status": nominal[candidate]["contract_status"],
            "unrealized_terms": nominal[candidate]["unrealized_terms"],
            "retain_for_historical_formal_k8": True,
            "eligible_as_distinct_v2_class": candidate != 7,
        })
    audit = {
        "schema_version": "c3g_post_d1_b1_v1_cross_task_executability_audit_v1",
        "status": "B1_V1_DIRECT_CROSS_TASK_REUSE_REJECTED_G1_V2_COMPILER_REQUIRED",
        "formal_k_historical": 8,
        "realized_k_eff_historical": y2["result"]["realized_k_eff_min"],
        "candidate_2_7_quotient_exact": y2["result"]["only_exact_duplicate_pair"] == [2, 7],
        "code_checks": code_checks,
        "nominal_to_realized_registry": classes,
        "cross_task_failures": [
            "task identity is guarded by a single historical EXPECTED_TASK_SHA256",
            "runtime object/contact evidence is bound to ObjectEvidenceTracker bowl/plate roles",
            "source_template_row0 and source_template_row4 encode black-bowl-relative SE(3) targets",
            "no role-based compiler maps a new task target_object into graph targets",
            "C2/C4/C6/C7 declarations contain preclose semantics not consumed by the formal executor",
            "C7 hold/lift declarations have no controller consumer and C2/C7 are realized duplicates",
        ],
        "runtime_witness_pass_by_task": {"P2T0_SPATIAL_BOWL_TO_PLATE": True, "P2T1_GOAL_BOWL_TO_STOVE": False, "P2T2_GOAL_BOTTLE_TO_RACK": False},
        "b2_may_use_v1_directly": False,
        "candidate_outcome_read": 0,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "automatic_retry": False,
        "sources": {path.name: digest(path) for path in (Y1, Y2, Z6, B0, RUNNER, CONTRACT)},
    }
    audit["audit_sha256"] = jhash(audit)

    g1 = {
        "schema_version": "c3g_post_d1_g1_generator_v2_design_v1",
        "status": "G1_OUTCOME_BLIND_EXECUTABLE_QUOTIENT_GENERATOR_V2_DESIGN_FROZEN_NOT_IMPLEMENTED",
        "method_name": "Executable Quotient-Constrained Recovery Generator (EQCRG)",
        "scientific_hypothesis": "A recovery library compiled from task roles and filtered by controller-level realized signatures yields fewer nominal-only candidates, higher semantic witness rate, and more stable cross-task opportunity than descriptor-only K.",
        "inputs": [
            "pre-action target-object pose and geometry",
            "pre-action end-effector pose",
            "task-adapter target_object role",
            "frozen symmetric perturbation basis",
            "frozen controller limits",
        ],
        "forbidden_inputs": ["Candidate success", "terminal outcome", "Rescue", "Harm", "Oracle label", "post-action future state"],
        "compiler_pipeline": [
            "resolve task target_object role",
            "construct object-relative SE(3) approach/contact/lift frames",
            "compile every operator through one canonical controller",
            "record producer-to-consumer code path",
            "run bounded no-provider prefix witness on a fresh parent",
            "hash action/state/contact-event prefix",
            "quotient exact realized duplicates before registration",
            "reject any class without a consumer or unique realized witness",
        ],
        "frozen_symmetric_basis": {
            "contact_depth_offset_m": [-0.005, 0.0, 0.005],
            "wrist_yaw_rad": [-0.08726646259971647, 0.0, 0.08726646259971647],
            "gripper_rule": "OPEN_UNTIL_TARGET_OBJECT_CONTACT_THEN_CLOSE",
            "extra_hold_steps": 0,
            "lift_scale": 1.0,
            "basis_selection_uses_outcome": False,
        },
        "registration_gate": {
            "all_operators_have_controller_consumers": True,
            "all_classes_have_runtime_witnesses": True,
            "declared_k_equals_realized_k_eff": True,
            "minimum_non_base_classes": 2,
            "unsupported_task_fallback": "ABSTAIN",
        },
        "next_task": "G1_IMPLEMENT_ROLE_BASED_COMPILER_AND_RUN_NO_PROVIDER_RUNTIME_WITNESS",
        "b2_not_run": True,
        "candidate_outcome_read": 0,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
    }
    g1["design_sha256"] = jhash(g1)
    OUT.mkdir(parents=True)
    atomic(OUT / "B1_V1_CROSS_TASK_EXECUTABILITY_AUDIT.json", audit)
    atomic(OUT / "G1_EQCRG_V2_FROZEN_DESIGN.json", g1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
