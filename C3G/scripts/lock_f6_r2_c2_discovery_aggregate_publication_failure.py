#!/usr/bin/env python3
"""Permanently lock the aggregate-publisher KeyError before recovery."""

from __future__ import annotations

import hashlib
import json
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
NAME = "c2_discovery_aggregate_publication_failure_lock_v1"
OLD_SOURCE_SHA = "44f447e528399be1fb9c1ca0e953bfefc2c3bd567c7bfed95e6bf0f9ff8c9fff"
RAW_SHA = "fde6ff2296afc808a994fabb52965186c18829152dfa9b1c7d33eecacc50cf51"
FAMILIES = {
    "OBJECT_CENTRIC_GEOMETRY_K8": "oc", "WORLD_FRAME_GEOMETRY_K8": "world",
    "MAGNITUDE_MATCHED_BLIND_K8": "blind", "OLD_TEMPORAL_RESIDUAL_K8": "residual",
}
PARENTS = [31, 26, 9, 19, 18, 28]
SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"


def digest(path: Path) -> str: return hashlib.sha256(path.read_bytes()).hexdigest()
def canonical(value: Any) -> str: return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def tree(slug: str) -> tuple[str, int]:
    root = OUT / f"branches/{slug}"
    rows = [{"path": path.relative_to(root).as_posix(), "sha256": digest(path)} for path in sorted(root.rglob("*")) if path.is_file()]
    return canonical(rows), sum(path.name == "branch_summary.json" for path in root.rglob("branch_summary.json"))


def raw_audit() -> tuple[dict[str, str], dict[str, int], dict[str, bool]]:
    trees, counts = {}, {}
    checks = {"coordinates": True, "manifests": True, "identities": True, "reuse": True, "runtime": True, "counters": True}
    for family, slug in FAMILIES.items():
        trees[family], counts[family] = tree(slug)
        actual = set()
        for parent in PARENTS:
            for candidate in range(8):
                for repeat in range(3):
                    directory = OUT / f"branches/{slug}/row-{parent:02d}/candidate-{candidate:02d}/repeat-{repeat}"
                    summary = json.loads((directory / "branch_summary.json").read_text())
                    manifest = json.loads((directory / "branch_manifest.json").read_text())
                    actual.add((parent, candidate, repeat))
                    checks["coordinates"] &= summary["family_id"] == family and summary["canonical_row"] == parent and summary["candidate_index"] == candidate and summary["repeat"] == repeat
                    checks["manifests"] &= manifest["manifest_sha256"] == canonical({key: value for key, value in manifest.items() if key != "manifest_sha256"}) and all(digest(directory / name) == value for name, value in manifest["files_sha256"].items())
                    checks["identities"] &= summary["service_identity_sha256"] == SERVICE and not summary["service_identity_drift"] and (summary["termination_reason"] == "SUCCESS") == bool(summary["terminal_success"])
                    checks["counters"] &= summary["post_terminal_env_step_count"] == summary["post_terminal_provider_request_count"] == 0 and summary["failure_type"] not in {"INFRASTRUCTURE_FAILURE", "POLICY_ACTION_REJECTION"}
                    if candidate == 0:
                        checks["reuse"] &= summary["base_evidence_reused"] and summary["simulator_reset_count"] == summary["simulator_step_count"] == summary["provider_request_count"] == 0 and digest(ROOT / summary["source_branch_summary_path"]) == summary["source_branch_summary_sha256"]
                    else:
                        checks["runtime"] &= not summary["base_evidence_reused"] and summary["simulator_reset_count"] == 1
        checks["coordinates"] &= actual == {(parent, candidate, repeat) for parent in PARENTS for candidate in range(8) for repeat in range(3)}
    return trees, counts, checks


def main() -> None:
    final, temporary = OUT / NAME, OUT / f".{NAME}.tmp"
    if final.exists() or temporary.exists(): raise RuntimeError("failure lock path must be fresh")
    failure_path = OUT / "F6_R2_C2_DISCOVERY_AGGREGATE_PUBLICATION_FAILURE.json"
    failure = json.loads(failure_path.read_text())
    aggregate_path = OUT / "discovery_aggregate.json"
    aggregate = json.loads(aggregate_path.read_text())
    publisher = ROOT / "scripts/publish_f6_r2_c2_discovery_aggregate.py"
    source = publisher.read_text()
    trees, counts, raw_checks = raw_audit()
    absent = ("c2_discovery_aggregate_v1", ".c2_discovery_aggregate_v1.tmp", "c2_discovery_independent_validation_v1", "F6_R2_C2_DISCOVERY_ROUTE.json", "c2_discovery_post_publication_audit_v1", "d_calibration_branch_rows.jsonl", "calibration_aggregate.json")
    checks = {
        "failure_record_exact": failure["status"] == "F6_R2_C2_DISCOVERY_CLOSURE_FAILED_AGGREGATE_PUBLICATION_ENGINEERING_ERROR_NO_RETRY" and failure["exception"] == "KeyError: 'terminal_successes'" and digest(failure_path) == "aec7d3cc86ec2145419e8c215922d7e33274ccc2c1a18ae086f2cca1a648313b",
        "old_publisher_source_exact": digest(publisher) == OLD_SOURCE_SHA and source.count("terminal_successes") == 4 and source.count("terminal_success_branches") == 0,
        "raw_aggregate_exact": digest(aggregate_path) == RAW_SHA and aggregate["aggregate_sha256"] == "f8ba49077a052de293baf4c8f4ce86bd13d034fb4ea9d26d4a547d282e3a0b51" and aggregate["formal_branch_rows"] == 576,
        "family_metrics_exact": [(aggregate["family_metrics"][family]["stable_successful_pairs"], aggregate["family_metrics"][family]["stable_rescue_geometries"], aggregate["family_metrics"][family]["terminal_success_branches"]) for family in ("OBJECT_CENTRIC_GEOMETRY_K8", "WORLD_FRAME_GEOMETRY_K8", "MAGNITUDE_MATCHED_BLIND_K8", "OLD_TEMPORAL_RESIDUAL_K8")] == [(24, 6, 72), (25, 6, 75), (10, 4, 30), (0, 0, 0)],
        "raw_576_inventory_exact": all(value == 144 for value in counts.values()) and sum(counts.values()) == 576,
        "raw_coordinates_manifests_identities_exact": all(raw_checks.values()),
        "publication_and_route_paths_absent": not any((OUT / name).exists() for name in absent),
        "later_execution_zero": not (OUT / "branches/locked").exists(),
    }
    if not all(checks.values()): raise RuntimeError(f"failure lock failed: {checks}")
    registration = json.loads((ROOT / "configs/external_policy_identity.json").read_text())
    with urllib.request.urlopen(registration["base_url"] + registration["identity_path"], timeout=10) as response: service_identity = json.loads(response.read())
    failure_timestamp = datetime.fromtimestamp(failure_path.stat().st_mtime, timezone.utc).isoformat()
    traceback = "Traceback (most recent call last):\n  File \"scripts/publish_f6_r2_c2_discovery_aggregate.py\", line 35, in main\nKeyError: 'terminal_successes'"
    lock = {"schema_version": "c3g_f6_r2_c2_discovery_aggregate_publication_failure_lock_v1", "status": "F6_R2_C2_DISCOVERY_AGGREGATE_PUBLICATION_KEYERROR_FAILURE_LOCKED", "classification": "AGGREGATE_PUBLISHER_FROZEN_SCHEMA_FIELD_NAME_MISMATCH", "created_at_utc": datetime.now(timezone.utc).isoformat(), "checks": checks, "passed_check_count": sum(checks.values()), "total_check_count": len(checks), "failure": {"stage": failure["failure_stage"], "exception": "KeyError", "requested_field": "terminal_successes", "frozen_schema_field": "terminal_success_branches", "root_cause": failure["root_cause"], "failure_record_path": failure_path.relative_to(ROOT).as_posix(), "failure_record_sha256": digest(failure_path), "publisher_exact_command": ["/home/yixiuhong/.conda/envs/pi0lerobot/bin/python", "scripts/publish_f6_r2_c2_discovery_aggregate.py"], "publisher_python_exit_code": 1, "publisher_stdout": "", "publisher_stderr": traceback, "traceback": traceback, "failure_timestamp_utc": failure_timestamp, "publisher_pre_repair_sha256": digest(publisher)}, "frozen_inputs": {"raw_aggregate_path": aggregate_path.relative_to(ROOT).as_posix(), "raw_aggregate_sha256": digest(aggregate_path), "aggregate_internal_sha256": aggregate["aggregate_sha256"], "family_tree_sha256": trees, "family_branch_counts": counts, "candidate_mapping_sha256": digest(OUT / "candidate_family_mapping.jsonl"), "protocol_revision_sha256": digest(OUT / "c2_outcome_blind_protocol_revision_recovery_attempt_2/F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION_RECOVERY_ATTEMPT_2.json"), "world_completion_route_sha256": digest(OUT / "F6_R2_C2_WORLD_SCIENTIFIC_COMPLETION_ROUTE.json"), "residual_completion_sha256": digest(OUT / "c2_residual_completion.json"), "c1_validation_sha256": digest(OUT / "c1_independent_validation_recovery_attempt_2/F6_R2_C1_INDEPENDENT_VALIDATION.json"), "world_validation_sha256": digest(OUT / "c2_world_completion_acceptance_independent_validation_v2/F6_R2_C2_WORLD_COMPLETION_ACCEPTANCE_INDEPENDENT_VALIDATION.json"), "residual_validation_sha256": digest(OUT / "c2_old_residual_independent_validation_v1/F6_R2_C2_OLD_RESIDUAL_INDEPENDENT_VALIDATION.json"), "discovery_validator_sha256": digest(ROOT / "scripts/validate_f6_r2_c2_discovery.py"), "post_audit_sha256": digest(ROOT / "scripts/audit_f6_r2_c2_discovery_closure.py")}, "git_commit": "e2f5d3c27cd96018a3d441d132a47d9114b2ca34", "service_identity": {"sha256": canonical(service_identity), "expected_sha256": SERVICE}, "historical_recovery_attempt_1_failure_sha256": digest(OUT / "F6_R2_C2_DISCOVERY_AGGREGATE_PUBLICATION_RECOVERY_ATTEMPT_1_FAILURE.json"), "allowed_repair": {"old": "terminal_successes", "new": "terminal_success_branches", "numeric_threshold_changes": 0, "route_precedence_changes": 0, "mapping_changes": 0}, "execution_counts": failure["execution_counts"], "automatic_retry": False}
    lock["lock_sha256"] = canonical(lock)
    temporary.mkdir(parents=True)
    (temporary / "F6_R2_C2_DISCOVERY_AGGREGATE_PUBLICATION_FAILURE_LOCK.json").write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    (temporary / "F6_R2_C2_DISCOVERY_AGGREGATE_PUBLICATION_FAILURE_LOCK.md").write_text("# Discovery aggregate publication failure lock\n\nThe original KeyError, publisher source, 576-row raw aggregate, family metrics, branch trees, and zero-execution boundary are permanently locked before the one-field schema recovery.\n")
    files = {path.name: digest(path) for path in sorted(temporary.iterdir())}
    manifest = {"schema_version": "c3g_f6_r2_c2_discovery_aggregate_publication_failure_lock_manifest_v1", "status": lock["status"], "files_sha256": files}; manifest["manifest_sha256"] = canonical(manifest)
    (temporary / "F6_R2_C2_DISCOVERY_AGGREGATE_PUBLICATION_FAILURE_LOCK_MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    temporary.replace(final)
    print(lock["status"], f"{sum(checks.values())}/{len(checks)}")


if __name__ == "__main__": main()
