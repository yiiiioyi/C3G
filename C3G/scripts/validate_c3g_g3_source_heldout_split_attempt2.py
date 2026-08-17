#!/usr/bin/env python3
"""Independently validate the G3 attempt-2 split/power preflight."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "outputs/c3g_g3_zero_shot_preflight/attempt2/G3_SOURCE_HELDOUT_SPLIT_AND_POWER_PREFLIGHT_V2.json"
OUT = ROOT / "outputs/c3g_g3_zero_shot_preflight/attempt2/G3_SOURCE_HELDOUT_SPLIT_AND_POWER_PREFLIGHT_V2_INDEPENDENT_VALIDATION.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    data = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return hashlib.sha256(data).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def scan_references(task_name: str) -> list[str]:
    references = []
    for base in (ROOT / "outputs", ROOT / "protocols"):
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix not in {".json", ".jsonl", ".md"}:
                continue
            relative = path.relative_to(ROOT)
            if relative.parts[:2] == ("outputs", "c3g_g3_zero_shot_preflight"):
                continue
            try:
                if task_name in path.read_text(errors="ignore"):
                    references.append(str(relative))
            except OSError:
                continue
    return sorted(references)


def main() -> int:
    artifact = json.loads(ARTIFACT.read_text())
    sources = artifact["source_tasks"]
    targets = artifact["heldout_target_tasks"]
    authority = artifact["historical_reference_policy"]["exact_identity_authorities"]
    independent_refs = {
        row["task_key"]: scan_references(row["task_name"]) for row in targets
    }
    expected_preflight_hash = artifact["preflight_sha256"]
    recomputed_preflight_hash = sha256_json(
        {key: value for key, value in artifact.items() if key != "preflight_sha256"}
    )
    actual_authority_hashes = {
        path: sha256_file(ROOT / path) for path in sorted(authority)
    }
    all_refs = {path for refs in independent_refs.values() for path in refs}
    parent_count = len(targets) * artifact["power_and_workload"]["provisional_parents_per_task"]
    repeats = artifact["power_and_workload"]["repeats"]
    core = parent_count * repeats * (1 + 3 * 7)
    shuffled = parent_count * repeats * 7

    checks = {
        "artifact_status_pass": artifact["status"] == "G3_SPLIT_POWER_PREFLIGHT_V2_PASS_SOURCE_COLLECTION_REQUIRED_NOT_EXECUTED",
        "artifact_self_hash_exact": expected_preflight_hash == recomputed_preflight_hash,
        "attempt1_preserved_exact": sha256_file(ROOT / artifact["attempt1"]["path"]) == artifact["attempt1"]["sha256"] == "888e6efa62bea4b69cc52ccd380d879cd39f08a3cd635a80a9c4637845a69629",
        "generator_hash_exact": sha256_file(ROOT / artifact["authority"]["generator"]) == artifact["authority"]["generator_sha256"],
        "g1_hash_exact": sha256_file(ROOT / "outputs/c3g_g1_generator_library_support_audit/G1_GENERATOR_LIBRARY_SUPPORT_AUDIT.json") == artifact["authority"]["G1_sha256"],
        "g2_hash_exact": sha256_file(ROOT / "outputs/c3g_g2_recovery_class_template_registry/G2_RECOVERY_CLASS_TEMPLATE_REGISTRY.json") == artifact["authority"]["G2_sha256"],
        "four_source_tasks": len(sources) == 4,
        "four_target_tasks": len(targets) == 4,
        "source_target_disjoint": not ({row["task_key"] for row in sources} & {row["task_key"] for row in targets}),
        "asset_hashes_exact": all(
            sha256_file(Path(row["bddl_path"])) == row["bddl_sha256"]
            and sha256_file(Path(row["init_path"])) == row["init_sha256"]
            for row in sources + targets
        ),
        "independent_reference_scan_exact": independent_refs == artifact["prior_target_artifact_references_before_freeze"],
        "only_frozen_identity_authorities": all_refs == set(authority),
        "identity_authority_hashes_exact": actual_authority_hashes == authority,
        "reference_classification_complete": {row["path"] for row in artifact["prior_reference_classification"]} == set(authority),
        "reference_flags_all_pass": all(
            row["classification"] == "STATIC_TASK_ENVIRONMENT_IDENTITY_ONLY"
            and row["exact_authority_hash"]
            and row["no_policy_or_candidate_evidence"]
            and row["base_rollout_outcome_fields"] == 0
            and row["candidate_rollout_outcome_fields"] == 0
            for row in artifact["prior_reference_classification"]
        ),
        "three_in_support_one_abstention": sum(row["analysis_role"] == "IN_SUPPORT_ZERO_SHOT_PILOT" for row in targets) == 3
        and sum(row["analysis_role"] == "OUT_OF_SUPPORT_ABSTENTION_CHALLENGE" for row in targets) == 1,
        "side_contact_only_abstention": all(
            row["analysis_role"] == "OUT_OF_SUPPORT_ABSTENTION_CHALLENGE"
            for row in targets
            if "SIDE_CONTACT" in row["physical_mechanisms"]
        ),
        "core_arithmetic_exact": core == artifact["power_and_workload"]["core_branches"] == 1408,
        "full_arithmetic_exact": core + shuffled == artifact["power_and_workload"]["full_branches_with_shuffled_k8"] == 1856,
        "execution_boundary_zero": artifact["execution_boundary"] == {
            "target_outcome_fields_read": 0,
            "target_candidate_outcome_fields_read": 0,
            "simulator_started": False,
            "provider_requests": 0,
            "candidate_executions": 0,
            "automatic_retry": False,
        },
        "downstream_gates_closed": all(
            artifact["gates"][key] in {"BLOCKED", "NOT_AUTHORIZED"}
            for key in ("g3_candidate_execution", "g4", "b3", "oeta_formal", "selector")
        ),
        "producer_checks_all_pass": all(artifact["checks"].values()),
    }
    status = "PASS" if all(checks.values()) else "FAIL_CLOSED"
    result = {
        "schema_version": "c3g_g3_source_heldout_split_power_preflight_v2_independent_validation_v1",
        "status": status,
        "validated_at_utc": datetime.now(timezone.utc).isoformat(),
        "artifact": str(ARTIFACT.relative_to(ROOT)),
        "artifact_file_sha256": sha256_file(ARTIFACT),
        "validator": str(Path(__file__).resolve().relative_to(ROOT)),
        "validator_sha256": sha256_file(Path(__file__).resolve()),
        "independent_reference_scan": independent_refs,
        "checks": checks,
        "passed_checks": sum(checks.values()),
        "total_checks": len(checks),
        "execution_boundary": {
            "simulator_started": False,
            "provider_requests": 0,
            "candidate_executions": 0,
            "target_outcome_fields_read": 0,
            "automatic_retry": False,
        },
    }
    atomic_json(OUT, result)
    print(json.dumps({"status": status, "artifact": str(OUT), "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
