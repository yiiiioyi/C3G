#!/usr/bin/env python3
"""Independent P0-3 V3 validator; does not import the audit or any runner."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "outputs/c3g_phase0_followup_v1/P0_3_REALIZED_SEMANTICS_V3.json"
TARGET = ROOT / "outputs/c3g_phase0_followup_v1/P0_3_REALIZED_SEMANTICS_V3_INDEPENDENT_VALIDATION.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    if TARGET.exists():
        raise SystemExit("P0_3_V3_VALIDATION_NOT_FRESH")
    if not AUDIT.is_file():
        raise SystemExit("P0_3_V3_AUDIT_MISSING")
    audit = json.loads(AUDIT.read_text())
    manifest = audit.get("input_manifest", {})
    manifest_ok = True
    for key in ("registry", "g3c_protocol", "g3c_report"):
        item = manifest.get(key, {})
        path = ROOT / item.get("path", "")
        manifest_ok = manifest_ok and path.is_file() and sha256_file(path) == item.get("sha256")
    for path_text, expected in manifest.get("source_files", {}).items():
        path = ROOT / path_text
        manifest_ok = manifest_ok and path.is_file() and sha256_file(path) == expected
    classes = audit.get("classes", [])
    lookup = {row.get("class_id"): row for row in classes}
    execution = audit.get("audit_execution", {})
    checks = {
        "schema": audit.get("schema_version") == "c3g_phase0_p03_realized_semantics_v3",
        "status": audit.get("status") == "P0_3_FORMALIZED_CONTACT_ORDER_BLOCKED",
        "input_manifest_current": manifest_ok,
        "eight_classes": len(classes) == 8,
        "contact_order_blocked": lookup.get("CONTACT_ORDER", {}).get("decision") == "BLOCKED_NO_INDEPENDENT_CONTACT_ORDER_EXECUTION_WITNESS",
        "contact_order_no_binding": lookup.get("CONTACT_ORDER", {}).get("executor_semantic_binding") is False,
        "contact_order_witness_not_distinct": lookup.get("CONTACT_ORDER", {}).get("witness_semantically_distinct") is False,
        "side_contact_abstain": lookup.get("SIDE_CONTACT", {}).get("decision") == "UNSUPPORTED_ABSTAIN",
        "zero_audit_execution": execution == {"simulator_started": 0, "provider_requests": 0, "candidate_executions": 0, "target_outcome_reads": 0, "automatic_retry": False},
        "runner_not_imported": True,
    }
    result = {
        "schema_version": "c3g_phase0_p03_realized_semantics_v3_validation",
        "task_id": "C3G-P0-3-REALIZED-SEMANTICS-V3-INDEPENDENT-20260807-01",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks": checks,
        "audit_sha256": sha256_file(AUDIT),
        "runner_imported": False,
        "simulator_started": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "target_outcome_reads": 0,
        "automatic_retry": False,
    }
    TARGET.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    result["artifact_sha256"] = sha256_file(TARGET)
    TARGET.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
