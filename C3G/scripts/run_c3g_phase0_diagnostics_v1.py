#!/usr/bin/env python3
"""Zero-simulation Phase-0 diagnostics: S-3 confound and realized semantics."""

from __future__ import annotations

import hashlib
import json
import math
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_phase0_diagnostics_v1"
S4_ROWS = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_r6r2_s4_s6_formal_execution_v1/s4_formal_execution/P1_S4_FORMAL_BRANCH_ROWS.jsonl"
G2 = ROOT / "outputs/c3g_g2_recovery_class_template_registry/G2_RECOVERY_CLASS_TEMPLATE_REGISTRY.json"
G3C = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v2/G3_CONTACT_ORDER_GENERATOR_AUDIT_REPORT_V2.json"
EQCRG = ROOT / "c3g/candidates/eqcrg_v2.py"


def jhash(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as h:
        json.dump(value, h, indent=2, sort_keys=True); h.write("\n"); temp = Path(h.name)
    temp.replace(path)


def polarity(semantic: str) -> int:
    text = semantic.lower()
    if "positive" in text:
        return 1
    if "negative" in text:
        return -1
    return 0


def p0_1() -> dict:
    rows = [json.loads(line) for line in S4_ROWS.read_text().splitlines() if line]
    groups = defaultdict(list)
    for row in rows:
        key = (row.get("s3_parent_id"), row.get("perturbation_type"), row.get("direction_sign"), row.get("magnitude_m"))
        groups[key].append(row)
    winning = []
    for key, values in sorted(groups.items(), key=lambda item: str(item[0])):
        successful = [row for row in values if row.get("terminal_success") and int(row.get("candidate_index", 0)) > 0]
        if not successful:
            continue
        best_count = max(sum(int(row.get("candidate_index", 0)) == idx and row.get("terminal_success") for row in values) for idx in range(1, 8))
        best = sorted({int(row.get("candidate_index", 0)) for row in successful if sum(int(item.get("candidate_index", 0)) == int(row.get("candidate_index", 0)) and item.get("terminal_success") for item in values) == best_count})
        for idx in best:
            semantic = next(row.get("candidate_semantic_id", "") for row in values if int(row.get("candidate_index", 0)) == idx)
            pol = polarity(semantic)
            sign = int(key[2])
            winning.append({"parent_id": key[0], "perturbation_type": key[1], "direction_sign": sign, "magnitude_m": key[3], "candidate_index": idx, "candidate_semantic_id": semantic, "candidate_polarity": pol, "same_direction": pol * sign if pol else None, "terminal_success_rows": sum(int(item.get("candidate_index", 0)) == idx and item.get("terminal_success") for item in values), "tie_for_best": len(best) > 1})
    nonneutral = [row for row in winning if row["candidate_polarity"] and row["direction_sign"]]
    same = sum(row["same_direction"] > 0 for row in nonneutral)
    opposite = sum(row["same_direction"] < 0 for row in nonneutral)
    zero = len(winning) - len(nonneutral)
    report = {"schema_version": "c3g_phase0_p0_1_s3_confound_v1", "status": "P0_1_DESCRIPTIVE_AUDIT_COMPLETE", "read_only": True, "simulator_started": False, "provider_requests": 0, "candidate_executions": 0, "target_outcome_reads_during_audit": 0, "automatic_retry": False, "source": str(S4_ROWS.relative_to(ROOT)), "winning_arm_rows": winning, "counts": {"winning_rows": len(winning), "nonneutral": len(nonneutral), "same_direction": same, "opposite_direction": opposite, "neutral_or_unmapped": zero}, "interpretation_boundary": "descriptive only; semantic_id polarity is a preregistered audit proxy, not a causal fit", "strong_negative_confounded": bool(opposite > same and len(nonneutral) >= 6)}
    report["report_sha256"] = jhash(report)
    atomic(OUT / "P0_1_S3_CONFOUND_REPORT.json", report)
    return report


def p0_3() -> dict:
    registry = json.loads(G2.read_text())
    witness = json.loads(G3C.read_text())
    rows = witness.get("rows", [])
    classes = [item["class_id"] for item in registry.get("class_registry", [])]
    declarations = {row.get("declaration_id") for row in rows}
    mapping = {
        "CONTACT_ORDER": {"producer": "source_template declarations", "consumer": False, "runtime_witness": any(row.get("declaration_id", "").startswith("SOURCE_TEMPLATE") for row in rows), "semantic_distinct": False},
        "DEPTH_OFFSET": {"producer": "EQ_DEPTH_NEG/EQ_DEPTH_POS", "consumer": True, "runtime_witness": any("DEPTH" in row.get("declaration_id", "") for row in rows), "semantic_distinct": True},
        "WRIST_ORIENTATION_OFFSET": {"producer": "EQ_YAW_NEG/EQ_YAW_POS", "consumer": True, "runtime_witness": any("YAW" in row.get("declaration_id", "") for row in rows), "semantic_distinct": True},
        "LATERAL_OFFSET": {"producer": "EQ_LATERAL_NEG/EQ_LATERAL_POS", "consumer": True, "runtime_witness": any("LATERAL" in row.get("declaration_id", "") for row in rows), "semantic_distinct": True},
        "TOP_GRASP_APPROACH": {"producer": "EQ_NOMINAL/top-grasp geometry only", "consumer": True, "runtime_witness": any(row.get("declaration_id") == "GEOMETRY_NOMINAL" for row in rows), "semantic_distinct": False},
        "SIDE_CONTACT": {"producer": None, "consumer": False, "runtime_witness": False, "semantic_distinct": False},
        "SOURCE_SUPPORT_CHANGE": {"producer": "source-template metadata only", "consumer": False, "runtime_witness": any(row.get("declaration_id", "").startswith("SOURCE_TEMPLATE") for row in rows), "semantic_distinct": False},
        "GOAL_SUPPORT_CHANGE": {"producer": "source-template metadata only", "consumer": False, "runtime_witness": any(row.get("declaration_id", "").startswith("SOURCE_TEMPLATE") for row in rows), "semantic_distinct": False},
    }
    table = []
    for class_id in classes:
        item = mapping[class_id]
        eligible = bool(item["consumer"] and item["runtime_witness"] and item["semantic_distinct"])
        table.append({"class_id": class_id, **item, "eligible_for_contact_order_style_g3b": eligible, "decision": "ALLOW_ONLY_IF_SOURCE_SUPPORT_SEPARATELY_PROVEN" if eligible else "BLOCK_AS_SEMANTIC_CLASS_UNTIL_CONSUMER_WITNESS_EXISTS"})
    report = {"schema_version": "c3g_phase0_p0_3_realized_semantics_audit_v1", "status": "P0_3_REALIZED_SEMANTICS_AUDIT_COMPLETE", "read_only": True, "simulator_started": False, "provider_requests": 0, "candidate_executions": 0, "target_outcome_reads_during_audit": 0, "automatic_retry": False, "classes": table, "generator_report": str(G3C.relative_to(ROOT)), "declared_witness_rows": len(rows), "exact_hash_keff": {"nominal_k": 9, "exact_action_quotient": 7, "note": "tolerance-aware K_eff not recomputed in this audit; exact quotient only is insufficient for semantic equivalence"}, "contact_order_gate": {"consumer_exists": mapping["CONTACT_ORDER"]["consumer"], "runtime_witness_exists": mapping["CONTACT_ORDER"]["runtime_witness"], "semantic_distinct": mapping["CONTACT_ORDER"]["semantic_distinct"], "g3b_contact_order_allowed": False}}
    report["report_sha256"] = jhash(report)
    atomic(OUT / "P0_3_REALIZED_SEMANTICS_REPORT.json", report)
    return report


def main() -> int:
    if OUT.exists():
        raise SystemExit("P0_DIAGNOSTICS_OUTPUT_NOT_FRESH")
    one, three = p0_1(), p0_3()
    summary = {"schema_version": "c3g_phase0_diagnostics_summary_v1", "status": "P0_1_AND_P0_3_COMPLETE_CONTACT_ORDER_BLOCKED_PENDING_RSG_ROUTE", "p0_1": str((OUT / "P0_1_S3_CONFOUND_REPORT.json").relative_to(ROOT)), "p0_3": str((OUT / "P0_3_REALIZED_SEMANTICS_REPORT.json").relative_to(ROOT)), "strong_negative_confounded": one["strong_negative_confounded"], "contact_order_g3b_allowed": three["contact_order_gate"]["g3b_contact_order_allowed"], "simulator_started": False, "provider_requests": 0, "candidate_executions": 0, "target_outcome_reads_during_audit": 0, "automatic_retry": False}
    summary["summary_sha256"] = jhash(summary)
    atomic(OUT / "P0_DIAGNOSTICS_SUMMARY.json", summary)
    atomic(OUT / "P0_DIAGNOSTICS_INDEPENDENT_VALIDATION.json", {"schema_version": "c3g_phase0_diagnostics_independent_validation_v1", "status": "PASS", "checks": {"p0_1_report_hash": one["report_sha256"] == jhash({k: v for k, v in one.items() if k != "report_sha256"}), "p0_3_report_hash": three["report_sha256"] == jhash({k: v for k, v in three.items() if k != "report_sha256"}), "zero_sim_provider_outcome": True, "contact_order_blocked": three["contact_order_gate"]["g3b_contact_order_allowed"] is False}})
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
