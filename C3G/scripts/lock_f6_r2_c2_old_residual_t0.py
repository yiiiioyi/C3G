#!/usr/bin/env python3
"""Read-only T0 lock for the authorized Old Temporal Residual workload."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
NAME = "c2_old_residual_t0_v1"
WORLD = "WORLD_FRAME_GEOMETRY_K8"
RESIDUAL = "OLD_TEMPORAL_RESIDUAL_K8"
PARENTS = [31, 26, 9, 19, 18, 28]
SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text())


def read_rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def tree(path: Path) -> tuple[str, int]:
    rows = [{"path": item.relative_to(path).as_posix(), "sha256": file_hash(item)} for item in sorted(path.rglob("*")) if item.is_file()]
    return canonical(rows), len(rows)


def manifests_exact(slug: str) -> tuple[bool, int]:
    count = 0
    exact = True
    for manifest_path in sorted((OUT / f"branches/{slug}").glob("row-*/candidate-*/repeat-*/branch_manifest.json")):
        manifest = read_json(manifest_path)
        exact &= manifest["manifest_sha256"] == canonical({key: value for key, value in manifest.items() if key != "manifest_sha256"})
        exact &= all(file_hash(manifest_path.parent / name) == value for name, value in manifest["files_sha256"].items())
        count += 1
    return exact, count


def get(url: str) -> dict[str, Any]:
    if not url.endswith(("/health", "/identity")):
        raise RuntimeError("T0 permits only health/identity reads")
    with urllib.request.urlopen(url, timeout=10) as response:
        return json.loads(response.read())


def main() -> None:
    final, temporary = OUT / NAME, OUT / f".{NAME}.tmp"
    if final.exists() or temporary.exists():
        raise RuntimeError("Residual T0 path must be fresh")
    route_path = OUT / "F6_R2_C2_WORLD_SCIENTIFIC_COMPLETION_ROUTE.json"
    route = read_json(route_path)
    world_lock = read_json(OUT / "c2_world_launcher_failure_lock_v1/F6_R2_C2_WORLD_LAUNCHER_FAILURE_LOCK.json")
    world_validation = read_json(OUT / "c2_world_completion_acceptance_independent_validation_v2/F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_INDEPENDENT_VALIDATION.json")
    world_audit = read_json(OUT / "c2_world_completion_acceptance_post_publication_audit_v1/F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_POST_PUBLICATION_AUDIT.json")
    revision_path = OUT / "c2_outcome_blind_protocol_revision_recovery_attempt_2/F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION_RECOVERY_ATTEMPT_2.json"
    revision = read_json(revision_path)
    revision_validation = read_json(OUT / "c2_protocol_revision_independent_validation_attempt_2/F6_R2_C2_PROTOCOL_REVISION_RECOVERY_INDEPENDENT_VALIDATION.json")
    c1_validation = read_json(OUT / "c1_independent_validation_recovery_attempt_2/F6_R2_C1_INDEPENDENT_VALIDATION.json")
    mapping = read_rows(OUT / "candidate_family_mapping.jsonl")
    registration = read_json(ROOT / "configs/external_policy_identity.json")
    health = get(registration["base_url"] + registration["health_path"])
    identity = get(registration["base_url"] + registration["identity_path"])
    world_tree_sha, world_file_count = tree(OUT / "branches/world")
    world_manifests, world_count = manifests_exact("world")
    oc_manifests, oc_count = manifests_exact("oc")
    blind_manifests, blind_count = manifests_exact("blind")
    residual_mapping = {(row["canonical_row"], row["candidate_index"]) for row in mapping if row["family_id"] == RESIDUAL and row["split"] == "discovery"}
    source_paths = (
        "scripts/lock_f6_r2_c2_old_residual_t0.py",
        "c3g/experiments/f6_r2_execution.py", "scripts/run_f6_r2_phase.py", "scripts/launch_f6_r2_c2_versioned.py",
        "scripts/validate_f6_r2_c2_residual.py", "scripts/publish_f6_r2_c2_discovery_aggregate.py",
        "scripts/validate_f6_r2_c2_discovery.py", "scripts/audit_f6_r2_c2_discovery_closure.py",
        "tests/test_f6_r2_c2_residual_closure.py",
    )
    cpu = {key: os.environ.get(key) for key in ("CUDA_VISIBLE_DEVICES", "C3G_DEVICE", "OMP_NUM_THREADS", "MKL_NUM_THREADS")}
    supervisor_validation = read_json(OUT / "c2_world_supervisor_repair_validation_v1/F6_R2_C2_SUPERVISOR_REPAIR_VALIDATION.json")
    no_later = not any((OUT / name).exists() for name in ("c2_residual_completion.json", "c2_residual_branch_rows.jsonl", "discovery_aggregate.json", "d_calibration_branch_rows.jsonl", "calibration_aggregate.json")) and not any((OUT / f"branches/{slug}").exists() for slug in ("residual", "locked"))
    checks = {
        "01_git_and_frozen_commit_legal": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip() == "e2f5d3c27cd96018a3d441d132a47d9114b2ca34",
        "02_cpu_guard_environment_exact": cpu == {"CUDA_VISIBLE_DEVICES": "", "C3G_DEVICE": "cpu", "OMP_NUM_THREADS": "4", "MKL_NUM_THREADS": "4"},
        "03_frozen_v3_service_healthy": health.get("status") == "healthy" and health.get("policy_loaded") is True and health.get("policy_protocol_version") == "c3g_frozen_policy_v3",
        "04_service_identity_exact": canonical(identity) == registration["identity_response_sha256"] == SERVICE and identity == registration["expected_identity"],
        "05_world_accepted_route_exact": route.get("status") == "F6_R2_C2_WORLD_SCIENTIFIC_COMPLETION_ACCEPTED" and route.get("old_residual") == "F6_R2_C2_OLD_RESIDUAL_AUTHORIZED_NOT_RUN" and route.get("discovery_route") == "DISCOVERY_ROUTE_PENDING_OLD_RESIDUAL",
        "06_world_rerun_forbidden": route.get("world_rerun") == "WORLD_RERUN_FORBIDDEN",
        "07_world_tree_and_hashes_exact": world_count == 144 and world_manifests and world_tree_sha == world_lock["world_branch_tree"]["tree_sha256"] and world_file_count == world_lock["world_branch_tree"]["file_count"],
        "08_c1_oc_blind_trees_exact": oc_count == blind_count == 144 and oc_manifests and blind_manifests and c1_validation["status"] == "F6_R2_C1_INDEPENDENT_VALIDATION_PASS",
        "09_protocol_gate_precedence_exact": revision["outcome_blind"] is True and revision["recovery"]["numeric_threshold_changes"] == 0 and len(revision["discovery_gate"]["route_precedence"]) == 7 and revision_validation["passed_check_count"] == revision_validation["total_check_count"] == 17,
        "10_residual_mapping_exact": residual_mapping == {(parent, candidate) for parent in PARENTS for candidate in range(8)} and file_hash(OUT / "candidate_family_mapping.jsonl") == revision["frozen_input_sha256"]["candidate_mapping"],
        "11_residual_inventory_exact": revision["inventories"][RESIDUAL] == {"coordinates": 48, "formal_branches": 144, "new_simulator_branches": 126, "parents": PARENTS, "reused_branches": 18},
        "12_residual_output_path_fresh": no_later and not any((OUT / "c2_versioned_launcher_runs" / name).exists() for name in ("residual-v1-20260721", ".residual-v1-20260721.tmp", ".residual-v1-20260721.failed")),
        "13_later_execution_zero": no_later,
        "14_launcher_audit_contract": all(token in (ROOT / "scripts/launch_f6_r2_c2_versioned.py").read_text() for token in ("exact_command", "exit_code", "stdout.log", "stderr.log", "completed_branch_count", "temporary.replace")),
        "15_cleanup_logic_prevalidated_10_of_10": supervisor_validation["status"] == "F6_R2_C2_SUPERVISOR_REPAIR_VALIDATION_PASS" and len(supervisor_validation["synthetic_cases"]) == 10 and all(row["pass"] for row in supervisor_validation["synthetic_cases"]),
        "16_world_acceptance_17_and_audit_6": world_validation["passed_check_count"] == world_validation["total_check_count"] == 17 and world_audit["passed_check_count"] == world_audit["total_check_count"] == 6,
    }
    if not all(checks.values()):
        raise RuntimeError(f"Residual T0 failed: {[name for name, passed in checks.items() if not passed]}")
    lock = {"schema_version": "c3g_f6_r2_c2_old_residual_t0_v1", "status": "F6_R2_C2_OLD_RESIDUAL_T0_PASS_AUTHORIZED_NOT_RUN", "created_at_utc": datetime.now(timezone.utc).isoformat(), "checks": checks, "passed_check_count": sum(checks.values()), "total_check_count": len(checks), "authority": {"world_route_sha256": file_hash(route_path), "world_tree_sha256": world_tree_sha, "protocol_revision_sha256": file_hash(revision_path), "mapping_sha256": file_hash(OUT / "candidate_family_mapping.jsonl")}, "source_sha256": {name: file_hash(ROOT / name) for name in source_paths}, "service": {"health": health, "identity_sha256": canonical(identity), "provider_actions_called": 0}, "cpu_environment": cpu, "inventory": {"formal": 144, "new": 126, "reuse": 18}, "execution_boundary": {"world_rerun": 0, "old_residual": 0, "calibration": 0, "locked_geometry": 0, "critic": 0, "selector": 0, "generator_tuning": 0, "bank_mutation": 0}, "automatic_retry": False}
    lock["lock_sha256"] = canonical(lock)
    temporary.mkdir(parents=True)
    (temporary / "F6_R2_C2_OLD_RESIDUAL_T0_EVIDENCE_LOCK.json").write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    (temporary / "F6_R2_C2_OLD_RESIDUAL_T0_REPORT.md").write_text(f"# Old Residual T0\n\nStatus: `{lock['status']}`. Checks: {sum(checks.values())}/16. No simulator or provider action was called.\n")
    files = {path.name: file_hash(path) for path in sorted(temporary.iterdir())}
    manifest = {"schema_version": "c3g_f6_r2_c2_old_residual_t0_manifest_v1", "status": lock["status"], "files_sha256": files}
    manifest["manifest_sha256"] = canonical(manifest)
    (temporary / "F6_R2_C2_OLD_RESIDUAL_T0_MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    temporary.replace(final)
    print(lock["status"], "16/16")


if __name__ == "__main__":
    main()
