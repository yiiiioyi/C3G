#!/usr/bin/env python3
"""Permanently lock the first M1 infrastructure-failure scene without retrying it."""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

OUT = ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8"
EX = OUT / "execution"
FILE_MANIFEST = EX / "C3G_Q2_R1_M1_ATTEMPT_1_PREFIX_FILE_MANIFEST.json"
SCENE = EX / "C3G_Q2_R1_M1_ATTEMPT_1_FAILURE_SCENE.json"


def load(path: Path):
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def main() -> None:
    if FILE_MANIFEST.exists() or SCENE.exists():
        raise RuntimeError("attempt-1 failure scene is already locked")

    failure_path = EX / "C3G_Q2_R1_M1_FAILURE_LOCK.json"
    failure = load(failure_path)
    if failure["status"] != "C3G_Q2_R1_M1_INFRASTRUCTURE_BLOCKED":
        raise RuntimeError("runner failure lock status mismatch")
    if failure["automatic_retry"] or not failure["completed_prefix_preserved"]:
        raise RuntimeError("runner did not fail closed")
    if failure["completed_new_rows"] != 188 or failure["completed_formal_rows"] != 254:
        raise RuntimeError("unexpected completed prefix")

    summaries = sorted((EX / "branches").rglob("branch_summary.json"))
    if len(summaries) != 188:
        raise RuntimeError(f"expected 188 completed branch summaries, found {len(summaries)}")

    files = []
    for path in sorted(p for p in (EX / "branches").rglob("*") if p.is_file()):
        rel = path.relative_to(ROOT).as_posix()
        files.append({"path": rel, "bytes": path.stat().st_size, "sha256": sha256_file(path)})
    manifest = {
        "schema_version": "c3g_q2_r1_m1_attempt_1_prefix_file_manifest_v1",
        "scope": "188 completed branches plus preserved failed temporary directory",
        "files": files,
        "file_count": len(files),
        "total_bytes": sum(row["bytes"] for row in files),
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    atomic_json(FILE_MANIFEST, manifest)

    failed_dir = (
        EX
        / "branches/oc/row-35/candidate-04/.repeat-2.c3g-q2-r1-m1.tmp.failed"
    )
    failed_files = sorted(p.relative_to(ROOT).as_posix() for p in failed_dir.rglob("*") if p.is_file())
    if not failed_dir.is_dir() or not failed_files:
        raise RuntimeError("preserved failed temporary directory is missing")

    forbidden_publications = [
        EX / "C3G_Q2_R1_M1_COMPLETION.json",
        EX / "C3G_Q2_R1_M1_FORMAL_ROWS.jsonl",
        EX / "C3G_Q2_R1_M1_NEW_BRANCH_ROWS.jsonl",
        OUT / "C3G_Q2_R1_M1_ROUTE.json",
    ]
    if any(path.exists() for path in forbidden_publications):
        raise RuntimeError("completion or route was published after infrastructure failure")

    scene = {
        "schema_version": "c3g_q2_r1_m1_attempt_1_failure_scene_v1",
        "status": "C3G_Q2_R1_M1_ATTEMPT_1_INFRASTRUCTURE_BLOCKED_RECOVERY_NOT_AUTHORIZED",
        "attempt": 1,
        "scientific_route_published": False,
        "automatic_retry": False,
        "completed_prefix": {
            "formal_rows": 254,
            "new_simulator_branches": 188,
            "completed_branch_summaries": len(summaries),
            "prefix_file_manifest": FILE_MANIFEST.relative_to(ROOT).as_posix(),
            "prefix_file_manifest_sha256": sha256_file(FILE_MANIFEST),
            "prefix_payload_sha256": manifest["manifest_sha256"],
        },
        "failure_coordinate": {
            "canonical_row": 35,
            "candidate_index": 4,
            "repeat": 2,
            "formal_fraction": 0.5,
            "evidence_state": "FAILED_TEMPORARY_DIRECTORY_NOT_A_FORMAL_BRANCH",
            "failed_directory": failed_dir.relative_to(ROOT).as_posix(),
            "failed_files": failed_files,
        },
        "primary_failure": {
            "component": "external_pi05_http_provider",
            "error_type": failure["error_type"],
            "error": failure["error"],
            "runner_failure_lock": failure_path.relative_to(ROOT).as_posix(),
            "runner_failure_lock_sha256": sha256_file(failure_path),
            "runner_failure_payload_sha256": failure["failure_sha256"],
        },
        "launcher_observation": {
            "exit_code": 1,
            "python_runner_completed": False,
            "xvfb_cleanup_message": "/usr/bin/xvfb-run: line 186: kill: (804597) - No such process",
            "classification": "PRIMARY_PROVIDER_TIMEOUT_WITH_SECONDARY_XVFB_CLEANUP_NONZERO",
        },
        "publication_guard": {
            "completion_absent": True,
            "formal_rows_absent": True,
            "new_rows_absent": True,
            "route_absent": True,
            "m2_authorized": False,
        },
        "recovery_boundary": {
            "requires_explicit_user_authorization": True,
            "permitted_by_this_lock": "NONE",
            "no_automatic_retry": True,
        },
        "locked_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    scene["scene_sha256"] = sha256_json(scene)
    atomic_json(SCENE, scene)
    print(json.dumps({"status": scene["status"], "files": len(files), "bytes": manifest["total_bytes"]}, sort_keys=True))


if __name__ == "__main__":
    main()
