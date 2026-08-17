#!/usr/bin/env python3
"""Independent validator for the S1 frozen observation reconstruction."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
INVENTORY = (
    ROOT
    / "outputs/c3g_p1_task_perturbation_feasibility_v1"
    / "p1_s3_s6_execution_v1/P1_S3_FROZEN_PARENT_INVENTORY.jsonl"
)
ROBOT_ORDER = (
    "robot0_joint_pos",
    "robot0_joint_pos_cos",
    "robot0_joint_pos_sin",
    "robot0_joint_vel",
    "robot0_eef_pos",
    "robot0_eef_quat",
    "robot0_gripper_qpos",
    "robot0_gripper_qvel",
)
OBJECTS = (
    "akita_black_bowl_1",
    "akita_black_bowl_2",
    "cookies_1",
    "glazed_rim_porcelain_ramekin_1",
    "plate_1",
)


def canonical_observation_bytes(observation: dict[str, np.ndarray]) -> bytes:
    encoded = {}
    for key in sorted(observation):
        array = np.ascontiguousarray(np.asarray(observation[key]))
        encoded[key] = {
            "dtype": array.dtype.str,
            "shape": list(array.shape),
            "bytes_base64": base64.b64encode(array.tobytes()).decode("ascii"),
        }
    return json.dumps(
        encoded, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source = args.input.resolve()
    output = args.output.resolve()
    if output.exists():
        raise SystemExit("S1_OBSERVATION_VALIDATION_NOT_FRESH")

    inventory = {
        row["formal_parent_id"]: row
        for row in (
            json.loads(line) for line in INVENTORY.read_text().splitlines() if line
        )
    }
    index = [
        json.loads(line)
        for line in (source / "S1_RECONSTRUCTED_OBSERVATION_INDEX.jsonl")
        .read_text()
        .splitlines()
        if line
    ]
    report = json.loads(
        (source / "S1_OBSERVATION_RECONSTRUCTION_REPORT.json").read_text()
    )
    per_parent = []
    for row in index:
        parent = inventory[row["formal_parent_id"]]
        closure_path = ROOT / parent["parent_closure_file"]
        with np.load(closure_path, allow_pickle=False) as closure:
            values = {
                key.split("/")[1]: np.asarray(closure[key]).copy()
                for key in closure.files
                if key.startswith("observable/")
                and key.endswith("/_current_observed_value")
            }
        observation = {
            key: value
            for key, value in values.items()
            if key != "world_pose_in_gripper"
        }
        observation["robot0_proprio-state"] = np.concatenate(
            [values[key] for key in ROBOT_ORDER], axis=-1
        )
        object_fields = []
        for name in OBJECTS:
            object_fields.extend(
                values[key]
                for key in (
                    f"{name}_pos",
                    f"{name}_quat",
                    f"{name}_to_robot0_eef_pos",
                    f"{name}_to_robot0_eef_quat",
                )
            )
        observation["object-state"] = np.concatenate(object_fields, axis=-1)
        rebuilt = canonical_observation_bytes(observation)
        saved = (source / row["observation_file"]).read_bytes()
        rebuilt_hash = hashlib.sha256(rebuilt).hexdigest()
        saved_hash = hashlib.sha256(saved).hexdigest()
        per_parent.append(
            rebuilt == saved
            and rebuilt_hash == parent["parent_observation_sha256"]
            and saved_hash == row["observation_file_sha256"]
            and row["exact"] is True
        )

    body = {key: value for key, value in report.items() if key != "report_sha256"}
    checks = {
        "report_status_exact": report.get("status")
        == "S1_FROZEN_OBSERVATION_RECONSTRUCTION_54_OF_54_EXACT",
        "inventory_and_index_54_unique": len(inventory) == len(index) == 54
        and len({row["formal_parent_id"] for row in index}) == 54,
        "all_saved_bytes_independently_reconstructed": len(per_parent) == 54
        and all(per_parent),
        "aggregate_shapes_exact": report.get("robot0_proprio_shape") == [[39]]
        and report.get("object_state_shape") == [[70]],
        "report_self_hash": report.get("report_sha256") == sha256_json(body),
        "source_index_hash": report["source_sha256"]["reconstructed_index"]
        == sha256_file(source / "S1_RECONSTRUCTED_OBSERVATION_INDEX.jsonl"),
        "zero_execution_counters": all(
            value == 0 for value in report.get("counters", {}).values()
        ),
    }
    passed = all(checks.values())
    value = {
        "schema_version": "c3g_post_d1_s1_observation_reconstruction_validation_v1",
        "status": "S1_FROZEN_OBSERVATION_RECONSTRUCTION_INDEPENDENT_VALIDATION_PASS"
        if passed
        else "S1_FROZEN_OBSERVATION_RECONSTRUCTION_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "parents_exact": sum(per_parent),
        "source_sha256": {
            "inventory": sha256_file(INVENTORY),
            "report": sha256_file(
                source / "S1_OBSERVATION_RECONSTRUCTION_REPORT.json"
            ),
        },
    }
    value["validation_sha256"] = sha256_json(value)
    atomic_json(output, value)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
