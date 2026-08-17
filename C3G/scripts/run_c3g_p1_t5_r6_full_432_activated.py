#!/usr/bin/env python3
"""Authorization-gated R6 full-432 execution using the frozen R5 runtime."""

from __future__ import annotations

import copy
import json
import os
import shutil
from datetime import datetime, timezone
from pathlib import Path

from c3g.experiments.c3g_p1_t5_r5_runtime import runtime_identity
from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
)
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
AUTH = P1 / "P1_T5_R6_EXPLICIT_EXECUTION_AUTHORIZATION.json"
T0 = P1 / "P1_T5_R6_EXECUTION_T0.json"
PROTOCOL = P1 / "P1_T5_R3_FULL_432_RESTART_PROTOCOL.json"
ORDER = P1 / "P1_T5_V3_K8_EXECUTION_ORDER.jsonl"
INVENTORY = P1 / "P1_T4_D4_REPAIRED_PARENT_INVENTORY_V3.jsonl"
CANDIDATES = P1 / "P1_T5_V3_K8_CANDIDATE_IDENTITY_ROWS.jsonl"
METRICS = P1 / "P1_T5_V3_K8_METRICS_AND_ROUTES.json"
CONTRACT = P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json"
R5 = P1 / "p1_t5_r5_runtime_recovery_v1"
OUTPUT = P1 / "p1_t5_r6_full_432_execution_v1"
WORK = P1 / "p1_t5_r6_full_432_work_v1"
PREFLIGHT = P1 / "P1_T5_R6_FULL_432_EXECUTION_PREFLIGHT.json"
EXPECTED_ORDER = "1767adc1407729c901b9242ffba513d44d6dd154d57115fa92b09aad1b21be96"
EXPECTED_SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [
        json.loads(line) for line in path.read_text().splitlines() if line.strip()
    ]


def atomic_json(path: Path, value: dict) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(
        json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary.replace(path)


def authorization_guard() -> tuple[dict, dict]:
    identity = runtime_identity(import_modules=True)
    if (
        os.environ.get("C3G_DEVICE") != "cpu"
        or os.environ.get("CUDA_VISIBLE_DEVICES") != ""
    ):
        raise SystemExit("P1_T5_R6_CPU_GUARD_FAIL")
    if not AUTH.is_file():
        raise SystemExit("P1_T5_R6_FULL_432_EXECUTION_NOT_AUTHORIZED")
    if OUTPUT.exists() or WORK.exists() or PREFLIGHT.exists():
        raise SystemExit("P1_T5_R6_FORMAL_PATH_NOT_FRESH")
    auth = load(AUTH)
    t0 = load(T0)
    if (
        auth.get("status") != "P1_T5_R6_FULL_432_EXPLICITLY_AUTHORIZED_ONCE"
        or auth.get("authorization_sha256")
        != sha256_json(
            {key: value for key, value in auth.items() if key != "authorization_sha256"}
        )
        or auth.get("source_sha256", {}).get("activated_runner")
        != sha256_file(Path(__file__))
        or auth.get("source_sha256", {}).get("formal_supervisor")
        != sha256_file(ROOT / "scripts/supervise_c3g_p1_t5_r6_full_432.py")
        or auth.get("source_sha256", {}).get("r6_t0") != sha256_file(T0)
        or t0.get("status")
        != "P1_T5_R6_FULL_432_READY_AWAITING_EXPLICIT_AUTHORIZATION"
        or any(t0.get("execution_counters", {}).values())
    ):
        raise SystemExit("P1_T5_R6_AUTHORIZATION_OR_T0_INVALID")
    return auth, identity


def preflight(auth: dict, identity: dict) -> dict:
    protocol = load(PROTOCOL)
    order = rows(ORDER)
    candidates = rows(CANDIDATES)
    metrics = load(METRICS)
    contract = load(CONTRACT)
    reconstruction = load(R5 / "P1_T5_R5_18_PARENT_RECONSTRUCTION_REPORT.json")
    runtime_report = load(R5 / "P1_T5_R5_FORMAL_CHILD_IMPORT_REPORT.json")
    config_raw = load(ROOT / "configs/external_policy_identity.json")
    client = ExternalPolicyServiceClient(
        ExternalPolicyServiceConfig.from_mapping(config_raw)
    )
    health = dict(client.health())
    live_identity = client.identity().to_dict()
    live_identity_sha = sha256_json(live_identity)
    vector_sidecars = auth["exact_vector_sidecars"]
    expected_coordinates = {
        (f"P1D4R-{parent:02d}", candidate, repeat)
        for parent in range(18)
        for candidate in range(8)
        for repeat in range(3)
    }
    observed_coordinates = {
        (row["parent_id"], int(row["candidate_id"]), int(row["repeat_id"]))
        for row in order
    }
    candidate_coordinates = {
        (row["parent_id"], int(row["candidate_id"])) for row in candidates
    }
    frozen_packages = runtime_report["runtime_identity"]["packages"]
    checks = {
        "01_child_executable_exact": identity["python_executable"]
        == "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python",
        "02_prefixes_exact": identity["sys_prefix"]
        == "/home/yixiuhong/.conda/envs/pi0lerobot"
        and identity["conda_prefix"]
        == "/home/yixiuhong/.conda/envs/pi0lerobot",
        "03_import_libero_pass": "libero" in identity["packages"],
        "04_import_robosuite_pass": "robosuite" in identity["packages"],
        "05_import_mujoco_pass": "mujoco" in identity["packages"],
        "06_module_identity_exact": all(
            identity["packages"][name]["version"] == frozen_packages[name]["version"]
            and identity["packages"][name]["module_file"]
            == frozen_packages[name]["module_file"]
            and identity["packages"][name]["module_sha256"]
            == frozen_packages[name]["module_sha256"]
            for name in ("libero", "robosuite", "mujoco")
        ),
        "07_r5_runtime_identity_undrifted": auth["source_sha256"]["runtime_identity"]
        == sha256_file(R5 / "P1_T5_R5_FORMAL_CHILD_IMPORT_REPORT.json"),
        "08_exact_vector_sidecars": len(contract["parents"]) == 18
        and len(vector_sidecars) == 18
        and all(
            (ROOT / row["path"]).is_file()
            and sha256_file(ROOT / row["path"]) == row["sha256"]
            for row in vector_sidecars
        ),
        "09_parent_reconstruction_authority": reconstruction["status"]
        == "P1_T5_R5_18_PARENT_RECONSTRUCTION_PASS"
        and reconstruction["parents_passed"] == 18,
        "10_coordinates_432_exact": len(order) == 432
        and observed_coordinates == expected_coordinates
        and all(row["execution_index"] == index for index, row in enumerate(order)),
        "11_execution_order_hash_exact": sha256_file(ORDER) == EXPECTED_ORDER,
        "12_historical_reuse_zero": protocol["formal_workload"]["historical_reuse"]
        == 0,
        "13_r1_prefix_reuse_zero": protocol["formal_workload"][
            "r1_complete_prefix_reuse"
        ]
        == 0,
        "14_incomplete_reuse_zero": protocol["formal_workload"][
            "r1_incomplete_branch_reuse"
        ]
        == 0,
        "15_candidate_mapping_exact": len(candidates) == 144
        and candidate_coordinates
        == {
            (f"P1D4R-{parent:02d}", candidate)
            for parent in range(18)
            for candidate in range(8)
        },
        "16_fraction_exact": all(row["formal_fraction"] == 0.5 for row in candidates),
        "17_repeats_exact": {int(row["repeat_id"]) for row in order} == {0, 1, 2},
        "18_k2_exact": metrics["simple_baselines"]["preregistered_k2_portfolio"]
        == [1, 5],
        "19_service_health_pass": health.get("status") == "healthy"
        and health.get("policy_loaded") is True,
        "20_service_identity_exact": live_identity_sha
        == EXPECTED_SERVICE
        == config_raw["identity_response_sha256"]
        == auth["frozen_service_identity_sha256"],
        "21_timeout_120": config_raw["timeout_seconds"] == 120.0,
        "22_formal_paths_fresh": not OUTPUT.exists()
        and not WORK.exists()
        and shutil.disk_usage(ROOT).free > 10 * 1024**3,
        "23_cpu_guard_pass": os.environ.get("C3G_DEVICE") == "cpu"
        and os.environ.get("CUDA_VISIBLE_DEVICES") == ""
        and identity["cpu_glx_environment"]["MUJOCO_GL"] == "glx"
        and identity["cpu_glx_environment"]["LIBGL_ALWAYS_SOFTWARE"] == "1",
        "24_training_mutation_calibration_locked_zero": all(
            value == 0 for value in protocol["formal_counters"].values()
        )
        and load(P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json")[
            "selector_critic_opportunity_training"
        ]
        == 0
        and load(P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json")["generator_mutation"]
        == 0
        and load(P1 / "P1_T5_V3_K8_PROTOCOL_STATUS.json")["calibration_locked"]
        == 0,
    }
    report = {
        "schema_version": "c3g_p1_t5_r6_formal_preflight_v1",
        "status": "P1_T5_R6_FULL_432_EXECUTION_READY"
        if all(checks.values())
        else "P1_T5_R6_FULL_432_EXECUTION_PREFLIGHT_BLOCKED",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "starting_coordinate": order[0],
        "live_runtime_identity": identity,
        "live_service": {
            "health": health,
            "identity_sha256": live_identity_sha,
            "control_requests": 2,
            "formal_provider_inference": 0,
        },
        "formal_counters_before_execution": {
            "simulator_resets": 0,
            "env_steps": 0,
            "candidate_executions": 0,
            "provider_inferences": 0,
            "historical_outcome_reads": 0,
        },
        "automatic_retry": False,
        "source_sha256": {
            "authorization": sha256_file(AUTH),
            "r6_t0": sha256_file(T0),
            "protocol": sha256_file(PROTOCOL),
            "order": sha256_file(ORDER),
            "inventory": sha256_file(INVENTORY),
            "candidate_contract": sha256_file(CANDIDATES),
            "metrics_routes": sha256_file(METRICS),
            "exact_vector_contract": sha256_file(CONTRACT),
            "activated_runner": sha256_file(Path(__file__)),
            "formal_supervisor": sha256_file(
                ROOT / "scripts/supervise_c3g_p1_t5_r6_full_432.py"
            ),
        },
    }
    report["preflight_sha256"] = sha256_json(report)
    atomic_json(PREFLIGHT, report)
    if report["status"] != "P1_T5_R6_FULL_432_EXECUTION_READY":
        raise SystemExit("P1_T5_R6_FULL_432_EXECUTION_PREFLIGHT_BLOCKED")
    return protocol


def execute(protocol: dict) -> int:
    adapted = copy.deepcopy(protocol)
    workload = adapted["formal_workload"]
    if workload["new_branches"] != 432 or workload["branches"] != 432:
        raise SystemExit("P1_T5_R6_WORKLOAD_DRIFT")
    workload["new_simulator_branches"] = workload["new_branches"]
    from scripts import run_c3g_p1_t5_v3_k8_guarded as engine

    engine.OUTPUT = OUTPUT
    engine.INVENTORY = INVENTORY
    engine.ORDER = ORDER
    return int(engine.execute_authorized(adapted))


def main() -> int:
    auth, identity = authorization_guard()
    return execute(preflight(auth, identity))


if __name__ == "__main__":
    raise SystemExit(main())

