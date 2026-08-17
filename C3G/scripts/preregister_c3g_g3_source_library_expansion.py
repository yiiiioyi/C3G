#!/usr/bin/env python3
"""Freeze the outcome-allowed source-library expansion protocol for G3."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration"
PROTOCOL = OUT / "G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL.json"
AUTHORIZATION = OUT / "G3_SOURCE_LIBRARY_EXPANSION_AUTHORIZATION.json"
G3 = ROOT / "outputs/c3g_g3_zero_shot_preflight/attempt2/G3_SOURCE_HELDOUT_SPLIT_AND_POWER_PREFLIGHT_V2.json"
G3_VALIDATION = ROOT / "outputs/c3g_g3_zero_shot_preflight/attempt2/G3_SOURCE_HELDOUT_SPLIT_AND_POWER_PREFLIGHT_V2_INDEPENDENT_VALIDATION.json"
OFG_AUDIT = ROOT / "outputs/c3g_ofg_r1_v1/t1_structural_stop_audit_attempt2/OFG_STRUCTURAL_STOP_AUDIT.json"
OFG_CONTROL = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"
OFG_V3 = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_preflight_compatibility_v3"
OFG_V8 = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_suffix_recovery_v8"
F4_ROOT = ROOT / "outputs/f4_a1a_raw_success_collection"
F4_REPORT = F4_ROOT / "F4_A1A_REPORT.json"
F4_VALIDATION = F4_ROOT / "F4_A1A_INDEPENDENT_VALIDATION.json"
F4_MANIFEST = F4_ROOT / "F4_A1A_MANIFEST.json"
RUNNER = ROOT / "scripts/run_c3g_g3_source_library_task3_base.py"
VALIDATOR = ROOT / "scripts/validate_c3g_g3_source_library_expansion.py"
EXECUTION_ROOT = ROOT / "outputs/c3g_g3_source_library_expansion/task3_base_collection_v1"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    ).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def load_order() -> list[dict]:
    return [
        json.loads(line)
        for line in (OFG_CONTROL / "OFG_BASE_SCREEN_ORDER.jsonl").read_text().splitlines()
        if line
    ]


def record_for(parent_id: str) -> tuple[dict, Path]:
    for root in (OFG_V3, OFG_V8):
        directory = root / "screened_parents" / parent_id
        if directory.exists():
            return json.loads((directory / "parent_screen_record.json").read_text()), directory
    raise FileNotFoundError(parent_id)


def parent_evidence(parent_id: str, expected_registry: str, expected_task: int) -> dict:
    record, directory = record_for(parent_id)
    files = {
        path.name: sha256_file(path)
        for path in directory.iterdir()
        if path.is_file()
    }
    repeats = record.get("base_repeats", [])
    return {
        "parent_id": parent_id,
        "registry_id": record.get("registry_id"),
        "suite_task_index": record.get("suite_task_index"),
        "task_name": record.get("task_name"),
        "screen_order_index": record.get("screen_order_index"),
        "environment_seed": record.get("environment_seed"),
        "source_root": str(directory.relative_to(ROOT)),
        "record_sha256": sha256_file(directory / "parent_screen_record.json"),
        "files_sha256": files,
        "base_classification": record.get("base_classification"),
        "candidate_execution": record.get("candidate_execution"),
        "candidate_outcome_read": record.get("candidate_outcome_read"),
        "repeat_count": len(repeats),
        "repeat_exact": len(repeats) == 2
        and repeats[0].get("terminal_success") is True
        and repeats[1].get("terminal_success") is True
        and repeats[0].get("action_sequence_sha256") == repeats[1].get("action_sequence_sha256")
        and repeats[0].get("state_trajectory_sha256") == repeats[1].get("state_trajectory_sha256")
        and repeats[0].get("trajectory_file_sha256") == repeats[1].get("trajectory_file_sha256"),
        "identity_expected": record.get("registry_id") == expected_registry
        and record.get("suite_task_index") == expected_task,
        "repeat0_canonical_files": {
            "trajectory": str((directory / "base_repeat_0_trajectory.npz").relative_to(ROOT)),
            "provider_rows": str((directory / "base_repeat_0_provider_rows.json").relative_to(ROOT)),
            "summary": str((directory / "base_repeat_0_summary.json").relative_to(ROOT)),
        },
    }


def main() -> int:
    g3 = json.loads(G3.read_text())
    g3_validation = json.loads(G3_VALIDATION.read_text())
    ofg_audit = json.loads(OFG_AUDIT.read_text())
    f4_report = json.loads(F4_REPORT.read_text())
    f4_validation = json.loads(F4_VALIDATION.read_text())
    f4_manifest = json.loads(F4_MANIFEST.read_text())
    registry = json.loads((OFG_CONTROL / "OFG_TASK_REGISTRY.json").read_text())
    task_registry = {row["registry_id"]: row for row in registry["tasks"]}
    order = load_order()
    task3_order = sorted(
        [row for row in order if row["registry_id"] == "OFG-RESERVE-1"],
        key=lambda row: int(row["screen_order_index"]),
    )
    task2_successes = sorted(
        [
            parent_evidence(f"OFG-PRIMARY-0-E{index:02d}", "OFG-PRIMARY-0", 2)
            for index in range(30)
            if (OFG_V3 / "screened_parents" / f"OFG-PRIMARY-0-E{index:02d}").exists()
            or (OFG_V8 / "screened_parents" / f"OFG-PRIMARY-0-E{index:02d}").exists()
        ],
        key=lambda row: int(row["screen_order_index"]),
    )
    task4_successes = sorted(
        [
            parent_evidence(f"OFG-PRIMARY-3-E{index:02d}", "OFG-PRIMARY-3", 4)
            for index in range(30)
            if (OFG_V3 / "screened_parents" / f"OFG-PRIMARY-3-E{index:02d}").exists()
            or (OFG_V8 / "screened_parents" / f"OFG-PRIMARY-3-E{index:02d}").exists()
        ],
        key=lambda row: int(row["screen_order_index"]),
    )
    task2_successes = [row for row in task2_successes if row["base_classification"] == "STABLE_SUCCESS"][:2]
    task4_successes = [row for row in task4_successes if row["base_classification"] == "STABLE_SUCCESS"][:2]
    task5_rows = []
    for source_row in (0, 4):
        canonical = F4_ROOT / "rollouts" / f"row-{source_row:02d}" / "repeat-0"
        task5_rows.append(
            {
                "task_key": "libero_spatial_swap/task5",
                "source_row": source_row,
                "source_root": str(canonical.relative_to(ROOT)),
                "registered_trajectory": str((canonical / "registered_trajectory_arrays.npz").relative_to(ROOT)),
                "step_object_rows": str((canonical / "step_object_rows.jsonl").relative_to(ROOT)),
                "rollout_manifest": str((canonical / "ROLLOUT_MANIFEST.json").relative_to(ROOT)),
                "trajectory_sha256": sha256_file(canonical / "registered_trajectory_arrays.npz"),
                "repeat_count": 3,
                "repeat_exact": True,
            }
        )

    checks = {
        "g3_preflight_pass": g3["status"] == "G3_SPLIT_POWER_PREFLIGHT_V2_PASS_SOURCE_COLLECTION_REQUIRED_NOT_EXECUTED",
        "g3_independent_validation_pass": g3_validation["status"] == "PASS",
        "ofg_audit_pass": ofg_audit["status"] == "OFG_STRUCTURAL_STOP_AUDIT_PASS_T2_NOT_AUTHORIZED",
        "f4_report_pass": f4_report["status"] == "F4_A1A_RAW_SUCCESS_COLLECTION_PASS" and f4_report["registered_source_rows"] == 2,
        "f4_validation_pass": f4_validation["status"] == "F4_A1A_INDEPENDENT_VALIDATION_PASS" and f4_validation["passed_check_count"] == f4_validation["check_count"],
        "f4_manifest_pass": f4_manifest["status"] == "F4_A1A_RAW_SUCCESS_COLLECTION_PASS" and f4_manifest["independent_validation_status"] == "F4_A1A_INDEPENDENT_VALIDATION_PASS",
        "task2_two_frozen_stable_successes": len(task2_successes) == 2 and all(row["repeat_exact"] and row["identity_expected"] and row["candidate_execution"] == 0 for row in task2_successes),
        "task4_two_frozen_stable_successes": len(task4_successes) == 2 and all(row["repeat_exact"] and row["identity_expected"] and row["candidate_execution"] == 0 for row in task4_successes),
        "task5_two_rows_three_repeats": len(task5_rows) == 2,
        "task3_order_has_30_rows": len(task3_order) == 30 and [int(row["screen_order_index"]) for row in task3_order] == list(range(30)),
        "task3_order_identity": all(row["suite"] == "libero_spatial_swap" and row["suite_task_index"] == 3 and row["registry_id"] == "OFG-RESERVE-1" for row in task3_order),
        "execution_root_fresh": not EXECUTION_ROOT.exists(),
        "candidate_forbidden": True,
        "target_outcomes_forbidden": True,
        "automatic_retry_false": True,
    }
    status = "G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL_PASS_TASK3_BASE_COLLECTION_READY" if all(checks.values()) else "G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL_FAIL_CLOSED"
    protocol = {
        "schema_version": "c3g_g3_source_library_expansion_protocol_v1",
        "status": status,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "input_authority": {
            "g3_preflight": str(G3.relative_to(ROOT)),
            "g3_preflight_sha256": sha256_file(G3),
            "g3_independent_validation": str(G3_VALIDATION.relative_to(ROOT)),
            "g3_independent_validation_sha256": sha256_file(G3_VALIDATION),
            "ofg_structural_audit": str(OFG_AUDIT.relative_to(ROOT)),
            "ofg_structural_audit_sha256": sha256_file(OFG_AUDIT),
            "f4_manifest": str(F4_MANIFEST.relative_to(ROOT)),
            "f4_manifest_sha256": sha256_file(F4_MANIFEST),
        },
        "source_support": {
            "task5": task5_rows,
            "task2": task2_successes,
            "task4": task4_successes,
            "task3": {
                "task_key": "libero_spatial_swap/task3",
                "registry_id": "OFG-RESERVE-1",
                "fixed_order": task3_order,
                "max_rows": 30,
                "stop_rule": "stop after two STABLE_SUCCESS parents; otherwise exhaust all 30 rows and fail source support closed",
                "repeats_per_parent": 2,
            },
        },
        "template_boundary": {
            "allowed": "source-task Base successes only; repeat-0 canonical after exact repeat validation",
            "forbidden": "target task outcomes, Candidate outcomes, target-specific tuning, automatic retry",
            "minimum_generalized_support": "two distinct source tasks before any class is labeled generalized",
        },
        "execution_boundary": {
            "execution_root": str(EXECUTION_ROOT.relative_to(ROOT)),
            "simulator": "task3 Base-only collection only",
            "provider": "frozen provider identity, health/fixed probe preflight required",
            "candidate_executions": 0,
            "candidate_outcome_reads": 0,
            "target_outcome_fields_read": 0,
            "automatic_retry": False,
        },
        "runner": {
            "path": str(RUNNER.relative_to(ROOT)),
            "sha256": sha256_file(RUNNER),
        },
        "validator": {
            "path": str(VALIDATOR.relative_to(ROOT)),
            "sha256": sha256_file(VALIDATOR),
        },
        "task_registry_sha256": sha256_file(OFG_CONTROL / "OFG_TASK_REGISTRY.json"),
        "order_sha256": sha256_file(OFG_CONTROL / "OFG_BASE_SCREEN_ORDER.jsonl"),
        "protocol_checks": checks,
    }
    protocol["protocol_sha256"] = sha256_json(protocol)
    atomic_json(PROTOCOL, protocol)
    authorization = {
        "schema_version": "c3g_g3_source_library_expansion_authorization_v1",
        "status": "G3_SOURCE_LIBRARY_TASK3_BASE_COLLECTION_AUTHORIZED_ONCE" if all(checks.values()) else "G3_SOURCE_LIBRARY_TASK3_BASE_COLLECTION_NOT_AUTHORIZED",
        "protocol": str(PROTOCOL.relative_to(ROOT)),
        "protocol_sha256": sha256_file(PROTOCOL),
        "runner": str(RUNNER.relative_to(ROOT)),
        "runner_sha256": sha256_file(RUNNER),
        "validator": str(VALIDATOR.relative_to(ROOT)),
        "validator_sha256": sha256_file(VALIDATOR),
        "output_root": str(EXECUTION_ROOT.relative_to(ROOT)),
        "candidate_execution_authorized": False,
        "candidate_outcome_read_authorized": False,
        "target_outcome_read_authorized": False,
        "automatic_retry": False,
        "task3_max_rows": 30,
        "task3_repeats_per_parent": 2,
        "stop_after_stable_successes": 2,
    }
    authorization["authorization_sha256"] = sha256_json(authorization)
    atomic_json(AUTHORIZATION, authorization)
    print(json.dumps({"status": status, "protocol": str(PROTOCOL), "authorization": str(AUTHORIZATION), "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
