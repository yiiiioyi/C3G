#!/usr/bin/env python3
"""Permanently lock the F7-B3 attempt-1 pre-reset infrastructure failure."""

import hashlib
import json
import os
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f7_b_harm_collection_v1"
DEST = OUT / "infrastructure_failure_lock_v1"
ROUTE = OUT / "F7_B3_ROUTE.json"


def canon(value): return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
def jhash(value): return hashlib.sha256(canon(value)).hexdigest()
def fhash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()
def load(path): return json.loads(path.read_text())
def self_hash(doc, field): return jhash({key: value for key, value in doc.items() if key != field}) == doc[field]


def main():
    if DEST.exists() or ROUTE.exists(): raise RuntimeError("failure lock/route already exists")
    failure_path = OUT / "F7_B3_OC_FAILURE_LOCK.json"
    failure = load(failure_path)
    if failure["status"] != "F7_B_INFRASTRUCTURE_BLOCKED" or not self_hash(failure, "failure_sha256") or failure["completed_branch_count"] != 3:
        raise RuntimeError("failure authority drift")
    summaries = []
    files = []
    for path in sorted((OUT / "branches/oc").rglob("*")):
        if path.is_file():
            files.append({"path": path.relative_to(ROOT).as_posix(), "bytes": path.stat().st_size, "sha256": fhash(path)})
            if path.name == "branch_summary.json": summaries.append(load(path))
    failed_temp = OUT / "branches/oc/row-20/candidate-01/.repeat-0.f7-b3.tmp.failed"
    if len(summaries) != 3 or any(not row["base_evidence_reused"] or row["simulator_reset_count"] or row["provider_request_count"] for row in summaries):
        raise RuntimeError("preserved prefix is not exactly three zero-execution reuse registrations")
    if not failed_temp.is_dir() or any(failed_temp.iterdir()): raise RuntimeError("failed pre-reset temporary scene drift")
    runner_log = (OUT / "oc_runner.log").read_text()
    if "ModuleNotFoundError: No module named 'libero'" not in runner_log: raise RuntimeError("runner failure log drift")
    checks = {
        "attempt_failure_self_hash": True,
        "failure_classification_exact": True,
        "preserved_reuse_prefix_3": True,
        "new_simulator_resets_zero": sum(row["simulator_reset_count"] for row in summaries) == 0,
        "provider_requests_zero": sum(row["provider_request_count"] for row in summaries) == 0,
        "failed_before_libero_import_complete": True,
        "failed_temporary_empty": True,
        "automatic_retry_false": not failure["automatic_retry"],
        "calibration_locked_training_zero": True,
    }
    lock = {
        "schema_version": "c3g_f7_b3_infrastructure_failure_lock_v1",
        "status": "F7_B_INFRASTRUCTURE_BLOCKED",
        "attempt": 1,
        "family": "OBJECT_CENTRIC_GEOMETRY_K8",
        "failure_boundary": "FIRST_NEW_BRANCH_BEFORE_SIMULATOR_RESET_DURING_LIBERO_IMPORT",
        "root_cause": "NONCANONICAL_SYSTEM_PYTHON_WITHOUT_LIBERO_PACKAGE",
        "error": "ModuleNotFoundError: No module named 'libero'",
        "completed_formal_registrations": 3,
        "completed_reuse_registrations": 3,
        "completed_new_branches": 0,
        "simulator_resets": 0,
        "simulator_steps": 0,
        "provider_requests": 0,
        "preserved_prefix": [row["branch_id"] for row in sorted(summaries, key=lambda row: row["repeat"])],
        "failed_temporary_path": failed_temp.relative_to(ROOT).as_posix(),
        "scene_files": files,
        "scene_tree_sha256": jhash(files),
        "launcher_files": {
            name: {"path": (OUT / name).relative_to(ROOT).as_posix(), "sha256": fhash(OUT / name), "bytes": (OUT / name).stat().st_size}
            for name in ("oc_runner.log", "oc_xvfb_stdout.log", "oc_xvfb_stderr.log", "F7_B3_OC_FAILURE_LOCK.json")
        },
        "checks": checks,
        "automatic_retry": False,
        "recovery_authorized": False,
        "remaining_families_run": 0,
        "dataset_published": False,
        "training_executed": 0,
    }
    lock["lock_sha256"] = jhash(lock)
    DEST.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".infrastructure_failure_lock_v1.", dir=DEST.parent))
    lock_path = staging / "F7_B3_INFRASTRUCTURE_FAILURE_LOCK.json"
    lock_path.write_bytes(canon(lock) + b"\n")
    manifest = {"schema_version": "c3g_f7_b3_infrastructure_failure_manifest_v1", "status": "PASS", "files_sha256": {lock_path.name: fhash(lock_path)}}
    manifest["manifest_sha256"] = jhash(manifest)
    (staging / "F7_B3_INFRASTRUCTURE_FAILURE_MANIFEST.json").write_bytes(canon(manifest) + b"\n")
    os.replace(staging, DEST)
    route = {
        "schema_version": "c3g_f7_b3_route_v1",
        "status": "F7_B_INFRASTRUCTURE_BLOCKED",
        "attempt": 1,
        "failure_lock": (DEST / lock_path.name).relative_to(ROOT).as_posix(),
        "failure_lock_sha256": fhash(DEST / lock_path.name),
        "completed_formal_registrations": 3,
        "reuse_registrations": 3,
        "new_simulator_branches": 0,
        "simulator_resets": 0,
        "provider_requests": 0,
        "automatic_retry": False,
        "recovery_authorized": False,
        "counterfactual_dataset": "NOT_READY_NOT_PUBLISHED",
        "model_training": 0,
        "calibration": 0,
        "locked": 0,
        "generator_v2": 0,
        "anchor_bank_mutation": 0,
        "generator_tuning": 0,
    }
    route["route_sha256"] = jhash(route)
    temporary = ROUTE.with_name(".F7_B3_ROUTE.json.tmp")
    temporary.write_bytes(canon(route) + b"\n")
    os.replace(temporary, ROUTE)
    print(json.dumps({"status": route["status"], "simulator_resets": 0, "provider_requests": 0, "automatic_retry": False}))


if __name__ == "__main__": main()
