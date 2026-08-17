#!/usr/bin/env python3
"""R3-T0: lock the prior blocked state before any endpoint request."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
R3 = M4 / "m4_r3_service_preflight"

from c3g.utils.hashing import sha256_file, sha256_json

EXPECTED_R2_FILES = {
    "M4_R2_T0_EVIDENCE_LOCK.json": "13408534855e1647cbc84ee6398cc0306964e2a07601535909f3511874b4071c",
    "M4_R2_T0_EVIDENCE_LOCK.md": "0cdea94a090043745657386438da747fcc8f1e9b27f08ad2738c4c437ef64b70",
    "M4_R2_T0_MANIFEST.json": "b83d6286a4f8a876d4b777f417357b6f57a39c1ddb5faca42a43c123082b28c8",
    "M4_R2_SERVICE_STILL_BLOCKED.json": "e8158b917516c736689411160c9273817da27444fb54efbf8d7a6e396288a489",
}


def load(path):
    return json.loads(Path(path).read_text())


def lines(path):
    return [json.loads(x) for x in Path(path).read_text().splitlines() if x]


def coord(x):
    return int(x["canonical_row"]), int(x["candidate_index"]), int(x["repeat"])


def self_hash(value, field):
    return sha256_json({k: v for k, v in value.items() if k != field}) == value[field]


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(value, f, indent=2, sort_keys=True)
            f.write("\n")
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def main():
    if R3.exists():
        raise SystemExit("M4_R3_INPUT_EVIDENCE_DRIFT: output path is not fresh")

    scene = load(M4 / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE.json")
    scene_v = load(M4 / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE_INDEPENDENT_VALIDATION.json")
    r2 = load(M4 / "M4_R2_T0_EVIDENCE_LOCK.json")
    blocked = load(M4 / "M4_R2_SERVICE_STILL_BLOCKED.json")
    reuse = load(M4 / "C3G_Q2_R1_M4_REUSE_AUDIT.json")
    workload = lines(M4 / "C3G_Q2_R1_M4_NEW_WORKLOAD.jsonl")
    mapping = lines(M4 / "C3G_Q2_R1_M4_MAPPING.jsonl")
    prefix = {coord(x) for x in scene["prefix_rows"]}
    suffix = [coord(x) for x in workload if coord(x) not in prefix]
    target = {
        (int(x["canonical_row"]), int(x["candidate_index"]), q)
        for x in mapping for q in range(3)
    }
    config = load(ROOT / "configs/external_policy_identity.json")
    protocol = load(M4 / "C3G_Q2_R1_M4_PROTOCOL.json")
    freeze = load(ROOT / "outputs/f7_generator_v1_label_preflight_v1/F7_A_GENERATOR_V1_FREEZE.json")
    p0 = load(ROOT / "outputs/c3g_carq_p0_offline_selector_architecture_pilot/C3G_CARQ_P0_ROUTE.json")

    checks = {
        "attempt1_scene_exact": (
            self_hash(scene, "scene_sha256")
            and scene_v["status"] == "PASS"
            and scene_v["passed"] == scene_v["total"] == 8
            and self_hash(scene_v, "validation_sha256")
        ),
        "r2_files_exact": all(
            sha256_file(M4 / name) == expected
            for name, expected in EXPECTED_R2_FILES.items()
        ),
        "r2_t0_23_of_23": (
            r2["status"] == "M4_R2_T0_EVIDENCE_LOCK_PASS"
            and r2["passed"] == r2["total"] == 23
            and self_hash(r2, "evidence_lock_sha256")
        ),
        "r2_blocked_exact": (
            blocked["status"] == "M4_R2_SERVICE_STILL_BLOCKED"
            and blocked["failure_type"] == "ExternalPolicyServiceUnavailable"
            and "Connection refused" in blocked["failure"]
            and self_hash(blocked, "preflight_sha256")
        ),
        "counts_exact": (
            reuse["accepted_reuse_branches"] == 330
            and len(prefix) == 19
            and len(suffix) == 275
            and len(target) == 624
            and len(mapping) == 208
        ),
        "sets_exact": (
            {coord(x) for x in reuse["accepted_rows"]} | prefix | set(suffix)
        ) == target,
        "first_remaining_exact": suffix[0] == (8, 7, 1),
        "generator_mapping_anchor_split_exact": (
            protocol["generator_freeze"]["winner"] == "GENERATOR_V1"
            and protocol["generator_freeze"]["k"] == 8
            and protocol["generator_freeze"]["fraction"] == 0.5
            and protocol["generator_freeze"]["repeats"] == 3
            and freeze["generator_v1"]["anchor_bank_snapshot"]["tree_sha256"]
            == protocol["generator_freeze"]["anchor_bank_tree_sha256"]
            and sha256_file(M4 / "C3G_Q2_R1_M4_MAPPING.jsonl")
            == r2["source_sha256"]["mapping"]
            and sha256_file(ROOT / "outputs/f6_r1_task5_geometry_expansion/preregistered_split.json")
            == protocol["evidence_lock"]["files_sha256"]["f6_r1_split"]
        ),
        "p0_route_exact": p0["unique_route"] == "CARQ_P0_PROMISING_M4_RECOVERY_RECOMMENDED",
        "zero_forbidden": (
            all(value == 0 for value in protocol["forbidden"].values())
            and blocked["simulator_resets"] == blocked["env_steps"] == 0
            and blocked["automatic_retry"] is False
            and not (M4 / "C3G_Q2_R1_M4_ROUTE.json").exists()
            and not (M4 / "execution/C3G_Q2_R1_M4_COMPLETION.json").exists()
        ),
        "registered_endpoint_exact": config["base_url"] == "http://127.0.0.1:8765",
        "output_path_fresh": True,
    }

    R3.mkdir(parents=False)
    passed = all(checks.values())
    lock = {
        "schema_version": "c3g_q2_r1_m4_r3_t0_evidence_lock_v1",
        "status": (
            "M4_R3_T0_BLOCKED_EVIDENCE_LOCK_PASS"
            if passed else "M4_R3_INPUT_EVIDENCE_DRIFT"
        ),
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "frozen_counts": {
            "target": 624,
            "reuse": 330,
            "attempt1_prefix": 19,
            "formal_prefix": 349,
            "suffix": 275,
        },
        "first_remaining_coordinate": {
            "canonical_row": 8, "candidate_index": 7, "repeat": 1
        },
        "registered_endpoint": "http://127.0.0.1:8765",
        "r2_blocked_artifact_sha256": EXPECTED_R2_FILES["M4_R2_SERVICE_STILL_BLOCKED.json"],
        "source_sha256": {
            "attempt1_scene": sha256_file(M4 / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE.json"),
            "attempt1_validation": sha256_file(M4 / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE_INDEPENDENT_VALIDATION.json"),
            **{name: expected for name, expected in EXPECTED_R2_FILES.items()},
            "mapping": sha256_file(M4 / "C3G_Q2_R1_M4_MAPPING.jsonl"),
            "workload": sha256_file(M4 / "C3G_Q2_R1_M4_NEW_WORKLOAD.jsonl"),
            "reuse": sha256_file(M4 / "C3G_Q2_R1_M4_REUSE_AUDIT.json"),
            "service_config": sha256_file(ROOT / "configs/external_policy_identity.json"),
            "authority": sha256_file(ROOT / "FROZEN_POLICY_DEPLOYMENT_IDENTITY_V3.json"),
            "p0_route": sha256_file(ROOT / "outputs/c3g_carq_p0_offline_selector_architecture_pilot/C3G_CARQ_P0_ROUTE.json"),
        },
        "counters": {
            "endpoint_requests": 0,
            "provider_inference": 0,
            "simulator_reset": 0,
            "env_step": 0,
            "suffix_execution": 0,
            "service_mutation": 0,
            "calibration": 0,
            "locked": 0,
            "formal_critic_selector_carq": 0,
            "automatic_retry": 0,
        },
    }
    lock["evidence_lock_sha256"] = sha256_json(lock)
    atomic_json(R3 / "M4_R3_BLOCKED_EVIDENCE_LOCK.json", lock)
    print(json.dumps({
        "status": lock["status"],
        "checks": f"{lock['passed']}/{lock['total']}",
        "fresh": True,
        "endpoint_requests": 0,
    }, sort_keys=True))
    if not passed:
        raise SystemExit("M4_R3_INPUT_EVIDENCE_DRIFT")


if __name__ == "__main__":
    main()
