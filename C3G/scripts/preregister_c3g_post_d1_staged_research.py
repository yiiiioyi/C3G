#!/usr/bin/env python3
"""Publish the Post-D1 evidence lock, staged protocol, and authorization status."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/a0_evidence_protocol_lock"
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S4 = P1 / "p1_r6r2_s4_s6_formal_execution_v1"
D01 = P1 / "p1_q2_d0_d1_baseline_separability_v1"

SOURCES = {
    "task_tree": ROOT / "C3G_POST_D1_EXPERIMENT_TASK_TREE.md",
    "authorization": ROOT / "C3G_POST_D1_STAGED_AUTONOMOUS_AUTHORIZATION.md",
    "s4_completion": S4 / "P1_S4_COMPLETION_INDEPENDENT_VALIDATION.json",
    "s5_metrics": S4 / "P1_S5_FROZEN_METRICS.json",
    "s5_effective_k": S4 / "P1_S5_REALIZED_EFFECTIVE_K_AUDIT.json",
    "s6_route": S4 / "P1_S6_FROZEN_SELECTOR_OR_BASELINE.json",
    "s6_independent": S4 / "P1_S6_INDEPENDENT_RECOMPUTATION.json",
    "s6_post_publication": S4 / "P1_S6_POST_PUBLICATION_AUDIT.json",
    "d0_protocol": D01 / "Q2_D0_D1_PROTOCOL.json",
    "d0_report": D01 / "Q2_D0_FULL_BASELINE_AUDIT.json",
    "d0_independent": D01 / "Q2_D0_INDEPENDENT_VALIDATION.json",
    "d1_report": D01 / "Q2_D1_C1_C6_SEPARABILITY_REPORT.json",
    "d1_status": D01 / "Q2_D1_STATUS.json",
    "d1_independent": D01 / "Q2_D1_INDEPENDENT_VALIDATION.json",
    "y1_semantic_audit": ROOT / "outputs/c3g_q2_offline_y1_y8_v1/Y1_CANDIDATE_SEMANTIC_CODE_AUDIT.json",
    "y2_equivalence_audit": ROOT / "outputs/c3g_q2_offline_y1_y8_v1/Y2_REALIZED_EQUIVALENCE_AUDIT.json",
    "y5_task_selection": ROOT / "outputs/c3g_q2_offline_y1_y8_v1/Y5_THREE_TASK_STATIC_SELECTION.json",
    "z6_contract_schema": ROOT / "outputs/c3g_q2_offline_z1_z10_v1/Z6_QCRC_V2_EXECUTABLE_CONTRACT_SCHEMA.json",
    "z8_task_registry": ROOT / "outputs/c3g_q2_offline_z1_z10_v1/Z8_THREE_TASK_ADAPTER_REGISTRY.json",
    "idea_spark_terminal": ROOT / "ideaspark_run/c3g-event-certified-handoff/phase_3_failed.md",
}


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise SystemExit(f"POST_D1_SOURCE_NOT_OBJECT:{path}")
    return value


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def expect_status(name: str, expected: str) -> dict:
    value = read_json(SOURCES[name])
    if value.get("status") != expected:
        raise SystemExit(f"POST_D1_STATUS_MISMATCH:{name}:{value.get('status')}")
    return value


def main() -> int:
    if OUT.exists():
        raise SystemExit("POST_D1_A0_OUTPUT_NOT_FRESH")
    missing = [str(path) for path in SOURCES.values() if not path.is_file()]
    if missing:
        raise SystemExit("POST_D1_SOURCE_MISSING:" + ",".join(missing))

    expect_status("s4_completion", "P1_S4_1296_COMPLETION_INDEPENDENT_VALIDATION_PASS")
    expect_status("s5_metrics", "P1_S5_FROZEN_METRICS_PUBLISHED")
    expect_status("s6_post_publication", "P1_S6_POST_PUBLICATION_AUDIT_PASS")
    d0 = expect_status(
        "d0_report",
        "D0_FULL_BASELINE_AUDIT_COMPLETE_C1_STRONGEST_FIXED_C1_C6_ORACLE_PAIR_EXPLORATORY",
    )
    expect_status("d0_independent", "Q2_D0_INDEPENDENT_VALIDATION_PASS")
    d1 = expect_status("d1_report", "Q2_D1_C1_C6_SEPARABILITY_DIAGNOSTIC_COMPLETE")
    d1_status = expect_status(
        "d1_status", "D1_C1_C6_NOT_SEPARABLE_STOP_RISK_CONTRACT_AND_108_COHORT"
    )
    expect_status("d1_independent", "Q2_D1_INDEPENDENT_VALIDATION_PASS")
    expect_status(
        "y1_semantic_audit",
        "Y1_CANDIDATE_SEMANTIC_CODE_AUDIT_COMPLETE_SEMANTIC_CONTRACT_GAPS_FOUND",
    )
    expect_status(
        "y2_equivalence_audit",
        "Y2_REALIZED_EQUIVALENCE_RECOMPUTED_K8_TO_K7_C2_C7_ONLY_DUPLICATE",
    )
    expect_status(
        "y5_task_selection", "Y5_THREE_TASKS_STATICALLY_SELECTED_RUNTIME_COMPATIBILITY_NOT_VALIDATED"
    )
    expect_status("z6_contract_schema", "Z6_SCHEMA_FROZEN_DESIGN_ONLY")
    tasks = expect_status(
        "z8_task_registry", "Z8_STATIC_ADAPTER_REGISTRY_FROZEN_RUNTIME_NOT_VALIDATED"
    )

    if d0.get("strongest_fixed") != {"candidate_id": 1, "parents": 54, "success_parents": 51}:
        raise SystemExit("POST_D1_D0_STRONGEST_FIXED_MISMATCH")
    if d1.get("label_counts") != {"c6_harm_vs_c1": 7, "c6_rescue_over_c1": 3, "tie": 44}:
        raise SystemExit("POST_D1_D1_LABEL_COUNTS_MISMATCH")
    if d1_status.get("risk_contract_derivation_authorized") is not False:
        raise SystemExit("POST_D1_OLD_RISK_CONTRACT_NOT_FALSE")
    if d1_status.get("cohort_108_authorized") is not False:
        raise SystemExit("POST_D1_OLD_108_NOT_FALSE")
    if len(tasks.get("tasks", [])) != 3:
        raise SystemExit("POST_D1_TASK_REGISTRY_NOT_THREE")

    terminal_text = SOURCES["idea_spark_terminal"].read_text()
    for marker in ("Attempt 1", "Attempt 2", "Final attempt", "All three candidate audits returned `abandon`"):
        if marker not in terminal_text:
            raise SystemExit(f"POST_D1_IDEA_SPARK_TERMINAL_INCOMPLETE:{marker}")

    inventory = {
        name: {"path": str(path.relative_to(ROOT)), "sha256": sha256_file(path)}
        for name, path in sorted(SOURCES.items())
    }
    evidence = {
        "schema_version": "c3g_post_d1_a0_evidence_lock_v1",
        "status": "POST_D1_A0_AUTHORITATIVE_EVIDENCE_LOCKED",
        "attempt": 1,
        "fresh_output_precondition": True,
        "facts": {
            "s4_formal_branches": "1296/1296",
            "published_s6_preserved": True,
            "d0_strongest_fixed": {"candidate_id": 1, "success_parents": 51, "parents": 54},
            "c1_vs_c2": d0["candidate_1_vs_candidate_2"],
            "c6_vs_c1": d0["candidate_1_vs_candidate_6"],
            "c1_c6_opportunity_only": d0["best_size_2_opportunity"],
            "d1_label_counts": d1["label_counts"],
            "d1_old_risk_contract_authorized": False,
            "d1_old_108_cohort_authorized": False,
            "formal_k": 8,
            "historical_realized_k_eff": 7,
            "candidate_2_7_duplicate": True,
            "semantic_contract_gaps_preserved": True,
            "registered_tasks": [row["task_id"] for row in tasks["tasks"]],
            "task_runtime_compatibility_validated": False,
            "idea_spark_abandoned_candidates": 3,
        },
        "source_inventory": inventory,
        "counters": {
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "candidate_execution": 0,
            "calibration": 0,
            "locked": 0,
            "automatic_retry": 0,
        },
    }
    evidence["evidence_lock_sha256"] = sha256_json(evidence)

    protocol = {
        "schema_version": "c3g_post_d1_staged_protocol_v1",
        "status": "POST_D1_A1_A3_STAGED_PROTOCOL_FROZEN",
        "material_passport": {
            "origin_skill": "academic-research-suite/experiment-agent",
            "origin_mode": "run",
            "origin_date": "2026-08-02",
            "verification_status": "UNVERIFIED",
            "version_label": "post_d1_staged_v1",
        },
        "primary_reference": "Candidate1",
        "historical_reference": "Candidate2",
        "opportunity_only_pair": [1, 6],
        "selector_methods": [
            "S1_FROZEN_POLICY_INTERNAL_EVIDENCE",
            "S2_OUTCOME_BLIND_BOUNDED_DIAGNOSTIC_PROBE",
            "S3_OUTCOME_BLIND_GENERATOR_V2_OPPORTUNITY_REDESIGN",
        ],
        "automatic_scientific_routing": {
            "s1_pass": "D_RISK_CONTRACT",
            "s1_fail": "S2_FRESH_PILOT",
            "s2_pass": "D2_RISK_CONTRACT",
            "s2_fail": "S3_FRESH_PILOT",
            "s3_pass": "D3_RISK_CONTRACT",
            "s3_fail": "CLOSE_SELECTOR_CONTINUE_CROSS_TASK_AUDIT",
        },
        "infrastructure_rule": "hard stop affected execution; preserve scene; automatic retry false",
        "workload_caps": {
            "b2": 144,
            "b3": 1296,
            "s2_pilot": 144,
            "s3_pilot": 144,
            "e": 810,
            "f": 1620,
        },
        "next_authorized_stages": ["B0_B1_RUNTIME_CONTRACT_AUDIT", "C0_SIGNAL_ACCESS_AUDIT"],
        "forbidden": [
            "delete_or_overwrite_negative_evidence",
            "automatic_retry",
            "branch_random_split",
            "repeat_as_independent_sample",
            "outcome_or_future_selector_feature",
            "locked_outcome_method_mutation",
            "unbounded_same_cohort_model_search",
            "oracle_union_as_deployable_selector",
            "automatic_workload_expansion",
        ],
        "source_evidence_lock_sha256": evidence["evidence_lock_sha256"],
        "authorization_markdown_sha256": inventory["authorization"]["sha256"],
        "task_tree_markdown_sha256": inventory["task_tree"]["sha256"],
        "counters": dict(evidence["counters"]),
    }
    protocol["protocol_sha256"] = sha256_json(protocol)

    OUT.mkdir(parents=True)
    evidence_path = OUT / "POST_D1_A0_EVIDENCE_LOCK.json"
    protocol_path = OUT / "POST_D1_STAGED_PROTOCOL.json"
    atomic_json(evidence_path, evidence)
    atomic_json(protocol_path, protocol)

    status = {
        "schema_version": "c3g_post_d1_a0_a3_status_v1",
        "status": "POST_D1_A0_A3_PASS_B0_B1_C0_AUTHORIZED",
        "evidence_file_sha256": sha256_file(evidence_path),
        "protocol_file_sha256": sha256_file(protocol_path),
        "next_stages": protocol["next_authorized_stages"],
        "formal_execution_started": False,
        "scientific_outcome_generated": False,
        "automatic_retry": False,
    }
    status["status_sha256"] = sha256_json(status)
    atomic_json(OUT / "POST_D1_A0_A3_STATUS.json", status)
    print(status["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
