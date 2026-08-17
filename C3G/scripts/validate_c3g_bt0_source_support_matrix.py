#!/usr/bin/env python3
"""Independent validator for BT0-S4 source support matrix."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
G1 = ROOT / "outputs/c3g_g1_generator_library_support_audit/G1_GENERATOR_LIBRARY_SUPPORT_AUDIT.json"
G2 = ROOT / "outputs/c3g_g2_recovery_class_template_registry/G2_RECOVERY_CLASS_TEMPLATE_REGISTRY.json"
AUDIT = ROOT / "outputs/c3g_bt0_evidence_lock/BT0_SOURCE_SUPPORT_MATRIX.json"
OUT = ROOT / "outputs/c3g_bt0_evidence_lock/BT0_SOURCE_SUPPORT_MATRIX_INDEPENDENT_VALIDATION.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    audit = json.loads(AUDIT.read_text())
    g1 = json.loads(G1.read_text())
    g2 = json.loads(G2.read_text())
    expected = {
        item["class_id"]: int(item["source_template_support"]["count"])
        for item in g2["class_registry"]
    }
    actual = {item["class_id"]: int(item["source_task_count"]) for item in audit["class_matrix"]}
    checks = {
        "audit_schema": audit.get("schema_version") == "c3g_bt0_source_support_matrix_v1",
        "g1_hash_exact": audit.get("g1_sha256") == sha256_file(G1),
        "g2_hash_exact": audit.get("g2_sha256") == sha256_file(G2),
        "source_task_count_exact": audit.get("source_task_count") == g1["source_trajectory_library"]["source_task_count"] == 1,
        "class_set_exact": set(actual) == set(expected),
        "class_counts_exact": actual == expected,
        "generalized_count_zero": audit.get("generalized_class_count") == 0 and not any(item["generalized"] for item in audit["class_matrix"]),
        "side_contact_unsupported": "SIDE_CONTACT" in audit.get("explicit_unsupported", []),
        "no_runtime_execution": audit.get("outcome_fields_read") == 0 and audit.get("simulator_started") == 0 and audit.get("provider_requests") == 0 and audit.get("candidate_executions") == 0,
    }
    result = {
        "schema_version": "c3g_bt0_source_support_matrix_independent_validation_v1",
        "task_id": "C3G-BT0-S4-SOURCE-SUPPORT-MATRIX-INDEPENDENT-20260807-01",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "audit_sha256": sha256_file(AUDIT),
        "g1_sha256": sha256_file(G1),
        "g2_sha256": sha256_file(G2),
        "runner_imported": False,
        "outcome_fields_read": 0,
        "simulator_started": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
    }
    OUT.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    result["artifact_sha256"] = sha256_file(OUT)
    OUT.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"path": str(OUT), "sha256": result["artifact_sha256"], "status": result["status"], "checks": checks}, indent=2))


if __name__ == "__main__":
    main()
