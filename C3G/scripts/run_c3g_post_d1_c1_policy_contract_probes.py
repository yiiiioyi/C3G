#!/usr/bin/env python3
"""Authorized provider-only C1 Policy-Contract Consensus feature collection."""

from __future__ import annotations

import hashlib
import json
import math
import os
import tempfile
from pathlib import Path

import numpy as np

from c3g.experiments.f4_task5_generator import _controller_action
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/selector_route_readiness_v1"
PROTOCOL = CONTROL / "C1_POLICY_CONTRACT_CONSENSUS_PROTOCOL.json"
OBS_ROOT = ROOT / "outputs/c3g_post_d1_staged_research_v1/s1_observation_reconstruction_v1"
OBS_INDEX = OBS_ROOT / "S1_RECONSTRUCTED_OBSERVATION_INDEX.jsonl"
PARENT_INVENTORY = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_s3_s6_execution_v1/P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
CONTRACTS = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_s3_s6_execution_v1/P1_S4_CANDIDATE_CONTRACT.jsonl"
CONFIG = ROOT / "configs/external_policy_identity.json"
CONTROLLER = ROOT / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json"
OUTPUT = Path(os.environ.get(
    "C3G_POST_D1_C1_OUTPUT_ROOT",
    str(ROOT / "outputs/c3g_post_d1_staged_research_v1/c1_policy_contract_consensus_v1"),
)).resolve()


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_jsonl(path: Path, values: list[dict]) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        for value in values:
            handle.write(json.dumps(value, sort_keys=True) + "\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_npz(path: Path, **values: np.ndarray) -> None:
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as handle:
        np.savez_compressed(handle, **values)
        temporary = Path(handle.name)
    temporary.replace(path)


def rotation_from_quaternion(value: list[float], order: str) -> np.ndarray:
    if order == "xyzw":
        x, y, z, w = value
    else:
        w, x, y, z = value
    norm = math.sqrt(w * w + x * x + y * y + z * z)
    w, x, y, z = w / norm, x / norm, y / norm, z / norm
    return np.asarray([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
    ], dtype=np.float64)


def transform(pose: dict, quaternion_key: str, order: str) -> np.ndarray:
    result = np.eye(4, dtype=np.float64)
    result[:3, :3] = rotation_from_quaternion(pose[quaternion_key], order)
    result[:3, 3] = np.asarray(pose["position_xyz_m"], dtype=np.float64)
    return result


def cosine(first: np.ndarray, second: np.ndarray) -> float:
    denominator = float(np.linalg.norm(first) * np.linalg.norm(second))
    return 0.0 if denominator == 0.0 else float(np.dot(first, second) / denominator)


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("C1_POLICY_CONTRACT_OUTPUT_NOT_FRESH")
    protocol = json.loads(PROTOCOL.read_text())
    source_paths = {
        "observation_index": OBS_INDEX,
        "parent_inventory": PARENT_INVENTORY,
        "candidate_contracts": CONTRACTS,
        "provider_config": CONFIG,
        "controller": CONTROLLER,
    }
    observations = rows(OBS_INDEX)
    parents = {row["formal_parent_id"]: row for row in rows(PARENT_INVENTORY)}
    contracts = {(row["parent_id"], int(row["candidate_id"])): row for row in rows(CONTRACTS) if int(row["candidate_id"]) in (1, 6)}
    checks = {
        "protocol_frozen": protocol.get("status") == "C1_POLICY_CONTRACT_CONSENSUS_PROTOCOL_FROZEN_PROVIDER_PROBES_AUTHORIZED",
        "source_hashes": all(sha256_file(path) == protocol["source_sha256"][name] for name, path in source_paths.items()),
        "observations_54": len(observations) == 54 and len({row["formal_parent_id"] for row in observations}) == 54,
        "parents_54": len(parents) == 54,
        "contracts_108": len(contracts) == 108,
        "no_simulator_interface": True,
        "fresh": not OUTPUT.exists(),
    }
    OUTPUT.mkdir(parents=True)
    atomic_json(OUTPUT / "C1_PROVIDER_PROBE_T0.json", {
        "status": "C1_PROVIDER_PROBES_READY" if all(checks.values()) else "C1_PROVIDER_PROBES_BLOCKED",
        "checks": checks,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "automatic_retry": False,
    })
    if not all(checks.values()):
        raise SystemExit(f"C1_PROVIDER_PROBES_BLOCKED:{checks}")

    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(json.loads(CONFIG.read_text())))
    try:
        health = [dict(client.health()) for _ in range(3)]
        identities = [client.identity().to_dict() for _ in range(3)]
    except Exception as exc:
        atomic_json(OUTPUT / "C1_PROVIDER_INFRASTRUCTURE_FAILURE.json", {
            "status": "C1_PROVIDER_INFRASTRUCTURE_HARD_STOP",
            "stage": "health_identity",
            "exception_type": type(exc).__name__,
            "exception": str(exc),
            "automatic_retry": False,
            "completed_parents": 0,
        })
        return 2
    if not all(row.get("status") in {"ok", "healthy"} for row in health) or len({json.dumps(row, sort_keys=True) for row in identities}) != 1:
        atomic_json(OUTPUT / "C1_PROVIDER_INFRASTRUCTURE_FAILURE.json", {
            "status": "C1_PROVIDER_INFRASTRUCTURE_HARD_STOP",
            "stage": "health_identity",
            "automatic_retry": False,
            "completed_parents": 0,
        })
        return 2

    controller = json.loads(CONTROLLER.read_text())["closed_loop_controller"]
    seeds = protocol["provider_probe"]["seeds"]
    feature_rows: list[dict] = []
    completed = 0
    try:
        for observation_row in observations:
            parent_id = observation_row["formal_parent_id"]
            parent = parents[parent_id]
            observation_path = OBS_ROOT / observation_row["observation_file"]
            observation_bytes = observation_path.read_bytes()
            if hashlib.sha256(observation_bytes).hexdigest() != observation_row["observation_file_sha256"]:
                raise RuntimeError(f"observation hash mismatch: {parent_id}")
            chunks, metadata = [], []
            for seed in seeds:
                _, _, environment, item = client.infer(
                    observation_bytes=observation_bytes,
                    instruction=protocol["provider_probe"]["instruction"],
                    deterministic_seed=int(seed),
                    request_id=f"post-d1-c1-{parent_id}-seed-{seed}",
                )
                chunks.append(np.asarray(environment, dtype=np.float64))
                metadata.append(item)
            actions = np.stack(chunks)
            if actions.shape != (5, 50, 7) or not np.isfinite(actions).all():
                raise RuntimeError(f"provider action shape/finite failure: {parent_id}:{actions.shape}")

            eef = transform(parent["parent_poses"]["eef"], "quaternion_xyzw", "xyzw")
            bowl = transform(parent["parent_poses"]["black_bowl"], "quaternion_wxyz", "wxyz")
            candidate_actions: dict[int, np.ndarray] = {}
            alignments: dict[int, list[float]] = {}
            for candidate_id in (1, 6):
                contract = contracts[(parent_id, candidate_id)]
                targets = contract["frozen_coordinate"]["descriptor"]["geometric_targets"]
                pregrasp = next(item for item in targets if item["node"] == "pregrasp")
                target = bowl @ np.asarray(pregrasp["target_T_bowl_eef"], dtype=np.float64)
                candidate_action, _ = _controller_action(eef, target, gripper=-1.0 if candidate_id == 1 else 1.0, controller=controller)
                candidate_actions[candidate_id] = candidate_action
                alignments[candidate_id] = [
                    float(np.mean([cosine(actions[seed_index, step, :6], candidate_action[:6]) for step in range(10)]))
                    for seed_index in range(5)
                ]
            margins = np.asarray(alignments[6]) - np.asarray(alignments[1])
            pose = actions[:, :10, :6]
            seed_mean = pose.mean(axis=0, keepdims=True)
            dispersion = float(np.mean(np.sum((pose - seed_mean) ** 2, axis=2)))
            curvature = float(np.mean(np.linalg.norm(np.diff(pose, axis=1), axis=2)))
            gripper_mean = float(actions[:, :10, 6].mean())
            row = {
                "schema_version": "c3g_post_d1_c1_policy_contract_feature_v1",
                "parent_id": parent_id,
                "perturbation_type": parent["perturbation_type"],
                "severity": parent["severity"],
                "direction_sign": int(parent["direction_sign"]),
                "observation_sha256": observation_row["observation_file_sha256"],
                "provider_seeds": seeds,
                "provider_identity_sha256": metadata[0]["identity_sha256"],
                "provider_action_hashes": [item["environment_action_hash"] for item in metadata],
                "candidate_1_initial_action": candidate_actions[1].tolist(),
                "candidate_6_initial_action": candidate_actions[6].tolist(),
                "alignment_c1_by_seed": alignments[1],
                "alignment_c6_by_seed": alignments[6],
                "margin_c6_minus_c1_by_seed": margins.tolist(),
                "robust_margin": float(margins.min()),
                "mean_margin": float(margins.mean()),
                "margin_std": float(margins.std(ddof=1)),
                "action_seed_dispersion": dispersion,
                "within_chunk_curvature": curvature,
                "gripper_mean": gripper_mean,
                "gripper_margin_c6_minus_c1": 2.0 * gripper_mean,
                "simulator_reset": 0,
                "env_step": 0,
                "candidate_execution": 0,
                "outcome_read": 0,
            }
            row["row_sha256"] = sha256_json(row)
            feature_rows.append(row)
            atomic_npz(OUTPUT / f"{parent_id}_provider_actions.npz", environment_actions=actions)
            completed += 1
    except Exception as exc:
        atomic_json(OUTPUT / "C1_PROVIDER_INFRASTRUCTURE_FAILURE.json", {
            "status": "C1_PROVIDER_INFRASTRUCTURE_HARD_STOP",
            "stage": "provider_inference_or_feature_production",
            "completed_parents": completed,
            "exception_type": type(exc).__name__,
            "exception": str(exc),
            "automatic_retry": False,
        })
        return 2

    atomic_jsonl(OUTPUT / "C1_POLICY_CONTRACT_FEATURES.jsonl", feature_rows)
    atomic_json(OUTPUT / "C1_PROVIDER_PROBE_COMPLETION.json", {
        "status": "C1_PROVIDER_PROBES_54_OF_54_COMPLETE_FEATURES_OUTCOME_BLIND",
        "parents": 54,
        "provider_inference_requests": 270,
        "feature_rows_sha256": sha256_file(OUTPUT / "C1_POLICY_CONTRACT_FEATURES.jsonl"),
        "service_identity": identities[0],
        "simulator_reset": 0,
        "env_step": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "automatic_retry": False,
    })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
