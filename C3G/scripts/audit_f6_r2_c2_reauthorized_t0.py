#!/usr/bin/env python3
"""Post-publication audit for the F6-R2 C2 reauthorized T0 bundles."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"


def h(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def f(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def j(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> None:
    t0 = OUT / "c2_reauthorized_t0_v1"
    validation = OUT / "c2_reauthorized_t0_independent_validation_v1"
    final = OUT / "c2_reauthorized_t0_post_publication_audit_v1"
    temporary = OUT / ".c2_reauthorized_t0_post_publication_audit_v1.tmp"
    if final.exists() or temporary.exists():
        raise RuntimeError("post-publication audit path must be fresh")
    evidence = j(t0 / "F6_R2_C2_REAUTHORIZED_T0_EVIDENCE_LOCK.json")
    t0_manifest = j(t0 / "F6_R2_C2_REAUTHORIZED_T0_MANIFEST.json")
    result = j(validation / "F6_R2_C2_REAUTHORIZED_T0_INDEPENDENT_VALIDATION.json")
    validation_manifest = j(validation / "F6_R2_C2_REAUTHORIZED_T0_VALIDATION_MANIFEST.json")
    route = j(OUT / "F6_R2_C2_EXECUTION_ROUTE.json")
    forbidden = ("c2_world_branch_rows.jsonl", "c2_residual_branch_rows.jsonl", "discovery_aggregate.json", "d_calibration_branch_rows.jsonl", "calibration_aggregate.json")
    checks = {
        "t0_manifest_self_hash": t0_manifest["manifest_sha256"] == h({k: v for k, v in t0_manifest.items() if k != "manifest_sha256"}),
        "t0_manifest_files_exact": all(f(t0 / name) == value for name, value in t0_manifest["files_sha256"].items()),
        "t0_evidence_self_hash": evidence["evidence_lock_sha256"] == h({k: v for k, v in evidence.items() if k != "evidence_lock_sha256"}),
        "validation_manifest_self_hash": validation_manifest["manifest_sha256"] == h({k: v for k, v in validation_manifest.items() if k != "manifest_sha256"}),
        "validation_manifest_files_exact": all(f(validation / name) == value for name, value in validation_manifest["files_sha256"].items()),
        "validation_pass_22_of_22": result["status"] == "F6_R2_C2_REAUTHORIZED_T0_INDEPENDENT_VALIDATION_PASS" and result["passed_check_count"] == result["total_check_count"] == 22,
        "route_self_hash_and_status": route["route_sha256"] == h({k: v for k, v in route.items() if k != "route_sha256"}) and route["status"] == "F6_R2_C2_WORLD_RESIDUAL_AUTHORIZED_NOT_RUN",
        "world_then_residual_authorized_not_run": route["execution_order"] == ["WORLD_FRAME_GEOMETRY_K8", "OLD_TEMPORAL_RESIDUAL_K8"] and route["world_formal_workload"] == route["old_residual_formal_workload"] == "AUTHORIZED_NOT_RUN",
        "later_stages_not_authorized": route["calibration"] == "NOT_AUTHORIZED_PENDING_DISCOVERY_ROUTE" and route["locked_geometry"] == route["critic"] == route["selector"] == "NOT_AUTHORIZED",
        "all_execution_boundaries_zero": all(value == 0 for value in route["execution_boundaries"].values()),
        "formal_outputs_still_absent": not any((OUT / name).exists() for name in forbidden) and not any((OUT / f"branches/{slug}").exists() for slug in ("world", "residual", "locked")),
        "prepublication_failure_preserved": f(OUT / "F6_R2_C2_REAUTHORIZED_T0_BUILDER_PREPUBLICATION_FAILURE.json") == "368a4f0621607245279181928438edc42fc2d52937f1c2fefba728368e4fbd25",
    }
    audit = {
        "schema_version": "c3g_f6_r2_c2_reauthorized_t0_post_publication_audit_v1",
        "status": "F6_R2_C2_REAUTHORIZED_T0_POST_PUBLICATION_AUDIT_PASS" if all(checks.values()) else "F6_R2_C2_REAUTHORIZED_T0_POST_PUBLICATION_AUDIT_FAIL",
        "checks": checks, "passed_check_count": sum(checks.values()), "total_check_count": len(checks),
        "execution_boundaries": route["execution_boundaries"], "automatic_retry": False,
    }
    audit["audit_sha256"] = h(audit)
    temporary.mkdir(parents=True)
    (temporary / "F6_R2_C2_REAUTHORIZED_T0_POST_PUBLICATION_AUDIT.json").write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(final)
    print(audit["status"], audit["passed_check_count"], audit["total_check_count"])
    if not all(checks.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
