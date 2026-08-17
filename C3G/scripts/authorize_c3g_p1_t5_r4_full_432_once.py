#!/usr/bin/env python3
"""Create the one-time R4 authorization lock for the frozen full-432 restart."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


REPO = Path(__file__).resolve().parents[1]
P1 = REPO / "outputs/c3g_p1_task_perturbation_feasibility_v1"
AUTH = P1 / "P1_T5_R3_FULL_432_EXPLICIT_EXECUTION_AUTHORIZATION.json"
OUTPUT = P1 / "p1_t5_r3_full_432_restart_execution"
WORK = P1 / "p1_t5_r4_full_432_work"

USER_AUTHORIZATION_PATH = REPO / "protocols/P1_T5_R4_USER_AUTHORIZATION.md"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
    ).hexdigest()


def main() -> None:
    if AUTH.exists() or OUTPUT.exists() or WORK.exists():
        raise SystemExit("R4_AUTHORIZATION_OR_OUTPUT_OR_WORK_NOT_FRESH")
    paths = {
        "r3_status": P1 / "P1_T5_R3_PROTOCOL_STATUS.json",
        "r3_independent_validation": P1 / "P1_T5_R3_INDEPENDENT_VALIDATION.json",
        "blind_view": P1 / "p1_t5_r3_blind_view_v1/blind_view.json",
        "blind_access_log": P1 / "p1_t5_r3_blind_view_v1/access_log.json",
        "blindness_tests": P1 / "P1_T5_R3_BLINDNESS_TEST_REPORT.json",
        "service_stability": P1
        / "P1_T5_R3_SERVICE_STABILITY_AND_EQUIVALENCE.json",
        "protocol": P1 / "P1_T5_R3_FULL_432_RESTART_PROTOCOL.json",
        "guarded_runner": REPO / "scripts/run_c3g_p1_t5_r4_full_432_guarded.py",
        "exact_vector_contract": P1
        / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json",
        "execution_order": P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl",
        "inventory": P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl",
        "user_authorization": USER_AUTHORIZATION_PATH,
    }
    if any(not path.is_file() for path in paths.values()):
        raise SystemExit("R4_AUTHORIZATION_AUTHORITY_MISSING")
    status = json.loads(paths["r3_status"].read_text())
    validation = json.loads(paths["r3_independent_validation"].read_text())
    access = json.loads(paths["blind_access_log"].read_text())
    service = json.loads(paths["service_stability"].read_text())
    protocol = json.loads(paths["protocol"].read_text())
    if (
        status["status"]
        != "P1_T5_R3_BLIND_FIREWALL_PASS_FULL_432_RESTART_READY_AWAITING_EXPLICIT_AUTHORIZATION"
        or validation["status"] != "PASS"
        or access["forbidden_access_count"] != 0
        or access["r1_branch_result_directory_access_count"] != 0
        or service["status"] != "P1_T5_R3_SERVICE_STABILITY_PASS"
        or protocol["formal_workload"]["branches"] != 432
        or any(protocol["formal_counters"].values())
    ):
        raise SystemExit("R4_AUTHORIZATION_PRECONDITION_FAIL")
    vector_dir = P1 / "p1_t5_r0_exact_vectors_v1"
    sidecars = sorted(vector_dir.glob("P1D4R-*.npy"))
    if len(sidecars) != 18:
        raise SystemExit("R4_EXACT_VECTOR_SIDECAR_COUNT_FAIL")
    authorization = {
        "schema_version": "c3g_p1_t5_r4_full_432_authorization_v1",
        "status": "P1_T5_R3_FULL_432_EXPLICIT_EXECUTION_AUTHORIZED_ONCE",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "user_authorization_verbatim": USER_AUTHORIZATION_PATH.read_text(
            encoding="utf-8"
        ),
        "user_authorization_source_sha256": sha(USER_AUTHORIZATION_PATH),
        "one_time": True,
        "formal_workload": 432,
        "historical_reuse": 0,
        "r1_complete_prefix_reuse": 0,
        "r1_incomplete_branch_reuse": 0,
        "historical_72_reuse": 0,
        "automatic_retry": False,
        "starting_execution_index": 0,
        "protocol_sha256": sha(paths["protocol"]),
        "status_sha256": sha(paths["r3_status"]),
        "r3_independent_validation_sha256": sha(
            paths["r3_independent_validation"]
        ),
        "blind_view_sha256": sha(paths["blind_view"]),
        "blind_access_log_sha256": sha(paths["blind_access_log"]),
        "blindness_test_report_sha256": sha(paths["blindness_tests"]),
        "service_stability_sha256": sha(paths["service_stability"]),
        "guarded_runner_sha256": sha(paths["guarded_runner"]),
        "exact_vector_contract_sha256": sha(paths["exact_vector_contract"]),
        "exact_vector_sidecars": [
            {
                "parent_id": path.stem,
                "path": str(path.relative_to(REPO)),
                "sha256": sha(path),
            }
            for path in sidecars
        ],
        "execution_order_sha256": sha(paths["execution_order"]),
        "inventory_sha256": sha(paths["inventory"]),
        "frozen_service_identity_sha256": service["fixed_action_rows"][0][
            "identity_sha256"
        ],
        "fresh_output_path": str(OUTPUT.relative_to(REPO)),
        "fresh_work_path": str(WORK.relative_to(REPO)),
        "pre_authorization_counters": {
            "simulator_resets": 0,
            "env_steps": 0,
            "formal_provider_inferences": 0,
            "formal_candidate_executions": 0,
            "old_result_reads": 0,
        },
        "forbidden_operations": {
            "old_branch_reuse": True,
            "old_result_read": True,
            "automatic_retry": True,
            "contract_mutation": True,
            "training": True,
            "generator_mutation": True,
            "calibration_locked": True,
        },
    }
    if (
        authorization["execution_order_sha256"]
        != "1767adc1407729c901b9242ffba513d44d6dd154d57115fa92b09aad1b21be96"
    ):
        raise SystemExit("R4_EXECUTION_ORDER_HASH_FAIL")
    authorization["authorization_sha256"] = canonical(authorization)
    AUTH.write_text(
        json.dumps(authorization, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
