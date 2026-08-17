#!/usr/bin/env python3
"""C0: provider-only signal availability audit on one frozen observation."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
AUTHORITY = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/P1_T5_R3_FIXED_PROBE_AUTHORITY.json"
CONFIG = ROOT / "configs/external_policy_identity.json"
PROTOCOL = ROOT / "outputs/c3g_post_d1_staged_research_v1/a0_evidence_protocol_lock/POST_D1_STAGED_PROTOCOL.json"
SEED_PLAN = (0, 0, 0, 1, 2, 3, 4)


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def array_hash(value: np.ndarray) -> str:
    array = np.ascontiguousarray(value, dtype=np.float64)
    digest = hashlib.sha256()
    digest.update(str(array.shape).encode("ascii"))
    digest.update(array.tobytes())
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        raise SystemExit("C0_OUTPUT_NOT_FRESH")

    authority = json.loads(AUTHORITY.read_text())
    protocol = json.loads(PROTOCOL.read_text())
    config_raw = json.loads(CONFIG.read_text())
    observation_path = ROOT / authority["observation_file"]
    if protocol.get("status") != "POST_D1_A1_A3_STAGED_PROTOCOL_FROZEN":
        raise SystemExit("C0_PROTOCOL_NOT_FROZEN")
    if "C0_SIGNAL_ACCESS_AUDIT" not in protocol.get("next_authorized_stages", []):
        raise SystemExit("C0_NOT_AUTHORIZED")
    if sha256_file(observation_path) != authority["observation_sha256"]:
        raise SystemExit("C0_OBSERVATION_HASH_MISMATCH")

    output.mkdir(parents=True)
    request_plan = {
        "schema_version": "c3g_post_d1_c0_request_plan_v1",
        "status": "C0_REQUEST_PLAN_FROZEN_BEFORE_PROVIDER_ACCESS",
        "seed_plan": list(SEED_PLAN),
        "health_requests": 3,
        "identity_only_requests": 3,
        "inference_requests": len(SEED_PLAN),
        "inference_internal_identity_requests": len(SEED_PLAN),
        "planned_http_requests": 20,
        "simulator_reset": 0,
        "env_step": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "automatic_retry": False,
        "authority_sha256": sha256_file(AUTHORITY),
        "config_sha256": sha256_file(CONFIG),
        "protocol_sha256": sha256_file(PROTOCOL),
    }
    request_plan["plan_sha256"] = sha256_json(request_plan)
    atomic_json(output / "C0_REQUEST_PLAN.json", request_plan)

    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(config_raw))
    observation = observation_path.read_bytes()
    completed = {"health": 0, "identity_only": 0, "action_inference": 0}
    try:
        health = []
        for _ in range(3):
            health.append(dict(client.health()))
            completed["health"] += 1
        identities = []
        for _ in range(3):
            identities.append(client.identity().to_dict())
            completed["identity_only"] += 1
        raw_rows, post_rows, env_rows, metadata = [], [], [], []
        for index, seed in enumerate(SEED_PLAN):
            raw, post, environment, row = client.infer(
                observation_bytes=observation,
                instruction=authority["instruction"],
                deterministic_seed=seed,
                request_id=f"post-d1-c0-{index}-seed-{seed}",
            )
            raw_rows.append(raw)
            post_rows.append(post)
            env_rows.append(environment)
            metadata.append({**row, "probe_index": index, "deterministic_seed": seed})
            completed["action_inference"] += 1
    except Exception as exc:
        failure = {
            "schema_version": "c3g_post_d1_c0_failure_v1",
            "status": "C0_INFRASTRUCTURE_FAILURE_NO_AUTOMATIC_RETRY",
            "error_type": type(exc).__name__,
            "error": str(exc),
            "completed_high_level_requests": completed,
            "http_request_count_not_claimed_after_partial_failure": True,
            "automatic_retry": False,
            "simulator_reset": 0,
            "env_step": 0,
            "candidate_execution": 0,
            "outcome_read": 0,
        }
        failure["failure_sha256"] = sha256_json(failure)
        atomic_json(output / "C0_FAILURE.json", failure)
        return 2

    raw = np.stack(raw_rows)
    post = np.stack(post_rows)
    environment = np.stack(env_rows)
    np.save(output / "raw_action_chunks.npy", raw, allow_pickle=False)
    np.save(output / "postprocessed_action_chunks.npy", post, allow_pickle=False)
    np.save(output / "environment_action_chunks.npy", environment, allow_pickle=False)

    seed0_exact = all(
        array_hash(environment[index]) == array_hash(environment[0]) for index in (1, 2)
    )
    unique_by_seed = len({array_hash(environment[index]) for index in range(3, 7)})
    seed_means = environment[3:7].reshape(4, -1)
    dispersion_l2 = float(np.mean(np.linalg.norm(seed_means - seed_means.mean(axis=0), axis=1)))
    schema_fields = sorted(metadata[0])
    embedding_fields = [field for field in schema_fields if "embed" in field.lower() or "feature" in field.lower()]
    uncertainty_fields = [
        field for field in schema_fields
        if any(token in field.lower() for token in ("uncert", "entropy", "logprob", "variance", "covariance"))
    ]
    seed_signal_available = unique_by_seed > 1 and dispersion_l2 > 0.0
    fixed_authority_exact = all(
        metadata[index]["raw_action_hash"] == authority["raw_action_hash"]
        and metadata[index]["postprocessed_action_hash"] == authority["postprocessed_action_hash"]
        and metadata[index]["environment_action_hash"] == authority["environment_action_hash"]
        for index in (0, 1, 2)
    )
    usable = seed0_exact and fixed_authority_exact and (
        bool(embedding_fields) or bool(uncertainty_fields) or seed_signal_available
    )
    report = {
        "schema_version": "c3g_post_d1_c0_signal_access_v1",
        "status": "C0_POLICY_INTERNAL_SIGNAL_AVAILABLE_FOR_C1" if usable else "C0_POLICY_INTERNAL_SIGNAL_UNAVAILABLE_ROUTE_TO_S2",
        "health_exact_three": len({json.dumps(row, sort_keys=True) for row in health}) == 1,
        "identity_exact_three": len({json.dumps(row, sort_keys=True) for row in identities}) == 1,
        "fixed_seed_repeat_exact": seed0_exact,
        "fixed_probe_authority_exact": fixed_authority_exact,
        "response_metadata_fields": schema_fields,
        "embedding_fields": embedding_fields,
        "uncertainty_fields": uncertainty_fields,
        "distinct_environment_chunks_across_seeds_1_to_4": unique_by_seed,
        "seed_action_dispersion_l2": dispersion_l2,
        "seed_conditioned_action_signal_available": seed_signal_available,
        "provider_action_inference_requests": 7,
        "http_health_requests": 3,
        "http_identity_requests": 10,
        "http_action_requests": 7,
        "http_total_requests": 20,
        "formal_provider_inference": 7,
        "simulator_reset": 0,
        "env_step": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "automatic_retry": False,
        "arrays": {
            name: {"path": name, "sha256": sha256_file(output / name)}
            for name in ("raw_action_chunks.npy", "postprocessed_action_chunks.npy", "environment_action_chunks.npy")
        },
        "metadata": metadata,
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(output / "C0_SIGNAL_ACCESS_REPORT.json", report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
