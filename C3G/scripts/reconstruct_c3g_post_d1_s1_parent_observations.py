#!/usr/bin/env python3
"""Reconstruct the 54 frozen S3 provider observations without a simulator."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path

import numpy as np

from c3g.data.real_fresh_lineage import stable_observation_bytes
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_INVENTORY = (
    ROOT
    / "outputs/c3g_p1_task_perturbation_feasibility_v1"
    / "p1_s3_s6_execution_v1/P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
)
ROBOT0_PROPRIO_ORDER = (
    "robot0_joint_pos",
    "robot0_joint_pos_cos",
    "robot0_joint_pos_sin",
    "robot0_joint_vel",
    "robot0_eef_pos",
    "robot0_eef_quat",
    "robot0_gripper_qpos",
    "robot0_gripper_qvel",
)
OBJECT_ORDER = (
    "akita_black_bowl_1",
    "akita_black_bowl_2",
    "cookies_1",
    "glazed_rim_porcelain_ramekin_1",
    "plate_1",
)


def atomic_bytes(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("wb", dir=path.parent, delete=False) as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_json(path: Path, value: object) -> None:
    payload = (json.dumps(value, indent=2, sort_keys=True) + "\n").encode()
    atomic_bytes(path, payload)


def observable_values(closure_path: Path) -> dict[str, np.ndarray]:
    with np.load(closure_path, allow_pickle=False) as closure:
        suffix = "/_current_observed_value"
        return {
            key.split("/")[1]: np.asarray(closure[key]).copy()
            for key in closure.files
            if key.startswith("observable/") and key.endswith(suffix)
        }


def reconstruct_observation(values: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
    required_objects = tuple(
        field
        for object_name in OBJECT_ORDER
        for field in (
            f"{object_name}_pos",
            f"{object_name}_quat",
            f"{object_name}_to_robot0_eef_pos",
            f"{object_name}_to_robot0_eef_quat",
        )
    )
    required = set(ROBOT0_PROPRIO_ORDER) | set(required_objects) | {
        "agentview_image",
        "robot0_eye_in_hand_image",
        "world_pose_in_gripper",
    }
    missing = sorted(required - set(values))
    if missing:
        raise ValueError(f"missing frozen observable fields: {missing}")

    # Robosuite's _get_observations excludes the inactive helper observable and
    # appends one concatenated array for every active non-image modality.
    observation = {
        key: np.asarray(value).copy()
        for key, value in values.items()
        if key != "world_pose_in_gripper"
    }
    observation["robot0_proprio-state"] = np.concatenate(
        [values[key] for key in ROBOT0_PROPRIO_ORDER], axis=-1
    )
    observation["object-state"] = np.concatenate(
        [values[key] for key in required_objects], axis=-1
    )
    return observation


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    inventory_path = args.inventory.resolve()
    output = args.output.resolve()
    if output.exists():
        raise SystemExit("S1_OBSERVATION_OUTPUT_NOT_FRESH")

    rows = [
        json.loads(line)
        for line in inventory_path.read_text().splitlines()
        if line.strip()
    ]
    if len(rows) != 54 or len({row["formal_parent_id"] for row in rows}) != 54:
        raise SystemExit("S1_PARENT_INVENTORY_NOT_54_UNIQUE")

    output.mkdir(parents=True)
    reconstructed = []
    for row in rows:
        closure_path = ROOT / row["parent_closure_file"]
        if sha256_file(closure_path) != row["parent_closure_file_sha256"]:
            raise SystemExit(f"S1_CLOSURE_HASH_MISMATCH:{row['formal_parent_id']}")
        values = observable_values(closure_path)
        observation = reconstruct_observation(values)
        payload = stable_observation_bytes(observation)
        payload_sha = hashlib.sha256(payload).hexdigest()
        exact = payload_sha == row["parent_observation_sha256"]
        if not exact:
            raise SystemExit(f"S1_OBSERVATION_HASH_MISMATCH:{row['formal_parent_id']}")
        relative = Path("observations") / f"{row['formal_parent_id']}.bin"
        atomic_bytes(output / relative, payload)
        reconstructed.append(
            {
                "formal_parent_id": row["formal_parent_id"],
                "perturbation_type": row["perturbation_type"],
                "severity": row["severity"],
                "direction_sign": int(row["direction_sign"]),
                "closure_sha256": row["parent_closure_file_sha256"],
                "authority_observation_sha256": row["parent_observation_sha256"],
                "reconstructed_observation_sha256": payload_sha,
                "observation_file": relative.as_posix(),
                "observation_file_sha256": sha256_file(output / relative),
                "observation_key_count": len(observation),
                "robot0_proprio_shape": list(observation["robot0_proprio-state"].shape),
                "object_state_shape": list(observation["object-state"].shape),
                "exact": exact,
            }
        )

    index_path = output / "S1_RECONSTRUCTED_OBSERVATION_INDEX.jsonl"
    atomic_bytes(
        index_path,
        b"".join(
            (json.dumps(row, sort_keys=True) + "\n").encode()
            for row in reconstructed
        ),
    )
    report = {
        "schema_version": "c3g_post_d1_s1_observation_reconstruction_v1",
        "status": "S1_FROZEN_OBSERVATION_RECONSTRUCTION_54_OF_54_EXACT",
        "parents": 54,
        "exact": sum(row["exact"] for row in reconstructed),
        "observation_key_count": sorted(
            {row["observation_key_count"] for row in reconstructed}
        ),
        "robot0_proprio_shape": sorted(
            {tuple(row["robot0_proprio_shape"]) for row in reconstructed}
        ),
        "object_state_shape": sorted(
            {tuple(row["object_state_shape"]) for row in reconstructed}
        ),
        "reconstruction_contract": {
            "inactive_observable_excluded": "world_pose_in_gripper",
            "robot0_proprio_order": list(ROBOT0_PROPRIO_ORDER),
            "object_order": list(OBJECT_ORDER),
            "aggregate_semantics": "robosuite _get_observations modality concatenation",
        },
        "counters": {
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "candidate_continuation": 0,
            "outcome_read": 0,
            "training": 0,
        },
        "source_sha256": {
            "parent_inventory": sha256_file(inventory_path),
            "reconstructed_index": sha256_file(index_path),
        },
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(output / "S1_OBSERVATION_RECONSTRUCTION_REPORT.json", report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
