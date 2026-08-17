#!/usr/bin/env python3
"""Lock a fresh 275-only M4 suffix execution attempt before service access."""
from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
ATTEMPT = M4 / "suffix_recovery_execution"

from c3g.utils.hashing import sha256_file, sha256_json


def load(path):
    return json.loads(Path(path).read_text())


def lines(path):
    return [json.loads(x) for x in Path(path).read_text().splitlines() if x]


def coord(x):
    return int(x["canonical_row"]), int(x["candidate_index"]), int(x["repeat"])


def self_hash(x, field):
    return sha256_json({k: v for k, v in x.items() if k != field}) == x[field]


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(value, f, indent=2, sort_keys=True)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def main():
    if ATTEMPT.exists():
        raise SystemExit("suffix recovery output is not fresh; retry forbidden")
    scene_path = M4 / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE.json"
    scene_v_path = M4 / "C3G_Q2_R1_M4_ATTEMPT_1_FAILURE_SCENE_INDEPENDENT_VALIDATION.json"
    reuse_path = M4 / "C3G_Q2_R1_M4_REUSE_AUDIT.json"
    workload_path = M4 / "C3G_Q2_R1_M4_NEW_WORKLOAD.jsonl"
    mapping_path = M4 / "C3G_Q2_R1_M4_MAPPING.jsonl"
    inventory_path = M4 / "C3G_Q2_R1_M4_PARENT_INVENTORY.json"
    protocol_path = M4 / "C3G_Q2_R1_M4_PROTOCOL.json"
    r3_route_path = M4 / "m4_r3_service_preflight/M4_R3_SERVICE_PREFLIGHT_ROUTE.json"
    r3_post_path = M4 / "m4_r3_service_preflight/M4_R3_SERVICE_PREFLIGHT_POST_PUBLICATION_AUDIT.json"

    scene = load(scene_path)
    scene_v = load(scene_v_path)
    reuse = load(reuse_path)
    workload = lines(workload_path)
    mapping = lines(mapping_path)
    protocol = load(protocol_path)
    r3_route = load(r3_route_path)
    r3_post = load(r3_post_path)
    prefix = {coord(x) for x in scene["prefix_rows"]}
    suffix_rows = [x for x in workload if coord(x) not in prefix]
    suffix = [coord(x) for x in suffix_rows]
    target = {
        (int(x["canonical_row"]), int(x["candidate_index"]), q)
        for x in mapping for q in range(3)
    }
    complete_dirs = [
        p for p in (M4 / "execution/branches/oc").glob("row-*/candidate-*/repeat-*")
        if (p / "branch_summary.json").is_file()
    ]
    checks = {
        "attempt1_scene": self_hash(scene, "scene_sha256"),
        "attempt1_validation": scene_v["status"] == "PASS" and scene_v["passed"] == scene_v["total"] == 8,
        "r3_blocked_preserved": (
            r3_route["unique_route"] == "M4_R3_SERVICE_STILL_BLOCKED"
            and r3_route["suffix_execution_authorized"] is False
            and r3_post["status"] == "PASS"
        ),
        "counts": (
            reuse["accepted_reuse_branches"] == 330
            and len(prefix) == 19
            and len(suffix) == 275
            and len(target) == 624
            and len(complete_dirs) == 19
        ),
        "sets": ({coord(x) for x in reuse["accepted_rows"]} | prefix | set(suffix)) == target,
        "first_suffix": suffix[0] == (8, 7, 1),
        "prefix_hashes": all(
            sha256_file(ROOT / item["directory"] / name) == expected
            for item in scene["prefix_rows"]
            for name, expected in item["files_sha256"].items()
        ),
        "frozen_generator": (
            protocol["generator_freeze"]["winner"] == "GENERATOR_V1"
            and protocol["generator_freeze"]["k"] == 8
            and protocol["generator_freeze"]["fraction"] == 0.5
            and protocol["generator_freeze"]["repeats"] == 3
        ),
        "zero_forbidden": (
            all(v == 0 for v in protocol["forbidden"].values())
            and not (M4 / "execution/C3G_Q2_R1_M4_COMPLETION.json").exists()
            and not (M4 / "C3G_Q2_R1_M4_ROUTE.json").exists()
        ),
        "output_fresh": True,
    }
    ATTEMPT.mkdir()
    lock = {
        "schema_version": "c3g_q2_r1_m4_suffix_recovery_t0_v1",
        "status": (
            "M4_SUFFIX_RECOVERY_AUTHORIZED_SERVICE_GATE_PENDING"
            if all(checks.values()) else "M4_SUFFIX_RECOVERY_INPUT_DRIFT"
        ),
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "counts": {"reuse": 330, "prefix": 19, "suffix": 275, "target": 624},
        "first_suffix": {"canonical_row": 8, "candidate_index": 7, "repeat": 1},
        "suffix_coordinates": [
            {"canonical_row": r, "candidate_index": c, "repeat": q}
            for r, c, q in suffix
        ],
        "suffix_coordinates_sha256": sha256_json(suffix_rows),
        "source_sha256": {
            "scene": sha256_file(scene_path),
            "scene_validation": sha256_file(scene_v_path),
            "reuse": sha256_file(reuse_path),
            "workload": sha256_file(workload_path),
            "mapping": sha256_file(mapping_path),
            "inventory": sha256_file(inventory_path),
            "protocol": sha256_file(protocol_path),
            "r3_route": sha256_file(r3_route_path),
            "r3_post": sha256_file(r3_post_path),
        },
        "hard_boundaries": {
            "reuse_rerun": 0,
            "prefix_rerun": 0,
            "automatic_retry": 0,
            "m5": 0,
            "calibration": 0,
            "locked": 0,
            "formal_critic_selector_training": 0,
        },
        "pre_execution_counters": {
            "service_requests": 0,
            "simulator_reset": 0,
            "env_step": 0,
            "suffix_complete": 0,
        },
    }
    lock["lock_sha256"] = sha256_json(lock)
    atomic_json(ATTEMPT / "M4_SUFFIX_RECOVERY_T0.json", lock)
    print(json.dumps({
        "status": lock["status"],
        "checks": f"{lock['passed']}/{lock['total']}",
        "suffix": 275,
        "service_requests": 0,
    }, sort_keys=True))
    if not all(checks.values()):
        raise SystemExit("M4_SUFFIX_RECOVERY_INPUT_DRIFT")


if __name__ == "__main__":
    main()
