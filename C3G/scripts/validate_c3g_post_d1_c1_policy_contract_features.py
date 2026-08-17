#!/usr/bin/env python3
"""Independent raw-feature validator; imports neither probe runner nor analyzer."""

from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OBS_ROOT = ROOT / "outputs/c3g_post_d1_staged_research_v1/s1_observation_reconstruction_v1"
OBS_INDEX = OBS_ROOT / "S1_RECONSTRUCTED_OBSERVATION_INDEX.jsonl"
EXPECTED_IDENTITY = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def cosine(first: np.ndarray, second: np.ndarray) -> float:
    denominator = float(np.linalg.norm(first) * np.linalg.norm(second))
    return 0.0 if denominator == 0.0 else float(np.dot(first, second) / denominator)


def atomic(path: Path, value: object) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--probe-root", type=Path, required=True)
    args = parser.parse_args()
    probe = args.probe_root.resolve()
    output = probe / "C1_POLICY_CONTRACT_FEATURES_INDEPENDENT_VALIDATION.json"
    if output.exists():
        raise SystemExit("C1_FEATURE_VALIDATION_OUTPUT_NOT_FRESH")
    completion = json.loads((probe / "C1_PROVIDER_PROBE_COMPLETION.json").read_text())
    feature_path = probe / "C1_POLICY_CONTRACT_FEATURES.jsonl"
    features = rows(feature_path)
    observation_index = {row["formal_parent_id"]: row for row in rows(OBS_INDEX)}
    coordinates = []
    shapes = finite = raw_features = row_hashes = observations = counters = identity = True
    for row in features:
        parent_id = row["parent_id"]
        coordinates.append(parent_id)
        source = observation_index.get(parent_id)
        observation_path = OBS_ROOT / source["observation_file"] if source else Path("missing")
        observations = observations and source is not None and observation_path.is_file()
        if source is not None and observation_path.is_file():
            observations = observations and hashlib.sha256(observation_path.read_bytes()).hexdigest() == row["observation_sha256"] == source["observation_file_sha256"]
        with np.load(probe / f"{parent_id}_provider_actions.npz", allow_pickle=False) as archive:
            actions = np.asarray(archive["environment_actions"], dtype=np.float64)
        shapes = shapes and actions.shape == (5, 50, 7)
        finite = finite and bool(np.isfinite(actions).all())
        candidate_1 = np.asarray(row["candidate_1_initial_action"], dtype=np.float64)
        candidate_6 = np.asarray(row["candidate_6_initial_action"], dtype=np.float64)
        align_1 = np.asarray([
            np.mean([cosine(actions[seed, step, :6], candidate_1[:6]) for step in range(10)])
            for seed in range(5)
        ])
        align_6 = np.asarray([
            np.mean([cosine(actions[seed, step, :6], candidate_6[:6]) for step in range(10)])
            for seed in range(5)
        ])
        margins = align_6 - align_1
        pose = actions[:, :10, :6]
        dispersion = float(np.mean(np.sum((pose - pose.mean(axis=0, keepdims=True)) ** 2, axis=2)))
        curvature = float(np.mean(np.linalg.norm(np.diff(pose, axis=1), axis=2)))
        gripper = float(actions[:, :10, 6].mean())
        raw_features = raw_features and all([
            np.allclose(align_1, row["alignment_c1_by_seed"], rtol=0, atol=1e-15),
            np.allclose(align_6, row["alignment_c6_by_seed"], rtol=0, atol=1e-15),
            np.allclose(margins, row["margin_c6_minus_c1_by_seed"], rtol=0, atol=1e-15),
            abs(float(margins.min()) - row["robust_margin"]) <= 1e-15,
            abs(float(margins.mean()) - row["mean_margin"]) <= 1e-15,
            abs(float(margins.std(ddof=1)) - row["margin_std"]) <= 1e-15,
            abs(dispersion - row["action_seed_dispersion"]) <= 1e-15,
            abs(curvature - row["within_chunk_curvature"]) <= 1e-15,
            abs(gripper - row["gripper_mean"]) <= 1e-15,
            abs(2.0 * gripper - row["gripper_margin_c6_minus_c1"]) <= 1e-15,
        ])
        row_hashes = row_hashes and row["row_sha256"] == sha256_json({key: value for key, value in row.items() if key != "row_sha256"})
        counters = counters and all(row[key] == 0 for key in ("simulator_reset", "env_step", "candidate_execution", "outcome_read"))
        identity = identity and row["provider_identity_sha256"] == EXPECTED_IDENTITY and len(row["provider_action_hashes"]) == 5
    checks = {
        "completion_exact": completion.get("status") == "C1_PROVIDER_PROBES_54_OF_54_COMPLETE_FEATURES_OUTCOME_BLIND" and completion.get("provider_inference_requests") == 270,
        "features_hash_exact": sha256_file(feature_path) == completion.get("feature_rows_sha256"),
        "coordinates_54_unique_exact": len(coordinates) == len(set(coordinates)) == 54 and set(coordinates) == set(observation_index),
        "npz_shapes_exact": shapes,
        "all_actions_finite": finite,
        "raw_features_recomputed": raw_features,
        "row_self_hashes_exact": row_hashes,
        "observation_hashes_exact": observations,
        "service_identity_and_five_seeds_exact": identity,
        "zero_execution_and_outcome_counters": counters and all(completion[key] == 0 for key in ("simulator_reset", "env_step", "candidate_execution", "outcome_read")),
        "no_infrastructure_failure": not (probe / "C1_PROVIDER_INFRASTRUCTURE_FAILURE.json").exists(),
        "analyzer_not_imported": True,
    }
    passed = sum(checks.values())
    value = {
        "schema_version": "c3g_post_d1_c1_policy_contract_features_independent_validation_v1",
        "status": "C1_POLICY_CONTRACT_FEATURES_INDEPENDENT_VALIDATION_PASS" if passed == len(checks) else "C1_POLICY_CONTRACT_FEATURES_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "passed": passed,
        "total": len(checks),
        "imports_probe_runner": False,
        "imports_selector_analyzer": False,
        "outcome_read": 0,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
    }
    atomic(output, value)
    print(json.dumps(value, sort_keys=True))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
