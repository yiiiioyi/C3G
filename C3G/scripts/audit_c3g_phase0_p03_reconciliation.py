#!/usr/bin/env python3
"""Outcome-blind reconciliation audit for the Phase-0 P0-3 matrix.

This audit is deliberately independent of the diagnostic runner.  It reads only
frozen registry/source/report metadata and never reads outcome fields or starts
simulation/provider/Candidate execution.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "outputs/c3g_g2_recovery_class_template_registry/G2_RECOVERY_CLASS_TEMPLATE_REGISTRY.json"
GENERATOR = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v2/G3_CONTACT_ORDER_GENERATOR_AUDIT_REPORT_V2.json"
EQCRG = ROOT / "c3g/candidates/eqcrg_v2.py"
CONTROLLER = ROOT / "c3g/experiments/f4_task5_generator.py"
OUT = ROOT / "outputs/c3g_phase0_followup_v1/P0_3_RECONCILIATION_AUDIT.json"

CLASSES = (
    "CONTACT_ORDER", "DEPTH_OFFSET", "WRIST_ORIENTATION_OFFSET", "LATERAL_OFFSET",
    "TOP_GRASP_APPROACH", "SIDE_CONTACT", "SOURCE_SUPPORT_CHANGE", "GOAL_SUPPORT_CHANGE",
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    registry = json.loads(REGISTRY.read_text())
    generator = json.loads(GENERATOR.read_text())
    registry_rows = {row["class_id"]: row for row in registry["class_registry"]}

    # Only these non-outcome fields are consumed from the generator report.
    rows = []
    for row in generator["rows"]:
        rows.append({key: row.get(key) for key in (
            "task_key", "declaration_id", "execution_operator_id", "producer", "consumer",
            "role", "action_prefix_sha256", "target_sha256", "execution_signature_sha256",
            "runtime_witness",
        )})
    by_task = defaultdict(dict)
    for row in rows:
        by_task[row["task_key"]][row["declaration_id"]] = row

    # A generic controller invocation is not itself a semantic consumer.  A
    # semantic consumer requires a distinct frozen operator/target/action path.
    operator_map = {
        "CONTACT_ORDER": ["EQ_NOMINAL"],
        "DEPTH_OFFSET": ["EQ_DEPTH_NEG", "EQ_DEPTH_POS"],
        "WRIST_ORIENTATION_OFFSET": ["EQ_YAW_NEG", "EQ_YAW_POS"],
        "LATERAL_OFFSET": ["EQ_LATERAL_NEG", "EQ_LATERAL_POS"],
        "TOP_GRASP_APPROACH": ["EQ_NOMINAL", "EQ_DEPTH_NEG", "EQ_DEPTH_POS"],
        "SIDE_CONTACT": [],
        "SOURCE_SUPPORT_CHANGE": ["EQ_NOMINAL"],
        "GOAL_SUPPORT_CHANGE": ["EQ_NOMINAL"],
    }
    declaration_map = {
        "CONTACT_ORDER": ["SOURCE_TEMPLATE_TASK4", "SOURCE_TEMPLATE_TASK5"],
        "DEPTH_OFFSET": ["GEOMETRY_DEPTH_NEG", "GEOMETRY_DEPTH_POS"],
        "WRIST_ORIENTATION_OFFSET": ["GEOMETRY_YAW_NEG", "GEOMETRY_YAW_POS"],
        "LATERAL_OFFSET": ["GEOMETRY_LATERAL_NEG", "GEOMETRY_LATERAL_POS"],
        "TOP_GRASP_APPROACH": ["GEOMETRY_NOMINAL"],
        "SIDE_CONTACT": [],
        "SOURCE_SUPPORT_CHANGE": ["SOURCE_TEMPLATE_TASK4", "SOURCE_TEMPLATE_TASK5"],
        "GOAL_SUPPORT_CHANGE": ["SOURCE_TEMPLATE_TASK4", "SOURCE_TEMPLATE_TASK5"],
    }

    matrix = []
    for class_id in CLASSES:
        reg = registry_rows[class_id]
        declarations = declaration_map[class_id]
        producer_exists = bool(reg.get("eqcrg_operator_ids") or reg.get("object_centric_template_ids") or reg.get("world_frame_template_ids"))
        generic_runtime = all(
            bool(by_task[task].get(decl, {}).get("runtime_witness", {}).get("controller_consumer_invoked"))
            for task in by_task for decl in declarations
        ) if declarations else False

        distinct_hash_witness = False
        nominal_declarations = {task: by_task[task].get("GEOMETRY_NOMINAL", {}) for task in by_task}
        if class_id in {"DEPTH_OFFSET", "WRIST_ORIENTATION_OFFSET", "LATERAL_OFFSET"}:
            distinct_hash_witness = all(
                any(
                    by_task[task].get(decl, {}).get("action_prefix_sha256") != nominal_declarations[task].get("action_prefix_sha256")
                    and by_task[task].get(decl, {}).get("target_sha256") != nominal_declarations[task].get("target_sha256")
                    for decl in declarations
                )
                for task in by_task
            )
        semantic_consumer = class_id in {"DEPTH_OFFSET", "WRIST_ORIENTATION_OFFSET", "LATERAL_OFFSET"} and distinct_hash_witness
        runtime_witness = semantic_consumer
        if class_id == "CONTACT_ORDER":
            # Source templates invoke the shared controller, but are hash-identical
            # to nominal geometry on every task: no CONTACT_ORDER-specific witness.
            runtime_witness = False
        eligible = producer_exists and semantic_consumer and runtime_witness
        matrix.append({
            "class_id": class_id,
            "producer_exists": producer_exists,
            "producer_basis": {
                "registry_eqcrg_operator_ids": reg.get("eqcrg_operator_ids", []),
                "registry_template_ids": reg.get("object_centric_template_ids", []),
                "registry_world_frame_template_ids": reg.get("world_frame_template_ids", []),
                "declarations_checked": declarations,
            },
            "generic_controller_consumer_witness": generic_runtime,
            "semantic_consumer_exists": semantic_consumer,
            "runtime_witness_exists": runtime_witness,
            "class_specific_operator_ids": operator_map[class_id],
            "class_specific_hash_distinction": distinct_hash_witness,
            "g3b_eligible": eligible,
            "g3b_decision": "ELIGIBLE_ONLY_IF_SOURCE_SUPPORT_SEPARATELY_PROVEN" if eligible else "INELIGIBLE_NO_SEMANTIC_RUNTIME_CONSUMER",
        })

    report = {
        "schema_version": "c3g_phase0_p03_reconciliation_v1",
        "status": "P0_3_RECONCILED_CONTACT_ORDER_BLOCKED",
        "read_only": True,
        "outcome_blind": True,
        "simulator_started": False,
        "provider_requests": 0,
        "candidate_executions": 0,
        "target_outcome_reads": 0,
        "automatic_retry": False,
        "matrix_definition": {
            "producer_exists": "frozen registry has an operator/template declaration",
            "generic_controller_consumer_witness": "shared controller was invoked in existing outcome-blind witness rows",
            "semantic_consumer_exists": "class-specific operator path is reflected by distinct action and target hashes",
            "runtime_witness_exists": "semantic consumer distinction is present in the existing witness rows",
            "g3b_rule": "producer_exists AND semantic_consumer_exists AND runtime_witness_exists",
        },
        "classes": matrix,
        "source_hashes": {
            "registry": sha(REGISTRY),
            "generator_report": sha(GENERATOR),
            "eqcrg_source": sha(EQCRG),
            "controller_source": sha(CONTROLLER),
        },
        "reconciliation": {
            "prior_v1_interpretation": "CONTACT_ORDER consumer=false because generic controller invocation was not semantic evidence",
            "g3c_v2_observation": "consumer field names shared controller and runtime witness exists",
            "resolved_interpretation": "generic controller invocation is retained as a runtime call witness, but CONTACT_ORDER remains semantically unconsumed because source-template hashes equal GEOMETRY_NOMINAL",
            "contact_order_g3b_allowed": False,
            "new_science_execution_authorized": False,
        },
    }
    report["report_sha256"] = digest(report)
    atomic(OUT, report)
    print(json.dumps({"status": report["status"], "output": str(OUT.relative_to(ROOT)), "classes": len(matrix)}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
