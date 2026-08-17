#!/usr/bin/env python3
"""Formal, read-only P0-3 realized-semantics audit.

The audit reconciles the frozen G3-C V2 protocol/report with the exact source
path that generated its runtime witness.  It deliberately separates a
declaration producer from an executor binding and from a semantic-distinct
runtime witness; merely calling a shared geometry controller is not evidence
that a CONTACT_ORDER declaration was consumed.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_phase0_followup_v1"
OUTPUT = OUT / "P0_3_REALIZED_SEMANTICS_V3.json"
REGISTRY = ROOT / "outputs/c3g_g2_recovery_class_template_registry/G2_RECOVERY_CLASS_TEMPLATE_REGISTRY.json"
PROTOCOL = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v2/G3_CONTACT_ORDER_GENERATOR_AUDIT_PROTOCOL_V2.json"
REPORT = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v2/G3_CONTACT_ORDER_GENERATOR_AUDIT_REPORT_V2.json"
SOURCE_FILES = (
    ROOT / "scripts/run_c3g_g3_contact_order_generator_audit_v1.py",
    ROOT / "scripts/run_c3g_g3_contact_order_generator_audit_v2.py",
    ROOT / "c3g/candidates/eqcrg_v2.py",
    ROOT / "c3g/experiments/f4_task5_generator.py",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def stable_hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def rows_for(report: dict[str, Any], declaration_id: str) -> list[dict[str, Any]]:
    return [row for row in report["rows"] if row.get("declaration_id") == declaration_id]


def main() -> None:
    if OUTPUT.exists():
        raise SystemExit("P0_3_V3_OUTPUT_NOT_FRESH")
    if not all(path.is_file() for path in (REGISTRY, PROTOCOL, REPORT, *SOURCE_FILES)):
        raise SystemExit("P0_3_V3_INPUT_MISSING")

    registry = json.loads(REGISTRY.read_text())
    protocol = json.loads(PROTOCOL.read_text())
    report = json.loads(REPORT.read_text())
    classes = [item["class_id"] for item in registry["class_registry"]]
    declarations = {item["declaration_id"]: item for item in protocol["declarations"]}
    source_template_ids = ("SOURCE_TEMPLATE_TASK4", "SOURCE_TEMPLATE_TASK5")
    geometry_nominal = declarations["GEOMETRY_NOMINAL"]
    runner_text = SOURCE_FILES[0].read_text()
    source_hashes = {str(path.relative_to(ROOT)): sha256_file(path) for path in SOURCE_FILES}
    shared_nominal_binding = all(
        declarations[name]["execution_operator_id"] == geometry_nominal["execution_operator_id"]
        for name in source_template_ids
    )
    fixed_witness_grippers = "zip((0, 2, 5), (-1.0, -1.0, 1.0))" in runner_text
    declaration_mode_binding = "declaration[\"mode\"]" in runner_text or "semantic_token" in runner_text and "PRECLOSE" in runner_text
    source_rows = [row for name in source_template_ids for row in rows_for(report, name)]
    nominal_rows = rows_for(report, "GEOMETRY_NOMINAL")
    source_nominal_witness_equal = sorted(
        (row["task_key"], row["action_prefix_sha256"], row["target_sha256"])
        for row in source_rows
    ) == sorted(
        (row["task_key"], row["action_prefix_sha256"], row["target_sha256"])
        for row in nominal_rows
        for _ in source_template_ids
    )
    report_witness_complete = len(report.get("rows", [])) == 36 and all(
        row.get("runtime_witness", {}).get("controller_consumer_invoked") is True
        and row.get("candidate_execution") is False
        and row.get("env_steps") == 0
        and row.get("provider_request") == 0
        and row.get("target_outcome_read") == 0
        for row in report.get("rows", [])
    )

    geometry_distinct: dict[str, bool] = {}
    for declaration_id in ("GEOMETRY_DEPTH_NEG", "GEOMETRY_DEPTH_POS", "GEOMETRY_YAW_NEG", "GEOMETRY_YAW_POS", "GEOMETRY_LATERAL_NEG", "GEOMETRY_LATERAL_POS"):
        geometry_distinct[declaration_id] = all(
            row["action_prefix_sha256"] != nominal["action_prefix_sha256"]
            for row, nominal in zip(rows_for(report, declaration_id), nominal_rows)
        )

    matrix = [
        {
            "class_id": "CONTACT_ORDER",
            "producer": "source-template declarations",
            "producer_present": True,
            "executor_semantic_binding": False,
            "runtime_witness_present": report_witness_complete,
            "witness_semantically_distinct": False,
            "evidence": {
                "source_template_bound_to_geometry_nominal": shared_nominal_binding,
                "witness_uses_fixed_gripper_sequence": fixed_witness_grippers,
                "witness_consumes_declaration_mode": declaration_mode_binding,
                "source_template_equals_geometry_nominal": source_nominal_witness_equal,
            },
            "decision": "BLOCKED_NO_INDEPENDENT_CONTACT_ORDER_EXECUTION_WITNESS",
        },
        {
            "class_id": "DEPTH_OFFSET",
            "producer": "EQ_DEPTH_NEG/EQ_DEPTH_POS",
            "producer_present": True,
            "executor_semantic_binding": True,
            "runtime_witness_present": report_witness_complete,
            "witness_semantically_distinct": geometry_distinct["GEOMETRY_DEPTH_NEG"] and geometry_distinct["GEOMETRY_DEPTH_POS"],
            "decision": "GEOMETRY_OPERATOR_ONLY_SOURCE_SUPPORT_NOT_ESTABLISHED",
        },
        {
            "class_id": "WRIST_ORIENTATION_OFFSET",
            "producer": "EQ_YAW_NEG/EQ_YAW_POS",
            "producer_present": True,
            "executor_semantic_binding": True,
            "runtime_witness_present": report_witness_complete,
            "witness_semantically_distinct": geometry_distinct["GEOMETRY_YAW_NEG"] and geometry_distinct["GEOMETRY_YAW_POS"],
            "decision": "GEOMETRY_OPERATOR_ONLY_SOURCE_SUPPORT_NOT_ESTABLISHED",
        },
        {
            "class_id": "LATERAL_OFFSET",
            "producer": "EQ_LATERAL_NEG/EQ_LATERAL_POS",
            "producer_present": True,
            "executor_semantic_binding": True,
            "runtime_witness_present": report_witness_complete,
            "witness_semantically_distinct": geometry_distinct["GEOMETRY_LATERAL_NEG"] and geometry_distinct["GEOMETRY_LATERAL_POS"],
            "decision": "GEOMETRY_OPERATOR_ONLY_SOURCE_SUPPORT_NOT_ESTABLISHED",
        },
        {
            "class_id": "TOP_GRASP_APPROACH",
            "producer": "EQ_NOMINAL top-grasp geometry",
            "producer_present": True,
            "executor_semantic_binding": True,
            "runtime_witness_present": report_witness_complete,
            "witness_semantically_distinct": False,
            "decision": "NO_DISTINCT_SEMANTIC_CONTRAST",
        },
        {
            "class_id": "SIDE_CONTACT",
            "producer": None,
            "producer_present": False,
            "executor_semantic_binding": False,
            "runtime_witness_present": False,
            "witness_semantically_distinct": False,
            "decision": "UNSUPPORTED_ABSTAIN",
        },
        {
            "class_id": "SOURCE_SUPPORT_CHANGE",
            "producer": "source-template metadata",
            "producer_present": True,
            "executor_semantic_binding": False,
            "runtime_witness_present": report_witness_complete,
            "witness_semantically_distinct": False,
            "decision": "BLOCKED_METADATA_NOT_EXECUTED_SEMANTIC",
        },
        {
            "class_id": "GOAL_SUPPORT_CHANGE",
            "producer": "source-template metadata",
            "producer_present": True,
            "executor_semantic_binding": False,
            "runtime_witness_present": report_witness_complete,
            "witness_semantically_distinct": False,
            "decision": "BLOCKED_METADATA_NOT_EXECUTED_SEMANTIC",
        },
    ]
    if [row["class_id"] for row in matrix] != classes:
        raise RuntimeError("P0_3_REGISTRY_ORDER_OR_CLASS_SET_DRIFT")
    checks = {
        "registry_has_eight_classes": len(classes) == 8,
        "g3c_protocol_status": protocol.get("status") == "G3C_V2_OUTCOME_BLIND_GENERATOR_AUDIT_PROTOCOL_READY",
        "g3c_report_status": report.get("status") == "G3C_V2_OUTCOME_BLIND_GENERATOR_AUDIT_PASS_G3D_READY_NOT_EXECUTED",
        "source_nominal_binding": shared_nominal_binding,
        "fixed_witness_gripper_sequence": fixed_witness_grippers,
        "no_declaration_mode_in_witness_path": not declaration_mode_binding,
        "source_nominal_witness_equal": source_nominal_witness_equal,
        "report_witness_complete": report_witness_complete,
        "contact_order_blocked": matrix[0]["decision"] == "BLOCKED_NO_INDEPENDENT_CONTACT_ORDER_EXECUTION_WITNESS",
    }
    status = "P0_3_FORMALIZED_CONTACT_ORDER_BLOCKED" if all(checks.values()) else "P0_3_FAIL_CLOSED"
    artifact = {
        "schema_version": "c3g_phase0_p03_realized_semantics_v3",
        "task_id": "C3G-P0-3-REALIZED-SEMANTICS-V3-20260807-01",
        "status": status,
        "read_only": True,
        "input_manifest": {
            "registry": {"path": str(REGISTRY.relative_to(ROOT)), "sha256": sha256_file(REGISTRY)},
            "g3c_protocol": {"path": str(PROTOCOL.relative_to(ROOT)), "sha256": sha256_file(PROTOCOL)},
            "g3c_report": {"path": str(REPORT.relative_to(ROOT)), "sha256": sha256_file(REPORT)},
            "source_files": source_hashes,
        },
        "checks": checks,
        "classes": matrix,
        "contact_order_gate": {
            "producer_present": True,
            "executor_semantic_binding": False,
            "runtime_witness_present": report_witness_complete,
            "semantic_witness_distinct": False,
            "g3b_contact_order_allowed": False,
        },
        "interpretation": "The controller itself has a mode branch, but the audited G3-C witness path never binds a declaration semantic token to that mode. SOURCE_TEMPLATE_TASK4/TASK5 and GEOMETRY_NOMINAL all compile as EQ_NOMINAL and receive the same fixed three-phase gripper sequence. Therefore the existing witness proves shared geometry execution only, not a realized CONTACT_ORDER operator.",
        "audit_execution": {
            "simulator_started": 0,
            "provider_requests": 0,
            "candidate_executions": 0,
            "target_outcome_reads": 0,
            "automatic_retry": False,
        },
    }
    artifact["audit_content_sha256"] = stable_hash(artifact)
    OUT.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")
    artifact["artifact_sha256"] = sha256_file(OUTPUT)
    OUTPUT.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"path": str(OUTPUT), "status": status, "checks": checks}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
