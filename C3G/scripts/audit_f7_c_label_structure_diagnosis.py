#!/usr/bin/env python3
"""Read-only post-publication audit for the F7-C diagnosis closure."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f7_c_label_structure_diagnosis_v1"
TARGET = OUT / "F7_C_DIAGNOSIS_POST_AUDIT.json"
FILES = {
    "t0": OUT / "F7_C_T0_EVIDENCE_LOCK.json",
    "protocol": OUT / "F7_C_DIAGNOSIS_PROTOCOL.json",
    "structure": OUT / "F7_C_LABEL_STRUCTURE_AUDIT.json",
    "support": OUT / "F7_C_SUPPORT_DOMAIN_AUDIT.json",
    "transfer": OUT / "F7_C_SIMPLE_TRANSFERABILITY_AUDIT.json",
    "early": OUT / "F7_C_EARLY_RESPONSE_AUDIT.json",
    "route": OUT / "F7_C_DIAGNOSIS_ROUTE.json",
    "validation": OUT / "F7_C_DIAGNOSIS_INDEPENDENT_VALIDATION.json",
    "validation_attempt_1": OUT / "F7_C_DIAGNOSIS_INDEPENDENT_VALIDATION_ATTEMPT_1_FAILED.json",
    "report": OUT / "F7_C_LABEL_STRUCTURE_DIAGNOSIS_REPORT.md",
}


def canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def object_hash(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path):
    return json.loads(path.read_text())


def self_hash(document: dict, field: str) -> bool:
    return object_hash({key: value for key, value in document.items() if key != field}) == document[field]


def atomic_json(path: Path, value: dict) -> None:
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def main() -> None:
    if TARGET.exists():
        raise RuntimeError("post audit already exists")
    missing = [name for name, path in FILES.items() if not path.is_file()]
    if missing:
        raise RuntimeError(f"missing published files: {missing}")
    t0, protocol = load(FILES["t0"]), load(FILES["protocol"])
    structure, support = load(FILES["structure"]), load(FILES["support"])
    transfer, early = load(FILES["transfer"]), load(FILES["early"])
    route, validation = load(FILES["route"]), load(FILES["validation"])
    failed = load(FILES["validation_attempt_1"])
    source_paths = {
        "dataset": ROOT / "outputs/f7_b_harm_collection_v1/counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_LABEL_DATASET.json",
        "dataset_validator": ROOT / "outputs/f7_b_harm_collection_v1/counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_DATASET_INDEPENDENT_VALIDATION.json",
        "dataset_post_audit": ROOT / "outputs/f7_b_harm_collection_v1/counterfactual_dataset_v1/F7_B_COUNTERFACTUAL_DATASET_POST_AUDIT.json",
        "dataset_route": ROOT / "outputs/f7_b_harm_collection_v1/F7_B_COUNTERFACTUAL_DATASET_ROUTE.json",
        "lopo_protocol": ROOT / "outputs/f7_b_harm_collection_v1/label_feasibility_v1/F7_B_LABEL_FEASIBILITY_PROTOCOL.json",
        "lopo_metrics": ROOT / "outputs/f7_b_harm_collection_v1/label_feasibility_v1/F7_B_LABEL_FEASIBILITY_METRICS.json",
        "lopo_route": ROOT / "outputs/f7_b_harm_collection_v1/label_feasibility_v1/F7_B_LABEL_FEASIBILITY_ROUTE.json",
        "lopo_validator": ROOT / "outputs/f7_b_harm_collection_v1/label_feasibility_v1/F7_B_LABEL_FEASIBILITY_INDEPENDENT_VALIDATION.json",
        "geometry_rows": ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_fingerprint_rows.jsonl",
        "geometry_bins": ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_bin_assignments.jsonl",
        "failure_mapping": ROOT / "outputs/f6_r2_task5_geometry_generalization/candidate_family_mapping.jsonl",
        "success_mapping": ROOT / "outputs/f7_b_harm_collection_v1/F7_B_HARM_CANDIDATE_MAPPING.jsonl",
        "candidate_matrix": ROOT / "outputs/f4_task5_generator_go_no_go/candidate_matrix.json",
    }
    counters = route["execution_counters"]
    checks = {
        "published_inventory": not missing,
        "source_hashes_unchanged": all(file_hash(path) == t0["source_hashes"][name] for name, path in source_paths.items()),
        "t0_protocol_self_hashes": self_hash(t0, "t0_sha256") and self_hash(protocol, "protocol_sha256"),
        "result_self_hashes": self_hash(structure, "structure_sha256") and self_hash(support, "support_sha256") and self_hash(transfer, "transfer_sha256") and self_hash(early, "early_sha256") and self_hash(route, "route_sha256"),
        "validation_pass": validation["status"] == "PASS" and validation["checks_passed"] == validation["checks_total"] == 19 and self_hash(validation, "validation_sha256"),
        "failed_validation_preserved": failed["status"] == "FAIL" and failed["checks"]["existing_prefix_logs_complete"] is False,
        "unique_route": route["status"] == validation["recomputed_route"] == "F7_C_STATIC_GATE_UNLEARNABLE",
        "decision_inputs": route["decision_inputs"] == {"prefix_response_gate_pass": False, "support_retrieval_gate_pass": False, "interaction_gate_pass_diagnostic_only": False, "insufficient_parent_diversity": False},
        "dataset_unchanged": structure["pair_count"] == 288 and structure["label_inventory"] == {"STABLE_HARM": 35, "STABLE_RESCUE": 59, "STABLE_SAME_FAILURE": 133, "STABLE_SAME_SUCCESS": 61},
        "forbidden_execution_zero": all(value == 0 for key, value in counters.items() if key != "baseline_model_fits") and counters["baseline_model_fits"] == 60,
        "route_is_terminal": route["stopped_after_route"],
        "no_timing_handoff_outputs": not (ROOT / "outputs/f7_c_timing_handoff_v1").exists(),
        "report_names_route": route["status"] in FILES["report"].read_text(),
    }
    audit = {
        "schema_version": "c3g_f7_c_label_diagnosis_post_audit_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "checks": checks,
        "route": route["status"],
        "published_hashes": {name: file_hash(path) for name, path in FILES.items()},
    }
    audit["audit_sha256"] = object_hash(audit)
    atomic_json(TARGET, audit)
    if not all(checks.values()):
        raise RuntimeError(f"post audit failed: {[key for key, value in checks.items() if not value]}")
    print(json.dumps({"status": "PASS", "checks": f"{len(checks)}/{len(checks)}", "route": route["status"]}, sort_keys=True))


if __name__ == "__main__":
    main()
