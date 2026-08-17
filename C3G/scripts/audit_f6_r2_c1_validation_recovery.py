#!/usr/bin/env python3
"""Lightweight post-publication auditor; deliberately does not import the validator."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
ATTEMPT = OUT / "c1_independent_validation_recovery_attempt_2"


def h(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def f(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    result = json.loads((ATTEMPT / "F6_R2_C1_INDEPENDENT_VALIDATION.json").read_text())
    manifest = json.loads((ATTEMPT / "F6_R2_C1_VALIDATION_MANIFEST.json").read_text())
    checks = {
        "result_self_hash": result["validation_sha256"] == h({k: v for k, v in result.items() if k != "validation_sha256"}),
        "manifest_self_hash": manifest["manifest_sha256"] == h({k: v for k, v in manifest.items() if k != "manifest_sha256"}),
        "manifest_files_exact": all(f(ATTEMPT / name) == expected for name, expected in manifest["files_sha256"].items()),
        "pass_status_and_count": result["status"] == "F6_R2_C1_INDEPENDENT_VALIDATION_PASS" and result["passed_check_count"] == result["total_check_count"],
        "c1_gate_and_next_route": result["recomputed_gate"]["status"] == "F6_R2_DISCOVERY_C1_PASS" and result["recomputed_gate"]["next"] == "F6_R2_C2_WORLD_RESIDUAL_AUTHORIZED_NOT_RUN",
        "zero_execution_boundaries": all(value == 0 for value in result["execution_boundaries"].values()),
        "no_later_phase": not any((OUT / name).exists() for name in ("c2_world_branch_rows.jsonl", "c2_residual_branch_rows.jsonl", "d_calibration_branch_rows.jsonl")),
    }
    audit = {"schema_version": "c3g_f6_r2_c1_recovery_post_publication_audit_v1", "status": "F6_R2_C1_POST_PUBLICATION_AUDIT_PASS" if all(checks.values()) else "F6_R2_C1_POST_PUBLICATION_AUDIT_FAIL", "validator_imported": False, "checks": checks, "passed_check_count": sum(checks.values()), "total_check_count": len(checks)}
    audit["audit_sha256"] = h(audit)
    (ATTEMPT / "F6_R2_C1_POST_PUBLICATION_AUDIT.json").write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n")
    print(audit["status"], audit["passed_check_count"], audit["total_check_count"])
    if not all(checks.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
