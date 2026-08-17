#!/usr/bin/env python3
"""Lock the user's S3-S6 continuous authorization and S3 execution T0."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S2 = P1 / "p1_s2_structured_selector_protocol_v1"
OUT = P1 / "p1_s3_s6_execution_v1"
AUTH = OUT / "P1_S3_S6_CONTINUOUS_EXECUTION_AUTHORIZATION.json"
T0 = OUT / "P1_S3_EXECUTION_T0.json"

SOURCES = {
    "s2_status": S2 / "P1_S2_PROTOCOL_STATUS.json",
    "s2_validation": S2 / "P1_S2_PROTOCOL_INDEPENDENT_VALIDATION.json",
    "selector_v1": S2 / "P1_S2_STRUCTURED_SELECTOR_V1.json",
    "parent_registration": S2 / "P1_S2_OUTCOME_BLIND_PARENT_REGISTRATION.jsonl",
    "reserve_registration": S2 / "P1_S2_OUTCOME_BLIND_RESERVE_REGISTRATION.jsonl",
    "cohort_protocol": S2 / "P1_S2_INDEPENDENT_COHORT_PROTOCOL.json",
    "formal_protocol": S2 / "P1_S2_FORMAL_COMPARISON_AND_STATISTICS_PROTOCOL.json",
    "r5_runtime_status": P1 / "P1_T5_R5_FINAL_STATUS.json",
    "r6_route": P1 / "P1_T5_R6_FROZEN_SCIENTIFIC_ROUTE.json",
}
S3_RUNNER = ROOT / "scripts/run_c3g_p1_s3_parent_materialization.py"
S3_VALIDATOR = ROOT / "scripts/validate_c3g_p1_s3_parents_independent.py"
PARENT_ADAPTER = ROOT / "c3g/experiments/c3g_p1_s3_parent.py"
T4_T0 = P1 / "P1_T4_D4_T4_EXECUTION_T0.json"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUT.exists():
        raise SystemExit("P1_S3_S6_EXECUTION_ROOT_NOT_FRESH")
    OUT.mkdir()
    if any(not path.is_file() for path in (*SOURCES.values(), S3_RUNNER, S3_VALIDATOR, PARENT_ADAPTER, T4_T0)):
        raise SystemExit("P1_S3_PREPARATION_SOURCE_MISSING")
    s2_status = load(SOURCES["s2_status"])
    s2_validation = load(SOURCES["s2_validation"])
    if (
        s2_status["status"]
        != "STRUCTURED_SELECTOR_NEW_COHORT_PROTOCOL_READY_NOT_RUN"
        or s2_validation["status"] != "P1_S2_PROTOCOL_INDEPENDENT_VALIDATION_PASS"
    ):
        raise SystemExit("P1_S3_S2_AUTHORITY_INVALID")
    authorization = {
        "schema_version": "c3g_p1_s3_s6_continuous_authorization_v1",
        "status": "P1_S3_S6_CONTINUOUS_EXECUTION_AUTHORIZED",
        "user_authorization": (
            "From STRUCTURED_SELECTOR_NEW_COHORT_PROTOCOL_READY_NOT_RUN, "
            "continuously execute S3->S4->S5->S6; scientific negatives continue; "
            "hard-stop only for infrastructure, identity, exact-restore, leakage, "
            "protocol, output corruption, or reserve exhaustion."
        ),
        "authorized_stages": ["S3", "S4", "S5", "S6"],
        "formal_workload": {"parents": 54, "formal_k": 8, "repeats": 3, "branches": 1296},
        "scientific_negative_stops_execution": False,
        "automatic_retry": False,
        "forbidden": [
            "complex MLP training",
            "Selector rule modification",
            "Generator modification",
            "Calibration",
            "Locked",
            "historical outcome reads for parent selection",
            "branch-level random split",
            "automatic retry",
        ],
        "source_sha256": {
            **{name: sha256_file(path) for name, path in sorted(SOURCES.items())},
            "s3_runner": sha256_file(S3_RUNNER),
            "s3_validator": sha256_file(S3_VALIDATOR),
            "parent_adapter": sha256_file(PARENT_ADAPTER),
        },
        "counters_before_s3": {
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "candidate_execution": 0,
            "candidate_outcome_read": 0,
            "calibration": 0,
            "locked": 0,
            "complex_mlp_training": 0,
        },
    }
    authorization["authorization_sha256"] = sha256_json(authorization)
    atomic_json(AUTH, authorization)
    t4 = load(T4_T0)
    t0 = {
        "schema_version": "c3g_p1_s3_execution_t0_v1",
        "status": "P1_S3_PARENT_MATERIALIZATION_READY",
        "material_passport": {
            "experiment_id": "C3G-P1-S3",
            "mode": "run",
            "verification_status": "READY_PENDING_INDEPENDENT_T0_VALIDATION",
        },
        "registered_slots": 54,
        "reserve_slots": 36,
        "target_valid_parents": 54,
        "identity_contract": {
            "task_definition_sha256": "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0",
            "runtime": "frozen pi0lerobot absolute interpreter",
            "new_seeded_init_required": True,
            "geometry_unique_vs_r6": True,
            "geometry_unique_within_s3": True,
            "calibration_or_locked_rows_allowed": False,
        },
        "replacement_contract": {
            "same_cell_fixed_reserve_order_only": True,
            "physical_or_identity_invalidity_only": True,
            "outcome_based_replacement": False,
            "reserve_exhaustion": "HARD_STOP",
        },
        "passive_action": [0, 0, 0, 0, 0, 0, -1],
        "passive_steps": 60,
        "repeats": 3,
        "physical_gates": t4["physical_gates"],
        "candidate_execution": 0,
        "provider_requests": 0,
        "candidate_outcome_reads": 0,
        "automatic_retry": False,
        "source_sha256": {
            "authorization": sha256_file(AUTH),
            "parent_registration": sha256_file(SOURCES["parent_registration"]),
            "reserve_registration": sha256_file(SOURCES["reserve_registration"]),
            "cohort_protocol": sha256_file(SOURCES["cohort_protocol"]),
            "selector_v1": sha256_file(SOURCES["selector_v1"]),
            "physical_gate_authority": sha256_file(T4_T0),
            "s3_runner": sha256_file(S3_RUNNER),
            "s3_validator": sha256_file(S3_VALIDATOR),
            "parent_adapter": sha256_file(PARENT_ADAPTER),
        },
    }
    t0["t0_sha256"] = sha256_json(t0)
    atomic_json(T0, t0)
    print(t0["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
