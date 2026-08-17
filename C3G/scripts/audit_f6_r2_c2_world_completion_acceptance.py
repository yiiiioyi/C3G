#!/usr/bin/env python3
"""Post-publication audit for the World completion acceptance artifacts."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
NAME = "c2_world_completion_acceptance_post_publication_audit_v1"
PACKAGES = {
    "c2_world_launcher_failure_lock_v1": "F6_R2_C2_WORLD_LAUNCHER_FAILURE_LOCK_MANIFEST.json",
    "c2_world_independent_recomputation_v1": "F6_R2_C2_WORLD_INDEPENDENT_RECOMPUTATION_MANIFEST.json",
    "c2_world_supervisor_repair_validation_v1": "F6_R2_C2_SUPERVISOR_REPAIR_VALIDATION_MANIFEST.json",
    "c2_world_completion_acceptance_independent_validation_v2": "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_VALIDATION_MANIFEST.json",
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def main() -> None:
    final, temporary = OUT / NAME, OUT / f".{NAME}.tmp"
    if final.exists() or temporary.exists():
        raise RuntimeError("post-publication audit path must be fresh")
    package_checks = {}
    for directory_name, manifest_name in PACKAGES.items():
        directory = OUT / directory_name
        manifest = json.loads((directory / manifest_name).read_text())
        body = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
        package_checks[directory_name] = manifest["manifest_sha256"] == canonical(body) and all(digest(directory / name) == value for name, value in manifest["files_sha256"].items())
    route_path = OUT / "F6_R2_C2_WORLD_SCIENTIFIC_COMPLETION_ROUTE.json"
    route = json.loads(route_path.read_text())
    route_body = {key: value for key, value in route.items() if key != "route_sha256"}
    lock = json.loads((OUT / "c2_world_launcher_failure_lock_v1/F6_R2_C2_WORLD_LAUNCHER_FAILURE_LOCK.json").read_text())
    original_exact = all(digest(OUT / "c2_versioned_launcher_runs/.world-recovery-v2-20260720.failed" / name) == value for name, value in lock["launcher"]["files_sha256"].items()) and digest(OUT / "c2_world_completion.json") == lock["python_runner"]["completion_sha256"] and digest(OUT / "c2_world_branch_rows.jsonl") == lock["python_runner"]["branch_rows_sha256"]
    forbidden = ("STRUCTURED_GEOMETRY_NOT_OC_UNIQUE", "OBJECT_CENTRIC_SPECIFIC", "RESIDUAL_DOMINANCE", "DISCOVERY_INCONCLUSIVE")
    zero_execution = not (OUT / "c2_residual_completion.json").exists() and route["execution_boundary"] == {"world_rerun_branches": 0, "new_world_simulator_branches": 0, "old_residual_formal_branches": "0/144", "old_residual_new_branches": "0/126", "old_residual_reuse_consumed": "0/18", "calibration_branches": 0, "locked_geometry_branches": 0, "critic_training": 0, "selector_training": 0, "generator_tuning": 0}
    checks = {"all_versioned_manifests_exact": all(package_checks.values()), "route_self_hash_exact": route["route_sha256"] == canonical(route_body), "route_statuses_exact": (route["status"], route["world_rerun"], route["old_residual"], route["discovery_route"]) == ("F6_R2_C2_WORLD_SCIENTIFIC_COMPLETION_ACCEPTED", "WORLD_RERUN_FORBIDDEN", "F6_R2_C2_OLD_RESIDUAL_AUTHORIZED_NOT_RUN", "DISCOVERY_ROUTE_PENDING_OLD_RESIDUAL"), "original_failure_and_world_hashes_immutable": original_exact, "zero_execution_boundary_exact": zero_execution, "no_discovery_conclusion": route["discovery_scientific_conclusion"] is None and not any(token in route_path.read_text() for token in forbidden)}
    status = "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_POST_PUBLICATION_AUDIT_PASS" if all(checks.values()) else "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_POST_PUBLICATION_AUDIT_FAIL"
    audit = {"schema_version": "c3g_f6_r2_c2_world_completion_acceptance_post_publication_audit_v1", "status": status, "created_at_utc": datetime.now(timezone.utc).isoformat(), "checks": checks, "package_checks": package_checks, "passed_check_count": sum(checks.values()), "total_check_count": len(checks), "route_sha256": digest(route_path), "execution_boundary": route["execution_boundary"]}
    audit["audit_sha256"] = canonical(audit)
    temporary.mkdir(parents=True)
    (temporary / "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_POST_PUBLICATION_AUDIT.json").write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n")
    (temporary / "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_POST_PUBLICATION_AUDIT.md").write_text(f"# World completion acceptance post-publication audit\n\nStatus: `{status}`. Checks: {sum(checks.values())}/{len(checks)}.\n")
    files = {path.name: digest(path) for path in sorted(temporary.iterdir())}
    manifest = {"schema_version": "c3g_f6_r2_c2_world_completion_acceptance_audit_manifest_v1", "status": status, "files_sha256": files}
    manifest["manifest_sha256"] = canonical(manifest)
    (temporary / "F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_POST_PUBLICATION_AUDIT_MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    temporary.replace(final)
    print(status, f"{sum(checks.values())}/{len(checks)}")
    if not all(checks.values()):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
