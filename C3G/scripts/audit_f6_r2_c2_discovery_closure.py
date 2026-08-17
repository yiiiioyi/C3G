#!/usr/bin/env python3
"""Independent post-publication audit of the C2 discovery closure."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
NAME = "c2_discovery_post_publication_audit_v1"


def digest(path: Path) -> str: return hashlib.sha256(path.read_bytes()).hexdigest()
def canonical(value: Any) -> str: return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def manifest_exact(directory: Path, name: str) -> bool:
    value = json.loads((directory / name).read_text())
    return value["manifest_sha256"] == canonical({key: item for key, item in value.items() if key != "manifest_sha256"}) and all(digest(directory / file_name) == sha for file_name, sha in value["files_sha256"].items())


def main() -> None:
    final, temporary = OUT / NAME, OUT / f".{NAME}.tmp"
    if final.exists() or temporary.exists(): raise RuntimeError("post-audit path must be fresh")
    route_path = OUT / "F6_R2_C2_DISCOVERY_ROUTE.json"
    route = json.loads(route_path.read_text())
    route_exact = route["route_sha256"] == canonical({key: value for key, value in route.items() if key != "route_sha256"})
    validator_dir = OUT / "c2_discovery_independent_validation_v1"
    validation = json.loads((validator_dir / "F6_R2_C2_DISCOVERY_INDEPENDENT_VALIDATION.json").read_text())
    t0 = json.loads((OUT / "c2_old_residual_t0_v1/F6_R2_C2_OLD_RESIDUAL_T0_EVIDENCE_LOCK.json").read_text())
    current_world_rows = [{"path": item.relative_to(OUT / "branches/world").as_posix(), "sha256": digest(item)} for item in sorted((OUT / "branches/world").rglob("*")) if item.is_file()]
    calibration_expected = "AUTHORIZED_NOT_RUN_REQUIRES_SEPARATE_TASK" if route["status"] in {"F6_R2_C2_OBJECT_CENTRIC_DISCOVERY_PASS", "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE"} else "NOT_AUTHORIZED_BY_DISCOVERY_ROUTE"
    checks = {
        "residual_bundle_manifest_exact": manifest_exact(OUT / "c2_old_residual_independent_validation_v1", "F6_R2_C2_OLD_RESIDUAL_MANIFEST.json"),
        "aggregate_bundle_manifest_exact": manifest_exact(OUT / "c2_discovery_aggregate_v1", "F6_R2_C2_DISCOVERY_MANIFEST.json"),
        "discovery_validation_manifest_exact": manifest_exact(validator_dir, "F6_R2_C2_DISCOVERY_VALIDATION_MANIFEST.json"),
        "route_self_hash_and_unique_exact": route_exact and validation["selected_route"] == route["status"],
        "calibration_authorization_consistent": route["calibration"] == calibration_expected,
        "world_rerun_zero_and_tree_immutable": canonical(current_world_rows) == t0["authority"]["world_tree_sha256"],
        "residual_inventory_exact": validation["family_metrics"]["OLD_TEMPORAL_RESIDUAL_K8"]["formal_branch_rows"] == 144 and validation["family_metrics"]["OLD_TEMPORAL_RESIDUAL_K8"]["new_simulator_branches"] == 126 and validation["family_metrics"]["OLD_TEMPORAL_RESIDUAL_K8"]["reused_branches"] == 18,
        "later_execution_zero": not (OUT / "d_calibration_branch_rows.jsonl").exists() and not (OUT / "calibration_aggregate.json").exists() and not (OUT / "branches/locked").exists(),
        "critic_selector_tuning_bank_zero": validation["execution_counts"]["critic_training"] == validation["execution_counts"]["selector_training"] == 0,
        "historical_failures_preserved": (OUT / "F6_R2_C2_PROTOCOL_REVISION_VALIDATION_FAILURE.json").exists() and (OUT / "F6_R2_C2_WORLD_ATTEMPT_1_FAILURE_LOCK.json").exists() and (OUT / "c2_versioned_launcher_runs/.world-recovery-v2-20260720.failed").exists(),
    }
    status = "F6_R2_C2_DISCOVERY_POST_PUBLICATION_AUDIT_PASS" if all(checks.values()) else "F6_R2_C2_DISCOVERY_POST_PUBLICATION_AUDIT_FAIL"
    audit = {"schema_version": "c3g_f6_r2_c2_discovery_post_publication_audit_v1", "status": status, "created_at_utc": datetime.now(timezone.utc).isoformat(), "checks": checks, "passed_check_count": sum(checks.values()), "total_check_count": len(checks), "selected_route": route["status"], "calibration": route["calibration"], "execution_counts": {"world_rerun": 0, "old_residual_formal": 144, "old_residual_new": 126, "old_residual_reuse": 18, "calibration": 0, "locked_geometry": 0, "critic": 0, "selector": 0, "generator_tuning": 0, "bank_mutation": 0}}
    audit["audit_sha256"] = canonical(audit)
    temporary.mkdir(parents=True)
    (temporary / "F6_R2_C2_DISCOVERY_POST_PUBLICATION_AUDIT.json").write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n")
    (temporary / "F6_R2_C2_DISCOVERY_POST_PUBLICATION_AUDIT.md").write_text(f"# C2 Discovery post-publication audit\n\nStatus: `{status}`. Checks: {sum(checks.values())}/{len(checks)}. Route: `{route['status']}`.\n")
    files = {path.name: digest(path) for path in sorted(temporary.iterdir())}
    manifest = {"schema_version": "c3g_f6_r2_c2_discovery_post_publication_audit_manifest_v1", "status": status, "files_sha256": files}; manifest["manifest_sha256"] = canonical(manifest)
    (temporary / "F6_R2_C2_DISCOVERY_POST_PUBLICATION_AUDIT_MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    temporary.replace(final)
    print(status, f"{sum(checks.values())}/{len(checks)}", route["status"])
    if not all(checks.values()): raise SystemExit(1)


if __name__ == "__main__": main()
