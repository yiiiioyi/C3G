#!/usr/bin/env python3
"""Independently validate the immutable M1 attempt-1 failure scene."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

OUT = ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8"
EX = OUT / "execution"
TARGET = EX / "C3G_Q2_R1_M1_ATTEMPT_1_FAILURE_SCENE_INDEPENDENT_VALIDATION.json"


def load(path: Path):
    return json.loads(path.read_text())


def main() -> None:
    if TARGET.exists():
        raise RuntimeError("failure-scene validation already exists")
    scene_path = EX / "C3G_Q2_R1_M1_ATTEMPT_1_FAILURE_SCENE.json"
    manifest_path = EX / "C3G_Q2_R1_M1_ATTEMPT_1_PREFIX_FILE_MANIFEST.json"
    failure_path = EX / "C3G_Q2_R1_M1_FAILURE_LOCK.json"
    scene, manifest, failure = load(scene_path), load(manifest_path), load(failure_path)

    checks = {}
    checks["scene_self_hash"] = sha256_json({k: v for k, v in scene.items() if k != "scene_sha256"}) == scene["scene_sha256"]
    checks["manifest_self_hash"] = sha256_json({k: v for k, v in manifest.items() if k != "manifest_sha256"}) == manifest["manifest_sha256"]
    checks["runner_failure_self_hash"] = sha256_json({k: v for k, v in failure.items() if k != "failure_sha256"}) == failure["failure_sha256"]
    checks["runner_failure_locked"] = (
        failure["status"] == "C3G_Q2_R1_M1_INFRASTRUCTURE_BLOCKED"
        and failure["completed_formal_rows"] == 254
        and failure["completed_new_rows"] == 188
        and not failure["automatic_retry"]
    )
    checks["all_locked_files_exact"] = all(
        (ROOT / row["path"]).is_file()
        and (ROOT / row["path"]).stat().st_size == row["bytes"]
        and sha256_file(ROOT / row["path"]) == row["sha256"]
        for row in manifest["files"]
    )
    checks["manifest_counts_exact"] = (
        manifest["file_count"] == len(manifest["files"])
        and manifest["total_bytes"] == sum(row["bytes"] for row in manifest["files"])
        and scene["completed_prefix"]["prefix_file_manifest_sha256"] == sha256_file(manifest_path)
    )

    summaries = [load(path) for path in sorted((EX / "branches").rglob("branch_summary.json"))]
    observed = [(r["canonical_row"], r["candidate_index"], r["repeat"]) for r in summaries]
    expected = []
    for parent in [6, 9, 13, 18, 19, 20, 24, 26, 28, 31, 35, 49]:
        for candidate in [2, 3, 4, 5, 6, 7]:
            for repeat in range(3):
                expected.append((parent, candidate, repeat))
    checks["completed_prefix_coordinates_exact"] = observed == expected[:188]

    manifests_ok = True
    for summary_path in sorted((EX / "branches").rglob("branch_summary.json")):
        branch_dir = summary_path.parent
        branch_manifest = load(branch_dir / "branch_manifest.json")
        manifests_ok &= sha256_json({k: v for k, v in branch_manifest.items() if k != "manifest_sha256"}) == branch_manifest["manifest_sha256"]
        manifests_ok &= all(sha256_file(branch_dir / name) == digest for name, digest in branch_manifest["files_sha256"].items())
    checks["completed_branch_manifests_exact"] = len(summaries) == 188 and manifests_ok

    failed_dir = EX / "branches/oc/row-35/candidate-04/.repeat-2.c3g-q2-r1-m1.tmp.failed"
    checks["failed_coordinate_preserved_not_formal"] = (
        failed_dir.is_dir()
        and not (EX / "branches/oc/row-35/candidate-04/repeat-2").exists()
        and scene["failure_coordinate"]["evidence_state"] == "FAILED_TEMPORARY_DIRECTORY_NOT_A_FORMAL_BRANCH"
    )
    checks["no_completion_or_route"] = not any(
        path.exists()
        for path in [
            EX / "C3G_Q2_R1_M1_COMPLETION.json",
            EX / "C3G_Q2_R1_M1_FORMAL_ROWS.jsonl",
            EX / "C3G_Q2_R1_M1_NEW_BRANCH_ROWS.jsonl",
            OUT / "C3G_Q2_R1_M1_ROUTE.json",
        ]
    )
    checks["recovery_not_authorized"] = (
        scene["status"] == "C3G_Q2_R1_M1_ATTEMPT_1_INFRASTRUCTURE_BLOCKED_RECOVERY_NOT_AUTHORIZED"
        and scene["recovery_boundary"]["requires_explicit_user_authorization"]
        and not scene["publication_guard"]["m2_authorized"]
    )

    status = "PASS" if all(checks.values()) else "FAIL"
    result = {
        "schema_version": "c3g_q2_r1_m1_attempt_1_failure_scene_validation_v1",
        "status": status,
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "validated_scene_sha256": sha256_file(scene_path),
        "validation_execution": {"simulator": 0, "env_step": 0, "provider": 0, "training": 0, "calibration": 0, "locked": 0},
    }
    result["validation_sha256"] = sha256_json(result)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": status, "checks": f"{sum(checks.values())}/{len(checks)}"}, sort_keys=True))
    if status != "PASS":
        raise RuntimeError("failure scene validation failed")


if __name__ == "__main__":
    main()
