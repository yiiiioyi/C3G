#!/usr/bin/env python3
"""Create the fresh R6R2 S4 control plane without changing frozen coordinates."""

from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
AUTHORITY = P1 / "p1_s3_s6_execution_v1"
TRACK_A = P1 / "p1_r6r2_s4_s6_class11_repair_v1"
SELECTORS = P1 / "p1_r6r2_s4_s6_selector_portfolio_v1"
OUT = P1 / "p1_r6r2_s4_s6_formal_execution_v1"

OLD_T0 = AUTHORITY / "P1_S4_FORMAL_EXECUTION_T0.json"
ORDER = AUTHORITY / "P1_S4_FORMAL_EXECUTION_ORDER.jsonl"
INVENTORY = AUTHORITY / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
CANDIDATES = AUTHORITY / "P1_S4_CANDIDATE_CONTRACT.jsonl"
TRACK_A_STATUS = TRACK_A / "P1_R6R2_S4_S6_TRACK_A_COMPLETION_STATUS.json"
SELECTOR_FREEZE = SELECTORS / "P1_R6R2_SELECTOR_FREEZE_MANIFEST.json"
SELECTOR_VALIDATION = (
    SELECTORS / "P1_R6R2_SELECTOR_PORTFOLIO_INDEPENDENT_VALIDATION.json"
)
T0 = OUT / "P1_S4_FORMAL_EXECUTION_T0.json"
AUTH = OUT / "P1_S4_FORMAL_EXECUTION_AUTHORIZATION.json"
VALIDATION = OUT / "P1_S4_FORMAL_CONTROL_INDEPENDENT_VALIDATION.json"
SERVICE_IDENTITY = (
    "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
)


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUT.exists():
        raise SystemExit("P1_R6R2_S4_CONTROL_OUTPUT_NOT_FRESH")
    old_t0 = load(OLD_T0)
    track_a = load(TRACK_A_STATUS)
    selector_freeze = load(SELECTOR_FREEZE)
    selector_validation = load(SELECTOR_VALIDATION)
    order = rows(ORDER)
    inventory = rows(INVENTORY)
    candidates = rows(CANDIDATES)
    if not (
        old_t0["status"] == "P1_S4_FORMAL_1296_READY"
        and len(order) == 1296
        and len(inventory) == 54
        and len(candidates) == 432
        and track_a["status"]
        == "P1_R6R2_S4_S6_TRACK_A_EXACT_RESTORE_RECOVERY_COMPLETE"
        and selector_freeze["status"]
        == "P1_R6R2_SELECTOR_PORTFOLIO_FROZEN_BEFORE_S4"
        and selector_validation["status"]
        == "P1_R6R2_SELECTOR_PORTFOLIO_INDEPENDENT_VALIDATION_PASS"
    ):
        raise SystemExit("P1_R6R2_S4_CONTROL_GATE_BLOCKED")
    OUT.mkdir()
    t0 = {
        **{
            key: value
            for key, value in old_t0.items()
            if key not in {"created_at_utc", "source_sha256", "t0_sha256"}
        },
        "schema_version": "c3g_p1_r6r2_s4_formal_execution_t0_v1",
        "status": "P1_S4_FORMAL_1296_READY",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "fresh_control_output": str(OUT.relative_to(ROOT)),
        "fresh_formal_output": str((OUT / "s4_formal_execution").relative_to(ROOT)),
        "source_sha256": {
            **old_t0["source_sha256"],
            "track_a_status": sha256_file(TRACK_A_STATUS),
            "selector_freeze": sha256_file(SELECTOR_FREEZE),
            "selector_validation": sha256_file(SELECTOR_VALIDATION),
        },
    }
    t0["t0_sha256"] = sha256_json(t0)
    atomic_json(T0, t0)

    auth = {
        "schema_version": "c3g_p1_r6r2_s4_formal_execution_authorization_v1",
        "status": "P1_S4_FORMAL_1296_EXPLICITLY_AUTHORIZED",
        "authorization_scope": "one-time fresh 54x8x3 formal execution",
        "user_authorization": (
            "C3G-P1-R6R2-S4-S6 continuously executes Track A through F; "
            "continue running after Track A and freeze all selectors before S4."
        ),
        "fresh_output_path": str((OUT / "s4_formal_execution").relative_to(ROOT)),
        "service_identity_sha256": SERVICE_IDENTITY,
        "formal_workload": {
            "parents": 54,
            "formal_k": 8,
            "repeats": 3,
            "branches": 1296,
        },
        "historical_reuse": 0,
        "automatic_retry": False,
        "source_sha256": {
            "t0": sha256_file(T0),
            "execution_order": sha256_file(ORDER),
            "parent_inventory": sha256_file(INVENTORY),
            "candidate_contract": sha256_file(CANDIDATES),
            "formal_runner": sha256_file(
                ROOT / "scripts/run_c3g_p1_s4_formal_1296.py"
            ),
            "formal_supervisor": sha256_file(
                ROOT / "scripts/supervise_c3g_p1_s4_formal_1296.py"
            ),
            "track_a_status": sha256_file(TRACK_A_STATUS),
            "selector_freeze": sha256_file(SELECTOR_FREEZE),
            "selector_validation": sha256_file(SELECTOR_VALIDATION),
        },
    }
    auth["authorization_sha256"] = sha256_json(auth)
    atomic_json(AUTH, auth)

    expected_coordinates = {
        (f"P1S3P-{parent:03d}", candidate, repeat)
        for parent in range(54)
        for candidate in range(8)
        for repeat in range(3)
    }
    observed = {
        (row["parent_id"], int(row["candidate_id"]), int(row["repeat_id"]))
        for row in order
    }
    checks = {
        "t0_self_hash_exact": t0["t0_sha256"]
        == sha256_json({key: value for key, value in t0.items() if key != "t0_sha256"}),
        "authorization_self_hash_exact": auth["authorization_sha256"]
        == sha256_json(
            {key: value for key, value in auth.items() if key != "authorization_sha256"}
        ),
        "workload_1296_exact": len(order) == 1296
        and observed == expected_coordinates,
        "inventory_54_exact": len(inventory) == 54,
        "candidate_contract_432_exact": len(candidates) == 432,
        "frozen_order_and_contract_hashes_exact": auth["source_sha256"][
            "execution_order"
        ]
        == old_t0["source_sha256"]["execution_order"]
        and auth["source_sha256"]["candidate_contract"]
        == old_t0["source_sha256"]["candidate_contract"],
        "track_a_pass": track_a["status"]
        == "P1_R6R2_S4_S6_TRACK_A_EXACT_RESTORE_RECOVERY_COMPLETE",
        "selectors_frozen_and_validated": selector_freeze["status"]
        == "P1_R6R2_SELECTOR_PORTFOLIO_FROZEN_BEFORE_S4"
        and selector_validation["checks_passed"]
        == selector_validation["checks_total"],
        "fresh_paths": not (OUT / "s4_formal_execution").exists()
        and not (OUT / "P1_S4_FORMAL_PREFLIGHT.json").exists(),
        "reuse_retry_zero": auth["historical_reuse"] == 0
        and auth["automatic_retry"] is False,
    }
    validation = {
        "schema_version": "c3g_p1_r6r2_s4_control_independent_validation_v1",
        "status": (
            "P1_R6R2_S4_CONTROL_INDEPENDENT_VALIDATION_PASS"
            if all(checks.values())
            else "P1_R6R2_S4_CONTROL_INDEPENDENT_VALIDATION_FAIL"
        ),
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "source_sha256": {
            "t0": sha256_file(T0),
            "authorization": sha256_file(AUTH),
            "order": sha256_file(ORDER),
            "inventory": sha256_file(INVENTORY),
            "candidate_contract": sha256_file(CANDIDATES),
        },
    }
    validation["validation_sha256"] = sha256_json(validation)
    atomic_json(VALIDATION, validation)
    print(validation["status"])
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
