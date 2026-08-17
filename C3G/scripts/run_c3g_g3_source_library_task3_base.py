#!/usr/bin/env python3
"""Collect task3 Base-only source successes once under the frozen G3 protocol."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import traceback
from datetime import datetime, timezone
from pathlib import Path

from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
PREREG = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration"
PROTOCOL = PREREG / "G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL.json"
AUTHORIZATION = PREREG / "G3_SOURCE_LIBRARY_EXPANSION_AUTHORIZATION.json"
VALIDATION = PREREG / "G3_SOURCE_LIBRARY_EXPANSION_INDEPENDENT_VALIDATION.json"
OUT = ROOT / "outputs/c3g_g3_source_library_expansion/task3_base_collection_v1"
T0 = OUT / "G3_TASK3_BASE_COLLECTION_T0.json"
PROGRESS = OUT / "progress.json"
COMPLETION = OUT / "G3_TASK3_BASE_COLLECTION_COMPLETION.json"
FAILURE = OUT / "G3_TASK3_BASE_COLLECTION_FAILURE.json"
PARENTS = OUT / "screened_parents"
V4_RUNNER = ROOT / "scripts/run_c3g_ofg_r1_base_screen_suffix_recovery_v4.py"
V4_RUNNER_SHA256 = "36d5da8ab2ff236ba2ad7922294ef636e1a02c4b0da581d307f4652898fe6005"
V3_RUNNER = ROOT / "scripts/run_c3g_ofg_r1_base_screen_preflight_compatibility_v3.py"
V3_RUNNER_SHA256 = "535ff5b9a13065ca35a5e2c2642abd8ead1a537db0cc15b340b9d9a2a508e7ee"
CONTROL = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"
CONFIG = ROOT / "configs/external_policy_identity.json"
FIXED_AUTHORITY = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/P1_T5_R3_FIXED_PROBE_AUTHORITY.json"
REQUIRED_ENVIRONMENT = {
    "MUJOCO_GL": "glx",
    "PYOPENGL_PLATFORM": "glx",
    "LIBGL_ALWAYS_SOFTWARE": "1",
    "C3G_DEVICE": "cpu",
    "CUDA_VISIBLE_DEVICES": "",
}


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def load_v4_impl() -> dict:
    if sha256_file(V4_RUNNER) != V4_RUNNER_SHA256:
        raise RuntimeError("G3_SOURCE_TASK3_V4_RUNNER_IDENTITY_MISMATCH")
    namespace: dict = {
        "__file__": str(V4_RUNNER),
        "__name__": "c3g_g3_source_task3_v4_wrapper",
        "__package__": None,
    }
    exec(compile(V4_RUNNER.read_text(), str(V4_RUNNER), "exec"), namespace)
    implementation = namespace["load_v3_impl"]()
    return implementation


def load_authority() -> tuple[dict, dict, dict]:
    protocol = json.loads(PROTOCOL.read_text())
    authorization = json.loads(AUTHORIZATION.read_text())
    validation = json.loads(VALIDATION.read_text())
    checks = {
        "protocol_status": protocol.get("status") == "G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL_PASS_TASK3_BASE_COLLECTION_READY",
        "authorization_status": authorization.get("status") == "G3_SOURCE_LIBRARY_TASK3_BASE_COLLECTION_AUTHORIZED_ONCE",
        "protocol_hash": authorization.get("protocol_sha256") == sha256_file(PROTOCOL),
        "runner_hash": authorization.get("runner_sha256") == sha256_file(Path(__file__)),
        "validator_hash": authorization.get("validator_sha256") == sha256_file(ROOT / authorization["validator"]),
        "validation_pass": validation.get("status") == "PASS_TASK3_BASE_COLLECTION_READY",
        "validation_hash": validation.get("protocol_sha256") == sha256_file(PROTOCOL),
        "output_root": authorization.get("output_root") == str(OUT.relative_to(ROOT)),
        "candidate_forbidden": authorization.get("candidate_execution_authorized") is False and authorization.get("candidate_outcome_read_authorized") is False,
        "target_forbidden": authorization.get("target_outcome_read_authorized") is False,
        "automatic_retry_false": authorization.get("automatic_retry") is False,
        "fresh": not OUT.exists(),
    }
    if not all(checks.values()):
        raise RuntimeError(f"G3_SOURCE_TASK3_PREFLIGHT_BLOCKED:{checks}")
    OUT.mkdir(parents=True)
    atomic_json(T0, {
        "schema_version": "c3g_g3_source_task3_base_collection_t0_v1",
        "status": "G3_SOURCE_TASK3_BASE_COLLECTION_PREFLIGHT_STARTED",
        "checks": checks,
        "simulator_resets": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "candidate_outcome_reads": 0,
        "target_outcome_fields_read": 0,
        "automatic_retry": False,
    })
    return protocol, authorization, validation


def service_preflight() -> tuple[ExternalPolicyServiceClient, dict]:
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(json.loads(CONFIG.read_text())))
    health, identities, probes = [], [], []
    authority = json.loads(FIXED_AUTHORITY.read_text())
    observation = (ROOT / authority["observation_file"]).read_bytes()
    for index in range(3):
        health.append(dict(client.health()))
        identities.append(client.identity().to_dict())
        _, _, _, metadata = client.infer(
            observation_bytes=observation,
            instruction=authority["instruction"],
            deterministic_seed=0,
            request_id=f"g3-source-task3-preflight-{index}",
        )
        probes.append(metadata)
    checks = {
        "health_three": all(row.get("status") in {"ok", "healthy"} for row in health),
        "identity_three_exact": len({json.dumps(row, sort_keys=True) for row in identities}) == 1,
        "fixed_probe_three_exact": all(
            row.get("raw_action_hash") == authority["raw_action_hash"]
            and row.get("postprocessed_action_hash") == authority["postprocessed_action_hash"]
            and row.get("environment_action_hash") == authority["environment_action_hash"]
            for row in probes
        ),
    }
    atomic_json(T0, {
        "schema_version": "c3g_g3_source_task3_base_collection_t0_v1",
        "status": "G3_SOURCE_TASK3_BASE_COLLECTION_READY" if all(checks.values()) else "G3_SOURCE_TASK3_BASE_COLLECTION_PREFLIGHT_BLOCKED",
        "checks": checks,
        "service_health": health,
        "service_identity": identities[0] if identities else None,
        "fixed_probe": probes,
        "simulator_resets": 0,
        "provider_requests": len(probes),
        "candidate_executions": 0,
        "candidate_outcome_reads": 0,
        "target_outcome_fields_read": 0,
        "automatic_retry": False,
    })
    if not all(checks.values()):
        raise RuntimeError(f"G3_SOURCE_TASK3_SERVICE_PREFLIGHT_BLOCKED:{checks}")
    return client, identities[0]


def main() -> int:
    client = None
    new_records: list[dict] = []
    try:
        protocol, authorization, validation = load_authority()
        implementation = load_v4_impl()
        implementation.update({"OUT": OUT, "PARENTS": PARENTS})
        client, service_identity = service_preflight()
        registry = json.loads((CONTROL / "OFG_TASK_REGISTRY.json").read_text())
        tasks = {row["registry_id"]: row for row in registry["tasks"]}
        task = tasks["OFG-RESERVE-1"]
        coordinates = sorted(
            [row for row in protocol["source_support"]["task3"]["fixed_order"]],
            key=lambda row: int(row["screen_order_index"]),
        )
        PARENTS.mkdir(parents=True)
        stable_successes: list[str] = []
        stable_failures: list[str] = []
        unstable: list[str] = []
        for coordinate in coordinates:
            item = implementation["screen_coordinate"](client, task, coordinate, service_identity)
            new_records.append(item)
            if item["base_classification"] == "STABLE_SUCCESS":
                stable_successes.append(item["parent_id"])
            elif item["base_classification"] == "STABLE_FAILURE":
                stable_failures.append(item["parent_id"])
            else:
                unstable.append(item["parent_id"])
            atomic_json(PROGRESS, {
                "schema_version": "c3g_g3_source_task3_base_collection_progress_v1",
                "completed_parents": len(new_records),
                "completed_branches": 2 * len(new_records),
                "active_task": "libero_spatial_swap/task3",
                "stable_successes": len(stable_successes),
                "stable_failures": len(stable_failures),
                "unstable": len(unstable),
                "candidate_executions": 0,
                "candidate_outcome_reads": 0,
                "target_outcome_fields_read": 0,
                "automatic_retry": False,
            })
            if len(stable_successes) >= int(authorization["stop_after_stable_successes"]):
                break
        enough = len(stable_successes) >= int(authorization["stop_after_stable_successes"])
        completion = {
            "schema_version": "c3g_g3_source_task3_base_collection_completion_v1",
            "status": "G3_SOURCE_TASK3_BASE_COLLECTION_PASS_TWO_STABLE_SUCCESSES" if enough else "G3_SOURCE_TASK3_SOURCE_SUPPORT_INSUFFICIENT_STOP",
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "screened_parent_count": len(new_records),
            "base_branch_count": 2 * len(new_records),
            "stable_success_parents": stable_successes,
            "stable_failure_parents": stable_failures,
            "unstable_parents": unstable,
            "max_rows": len(coordinates),
            "stop_after_stable_successes": authorization["stop_after_stable_successes"],
            "simulator_resets": len(new_records),
            "env_steps": sum(row["environment_steps"] for item in new_records for row in item["base_repeats"]),
            "provider_requests": 3 + sum(row["provider_requests"] for item in new_records for row in item["base_repeats"]),
            "candidate_executions": 0,
            "candidate_outcome_reads": 0,
            "target_outcome_fields_read": 0,
            "automatic_retry": False,
        }
        completion["completion_sha256"] = sha256_json(completion)
        atomic_json(COMPLETION, completion)
        return 0 if enough else 2
    except Exception as exc:
        OUT.mkdir(parents=True, exist_ok=True)
        atomic_json(FAILURE, {
            "schema_version": "c3g_g3_source_task3_base_collection_failure_v1",
            "status": "G3_SOURCE_TASK3_BASE_COLLECTION_INFRASTRUCTURE_HARD_STOP",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "traceback": traceback.format_exc(),
            "completed_parent_count": len(new_records),
            "candidate_executions": 0,
            "candidate_outcome_reads": 0,
            "target_outcome_fields_read": 0,
            "automatic_retry": False,
        })
        raise
    finally:
        if client is not None:
            close_client = getattr(client, "close", None)
            if callable(close_client):
                close_client()


if __name__ == "__main__":
    raise SystemExit(main())
