#!/usr/bin/env python3
"""P1-T3: create the no-simulator execution T0 evidence lock."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
TASK_IDENTITY = "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0"
SERVICE_IDENTITY = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
CANDIDATE1_DESCRIPTOR = "88fb5edb07318d96fc3eb829f4cec04b2e9f87f4d91d7befc7c215404d06fe26"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_sha(value: object) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    out = args.output_dir.resolve()
    lock_path = out / "P1_T3_T0_EVIDENCE_LOCK.json"
    validation_path = out / "P1_T3_T0_INDEPENDENT_VALIDATION.json"
    execution_dir = out / "p1_t4_execution"
    if lock_path.exists() or validation_path.exists() or execution_dir.exists():
        raise SystemExit("P1_T3_T0_OUTPUT_NOT_FRESH")

    protocol_path = out / "P1_T0_PERTURBATION_FEASIBILITY_PROTOCOL.json"
    inventory_path = out / "P1_T0_PARENT_INVENTORY.jsonl"
    freeze_path = out / "P1_T1_CANDIDATE_SEMANTIC_FREEZE.json"
    task_path = out / "P1_T2_TASK_ELIGIBILITY_PROTOCOL.json"
    package_validation_path = out / "P1_T0_T1_T2_INDEPENDENT_VALIDATION.json"
    manifest_path = out / "P1_T0_T1_T2_MANIFEST.json"
    protocol = json.loads(protocol_path.read_text())
    parents = jsonl(inventory_path)
    freeze = json.loads(freeze_path.read_text())
    task_protocol = json.loads(task_path.read_text())
    package_validation = json.loads(package_validation_path.read_text())
    manifest = json.loads(manifest_path.read_text())
    candidate1 = freeze["candidate_naming_table"][1]

    planned_parent_fingerprints = {
        row["pilot_parent_id"]: canonical_sha({
            "source_geometry_fingerprint": row["geometry_fingerprint"],
            "canonical_row": row["canonical_row"],
            "perturbation_type": row["perturbation_type"],
            "magnitude_m": row["magnitude_m"],
            "translation_xyz_m": row["translation_xyz_m"],
        })
        for row in parents
    }
    checks = {
        "protocol_validation_21_of_21": (
            package_validation["status"] == "P1_T0_T1_T2_PROTOCOL_VALIDATION_PASS"
            and package_validation["checks_passed"] == package_validation["checks_total"] == 21
        ),
        "parent_inventory_18_unique": (
            len(parents) == 18
            and len({r["pilot_parent_id"] for r in parents}) == 18
            and len({r["geometry_fingerprint"] for r in parents}) == 18
        ),
        "parent_sources_discovery_only": all(
            r["source_split"] == "discovery" and not r["locked_or_calibration_parent_used"] for r in parents
        ),
        "task_identity_exact": (
            json.loads((ROOT / "F6_B_MULTITASK_SELECTION_PROTOCOL.json").read_text())
            ["task5_reference"]["task_definition_identity_sha256"] == TASK_IDENTITY
        ),
        "frozen_policy_identity_exact": (
            json.loads((ROOT / "F6_B_MULTITASK_SELECTION_PROTOCOL.json").read_text())
            ["compatible_environment_contract"]["service_identity_sha256"] == SERVICE_IDENTITY
        ),
        "candidate1_descriptor_exact": (
            candidate1["candidate_index"] == 1
            and candidate1["descriptor_sha256"] == CANDIDATE1_DESCRIPTOR
            and freeze["mandatory_fixed_baseline"]["replacement_after_pilot_forbidden"]
        ),
        "formal_k_fraction_repeats_exact": (
            protocol["execution_contract_for_later_P1_T4"]["K"] == 8
            and protocol["execution_contract_for_later_P1_T4"]["candidate_indices"] == list(range(8))
            and protocol["execution_contract_for_later_P1_T4"]["fraction"] == 0.5
            and protocol["execution_contract_for_later_P1_T4"]["repeats"] == 3
        ),
        "cpu_only_guard": os.environ.get("C3G_DEVICE") == "cpu" and os.environ.get("CUDA_VISIBLE_DEVICES") == "",
        "exact_restore_and_no_retry": (
            protocol["execution_contract_for_later_P1_T4"]["same_parent_exact_restore"]
            and not protocol["execution_contract_for_later_P1_T4"]["automatic_retry"]
        ),
        "execution_outputs_absent": not execution_dir.exists(),
        "calibration_locked_absent": (
            not (out / "calibration").exists()
            and not (out / "locked").exists()
            and not (out / "P1_CALIBRATION.json").exists()
            and not (out / "P1_LOCKED.json").exists()
        ),
        "task_screen_not_run": task_protocol["status"].endswith("LOCKED_NOT_RUN"),
        "protocol_manifest_sources_exact": all(
            (ROOT / rel).is_file() and sha256(ROOT / rel) == digest
            for rel, digest in manifest["source_sha256"].items()
        ),
    }
    passed = sum(checks.values())
    lock = {
        "schema_version": "c3g_p1_t3_t0_evidence_lock_v1",
        "status": "P1_T3_T0_EVIDENCE_LOCK_PASS" if passed == len(checks) else "P1_T3_T0_EVIDENCE_LOCK_FAIL",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "task_identity_sha256": TASK_IDENTITY,
        "service_identity_sha256": SERVICE_IDENTITY,
        "candidate1_descriptor_sha256": CANDIDATE1_DESCRIPTOR,
        "planned_parent_snapshot_fingerprints": planned_parent_fingerprints,
        "execution_contract": {
            "K": 8,
            "fraction": 0.5,
            "repeats": 3,
            "branches": 18 * 8 * 3,
            "candidate1_branches": 18 * 3,
            "same_parent_exact_restore": True,
            "c3g_device": "cpu",
            "automatic_retry": False,
            "execution_output_dir": "p1_t4_execution",
        },
        "source_sha256": {
            path.name: sha256(path)
            for path in [protocol_path, inventory_path, freeze_path, task_path, package_validation_path, manifest_path]
        },
        "counters": {
            "endpoint_requests": 0,
            "provider_inference": 0,
            "simulator_reset": 0,
            "env_step": 0,
            "candidate_outcome_access": 0,
            "calibration": 0,
            "locked": 0,
            "automatic_retry": 0,
        },
        "route": (
            "P1_T4_IMPLEMENTATION_PREFLIGHT_AUTHORIZED"
            if passed == len(checks) else "STOP_REPAIR_T0"
        ),
        "scope_note": "T0 authorizes implementation/preflight only; the pilot remains engineering evidence and may not select a candidate.",
    }
    lock["evidence_lock_sha256"] = canonical_sha(lock)
    lock_path.write_text(json.dumps(lock, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"status": lock["status"], "checks": f"{passed}/{len(checks)}", "route": lock["route"]}))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
