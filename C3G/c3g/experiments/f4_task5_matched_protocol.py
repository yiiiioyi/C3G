"""Freeze pair-specific matched controls after M0 and before all M1 outcomes."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any

import numpy as np


CONTROLS = (
    "CONTROL_TIME_MATCHED_HOLD",
    "CONTROL_MAGNITUDE_MATCHED_BLIND",
    "CONTROL_WORLD_FRAME_REPLAY",
    "CONTROL_GEOMETRY_ONLY",
)


def load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sha_json(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def atomic_json(path: Path, value: Any) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def source_pregrasp(root: Path, source_row: int) -> dict[str, Any]:
    path = root / f"outputs/f4_a1a_raw_success_collection/rollouts/row-{source_row:02d}/repeat-0/step_object_rows.jsonl"
    matches = [row for row in rows(path) if int(row["environment_timestep"]) == 36]
    if len(matches) != 1 or not matches[0]["all_registered_se3_valid"]:
        raise RuntimeError("CANONICAL_SOURCE_PREGRASP_NOT_UNIQUE")
    return {
        "source_row": source_row, "source_repeat": 0, "source_environment_timestep": 36,
        "source_rows_path": str(path.relative_to(root)), "source_rows_sha256": sha(path),
        "target_T_world_eef": matches[0]["T_world_eef"],
        "target_fingerprint": sha_json(matches[0]["T_world_eef"]),
    }


def unit_vectors(generator: np.random.Generator, count: int) -> list[np.ndarray]:
    result = []
    for _ in range(count):
        vector = generator.normal(size=3)
        vector /= np.linalg.norm(vector)
        result.append(vector)
    return result


def build(root: Path) -> dict[str, Any]:
    output = root / "outputs/f4_task5_mechanism_attribution"
    destination = output / "matched_control_protocol.json"
    if destination.exists():
        raise RuntimeError("MATCHED_CONTROL_PROTOCOL_ALREADY_EXISTS")
    scientific_path = root / "protocols/F4_TASK5_MECHANISM_ATTRIBUTION_PROTOCOL.json"
    scientific = load(scientific_path)
    pairs_artifact = output / "successful_pair_inventory.json"
    classification_artifact = output / "mechanism_classification.json"
    pairs = load(pairs_artifact)
    classification = load(classification_artifact)
    if pairs["status"] != "TASK5_MECHANISM_M0_PASS" or classification["status"] != "TASK5_MECHANISM_M0_PASS":
        raise RuntimeError("M0_NOT_PASS")
    if len(pairs["pairs"]) != 5 or not all(row["mechanism_repeat_consistent"] for row in pairs["pairs"]):
        raise RuntimeError("TASK5_MECHANISM_NONDETERMINISTIC")
    task5 = root / "outputs/f4_task5_generator_go_no_go"
    pair_protocols = []
    sources: dict[int, dict[str, Any]] = {}
    for pair in pairs["pairs"]:
        parent, candidate = int(pair["parent_id"]), int(pair["candidate_id"])
        duration = int(pair["maximum_intervention_duration"])
        prefixes = []
        for repeat in range(3):
            branch = task5 / "branches" / f"row-{parent:02d}" / f"candidate-{candidate:02d}" / f"repeat-{repeat}"
            step_rows = rows(branch / "step_rows.jsonl")
            prefixes.append(np.asarray([row["environment_action"] for row in step_rows[:duration]], dtype=np.float64))
        if any(not np.array_equal(prefixes[0], value) for value in prefixes[1:]):
            raise RuntimeError("FULL_GRAPH_INTERVENTION_REPEAT_DRIFT")
        original = prefixes[0]
        seed_material = f"{scientific['m1']['blind_seed_base']}:{parent}:{candidate}:CONTROL_MAGNITUDE_MATCHED_BLIND"
        seed = int.from_bytes(hashlib.sha256(seed_material.encode()).digest()[:8], "big")
        generator = np.random.Generator(np.random.PCG64(seed))
        translation_directions = unit_vectors(generator, duration)
        rotation_directions = unit_vectors(generator, duration)
        blind = np.zeros_like(original)
        for index in range(duration):
            blind[index, :3] = translation_directions[index] * np.linalg.norm(original[index, :3])
            blind[index, 3:6] = rotation_directions[index] * np.linalg.norm(original[index, 3:6])
            blind[index, 6] = original[index, 6]
        if not np.allclose(np.linalg.norm(blind[:, :3], axis=1), np.linalg.norm(original[:, :3], axis=1), atol=1e-12):
            raise RuntimeError("BLIND_TRANSLATION_MAGNITUDE_DRIFT")
        if not np.allclose(np.linalg.norm(blind[:, 3:6], axis=1), np.linalg.norm(original[:, 3:6], axis=1), atol=1e-12):
            raise RuntimeError("BLIND_ROTATION_MAGNITUDE_DRIFT")
        source_row = 0 if pair["source_template"] == "source_template_row0" else 4
        if source_row not in sources:
            sources[source_row] = source_pregrasp(root, source_row)
        full_reference = {
            "branch_prefix_reference": f"outputs/f4_task5_generator_go_no_go/branches/row-{parent:02d}/candidate-{candidate:02d}/repeat-0/step_rows.jsonl",
            "intervention_action_sha256": hashlib.sha256(np.ascontiguousarray(original).tobytes()).hexdigest(),
            "translation_environment_norms": np.linalg.norm(original[:, :3], axis=1).tolist(),
            "rotation_environment_norms": np.linalg.norm(original[:, 3:6], axis=1).tolist(),
            "gripper_commands": original[:, 6].tolist(),
        }
        descriptor = {
            "pair_id": f"row-{parent:02d}-candidate-{candidate:02d}",
            "parent_id": parent, "candidate_id": candidate,
            "source_template": pair["source_template"], "source_row": source_row,
            "skill_mode": pair["skill_mode"], "mechanism_classification": pair["mechanism_classification"],
            "maximum_intervention_duration": duration,
            "full_graph_reference": full_reference,
            "blind_seed": seed, "blind_seed_material": seed_material,
            "blind_environment_actions": blind.tolist(),
            "world_frame_pregrasp": sources[source_row],
            "geometry_only_gripper_rule": "OPEN_UNTIL_OBJECT_CONTACT_THEN_CLOSE",
            "hold_gripper_command": -1.0,
        }
        descriptor["pair_control_fingerprint"] = sha_json(descriptor)
        pair_protocols.append(descriptor)
    protocol = {
        "schema_version": "c3g_f4_task5_matched_control_protocol_v1",
        "status": "FROZEN_BEFORE_M1_OUTCOMES",
        "scientific_protocol_path": str(scientific_path.relative_to(root)),
        "scientific_protocol_sha256": sha(scientific_path),
        "m0_pair_inventory_path": str(pairs_artifact.relative_to(root)),
        "m0_pair_inventory_sha256": sha(pairs_artifact),
        "m0_classification_path": str(classification_artifact.relative_to(root)),
        "m0_classification_sha256": sha(classification_artifact),
        "original_task5_manifest_sha256": sha(task5 / "F4_TASK5_MANIFEST.json"),
        "pair_count": len(pair_protocols), "controls": list(CONTROLS), "control_count": 4,
        "repeats": 3, "planned_branch_count": len(pair_protocols) * len(CONTROLS) * 3,
        "execution_order": "pair sorted by parent,candidate; control listed order; repeat 0,1,2",
        "pairs": pair_protocols,
        "continuation": {"policy": "frozen pi0.5", "seed": 0, "execution_prefix": 10, "horizon": 400},
        "stable_pair_definition": "3/3 terminal outcomes and registered exact fields identical",
        "parent_opportunity_denominator": 4,
        "paired_sign_test": {"alternative": "full_graph greater than control", "alpha": 0.05, "n_pairs": 5, "significant_only_if_control_stable_success_pairs": 0},
        "automatic_retry": False, "critic_training_runs": 0, "selector_training_runs": 0,
        "generator_parameter_tuning": 0, "new_task_count": 0, "new_candidate_family_creation": 0,
        "outcomes_visible_before_protocol_freeze": 0,
    }
    protocol["protocol_fingerprint"] = sha_json(protocol)
    atomic_json(destination, protocol)
    return {"status": protocol["status"], "pair_count": 5, "planned_branch_count": 60, "protocol_fingerprint": protocol["protocol_fingerprint"]}


if __name__ == "__main__":
    print(json.dumps(build(Path(__file__).resolve().parents[2]), sort_keys=True))
