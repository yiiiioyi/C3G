#!/usr/bin/env python3
"""Create the one-time R6 authorization for the fresh full-432 execution."""

from __future__ import annotations

import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
R5 = P1 / "p1_t5_r5_runtime_recovery_v1"
AUTH = P1 / "P1_T5_R6_EXPLICIT_EXECUTION_AUTHORIZATION.json"
FORMAL_OUTPUT = P1 / "p1_t5_r6_full_432_execution_v1"
WORK = P1 / "p1_t5_r6_full_432_work_v1"
USER_AUTHORIZATION = Path(
    "/home/yixiuhong/.codex/attachments/"
    "d8e233e9-d721-4ca9-8779-44bcbf0892ed/pasted-text-1.txt"
)


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if AUTH.exists() or FORMAL_OUTPUT.exists() or WORK.exists():
        raise SystemExit("P1_T5_R6_AUTHORIZATION_OR_FORMAL_PATH_NOT_FRESH")
    paths = {
        "r5_final_status": P1 / "P1_T5_R5_FINAL_STATUS.json",
        "r5_independent_validation": P1
        / "P1_T5_R5_FINAL_INDEPENDENT_VALIDATION.json",
        "runtime_identity": R5 / "P1_T5_R5_FORMAL_CHILD_IMPORT_REPORT.json",
        "runtime_contract": R5 / "P1_T5_R5_FORMAL_LAUNCH_RUNTIME_CONTRACT.json",
        "reset_smoke": R5 / "P1_T5_R5_ONE_RESET_SMOKE_REPORT.json",
        "reconstruction": R5 / "P1_T5_R5_18_PARENT_RECONSTRUCTION_REPORT.json",
        "r6_t0": P1 / "P1_T5_R6_EXECUTION_T0.json",
        "r3_status": P1 / "P1_T5_R3_PROTOCOL_STATUS.json",
        "blind_view": P1 / "p1_t5_r3_blind_view_v1/blind_view.json",
        "blind_access_log": P1 / "p1_t5_r3_blind_view_v1/access_log.json",
        "exact_vector_contract": P1
        / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json",
        "formal_protocol": P1 / "P1_T5_R3_FULL_432_RESTART_PROTOCOL.json",
        "execution_order": P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl",
        "candidate_contract": P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl",
        "metrics_routes": P1 / "P1_T5_V3_K8_METRICS_AND_ROUTES.json",
        "activated_runner": ROOT
        / "scripts/run_c3g_p1_t5_r6_full_432_activated.py",
        "formal_supervisor": ROOT / "scripts/supervise_c3g_p1_t5_r6_full_432.py",
        "frozen_guard_stub": ROOT / "scripts/run_c3g_p1_t5_r6_full_432_guarded.py",
        "frozen_r5_supervisor": ROOT
        / "scripts/supervise_c3g_p1_t5_r5_runtime_acceptance.py",
        "user_authorization": USER_AUTHORIZATION,
    }
    if any(not path.is_file() for path in paths.values()):
        raise SystemExit("P1_T5_R6_AUTHORIZATION_AUTHORITY_MISSING")
    final_status = load(paths["r5_final_status"])
    validation = load(paths["r5_independent_validation"])
    runtime = load(paths["runtime_identity"])
    smoke = load(paths["reset_smoke"])
    reconstruction = load(paths["reconstruction"])
    t0 = load(paths["r6_t0"])
    r3 = load(paths["r3_status"])
    access = load(paths["blind_access_log"])
    protocol = load(paths["formal_protocol"])
    if (
        final_status["status"]
        != "P1_T5_R5_FROZEN_SIMULATOR_RUNTIME_RECOVERED_FULL_432_READY_AWAITING_EXPLICIT_AUTHORIZATION"
        or validation["status"] != "PASS"
        or runtime["status"] != "P1_T5_R5_FORMAL_CHILD_IMPORT_PASS"
        or smoke["status"] != "P1_T5_R5_ONE_RESET_SMOKE_PASS"
        or reconstruction["status"]
        != "P1_T5_R5_18_PARENT_RECONSTRUCTION_PASS"
        or reconstruction["parents_passed"] != 18
        or t0["status"]
        != "P1_T5_R6_FULL_432_READY_AWAITING_EXPLICIT_AUTHORIZATION"
        or any(t0["execution_counters"].values())
        or t0["old_outcomes_read"] != 0
        or r3["status"]
        != "P1_T5_R3_BLIND_FIREWALL_PASS_FULL_432_RESTART_READY_AWAITING_EXPLICIT_AUTHORIZATION"
        or access["forbidden_access_count"] != 0
        or access["r1_branch_result_directory_access_count"] != 0
        or protocol["formal_workload"]["branches"] != 432
        or protocol["formal_workload"]["historical_reuse"] != 0
        or protocol["formal_workload"]["r1_complete_prefix_reuse"] != 0
        or protocol["formal_workload"]["r1_incomplete_branch_reuse"] != 0
        or any(protocol["formal_counters"].values())
    ):
        raise SystemExit("P1_T5_R6_AUTHORIZATION_PRECONDITION_FAIL")
    sidecars = sorted((P1 / "p1_t5_r0_exact_vectors_v1").glob("P1D4R-*.npy"))
    if len(sidecars) != 18:
        raise SystemExit("P1_T5_R6_VECTOR_SIDECAR_COUNT_FAIL")
    value = {
        "schema_version": "c3g_p1_t5_r6_full_432_authorization_v1",
        "status": "P1_T5_R6_FULL_432_EXPLICITLY_AUTHORIZED_ONCE",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "user_authorization_verbatim": USER_AUTHORIZATION.read_text(
            encoding="utf-8"
        ),
        "user_authorization_source_sha256": sha256_file(USER_AUTHORIZATION),
        "one_time": True,
        "starting_execution_index": 0,
        "formal_workload": 432,
        "parents": 18,
        "formal_k": 8,
        "repeats": 3,
        "fraction": 0.5,
        "k2": [1, 5],
        "historical_72_reuse": 0,
        "r1_prefix_reuse": 0,
        "r4_incomplete_reuse": 0,
        "automatic_retry": False,
        "frozen_python": "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python",
        "frozen_service_identity_sha256": (
            "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
        ),
        "fresh_output_path": FORMAL_OUTPUT.relative_to(ROOT).as_posix(),
        "fresh_work_path": WORK.relative_to(ROOT).as_posix(),
        "source_sha256": {
            name: sha256_file(path) for name, path in paths.items()
        },
        "exact_vector_sidecars": [
            {
                "parent_id": path.stem,
                "path": path.relative_to(ROOT).as_posix(),
                "sha256": sha256_file(path),
            }
            for path in sidecars
        ],
        "execution_order_sha256": sha256_file(paths["execution_order"]),
        "pre_authorization_counters": {
            "formal_simulator_reset": 0,
            "formal_env_step": 0,
            "formal_candidate_execution": 0,
            "formal_provider_inference": 0,
            "historical_outcome_read": 0,
        },
        "forbidden": {
            "historical_outcome_read": True,
            "historical_or_incomplete_reuse": True,
            "automatic_retry": True,
            "python_environment_mutation": True,
            "perturbation_or_candidate_contract_mutation": True,
            "training_or_generator_mutation": True,
            "calibration_or_locked": True,
        },
    }
    if value["execution_order_sha256"] != (
        "1767adc1407729c901b9242ffba513d44d6dd154d57115fa92b09aad1b21be96"
    ):
        raise SystemExit("P1_T5_R6_EXECUTION_ORDER_HASH_FAIL")
    value["authorization_sha256"] = sha256_json(value)
    atomic_json(AUTH, value)
    print(value["status"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

