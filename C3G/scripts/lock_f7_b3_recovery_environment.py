#!/usr/bin/env python3
"""Freeze the authorized F7-B3 recovery environment without resetting a simulator."""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import os
import platform
import sys
import tempfile
from pathlib import Path

import libero  # noqa: F401
import numpy  # noqa: F401
import robosuite  # noqa: F401
import torch  # noqa: F401

from c3g.data.real_fresh_lineage import action_array_hash  # noqa: F401
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.sim.libero_pro_task_transplant import PositionTaskTransplantAdapter  # noqa: F401
from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f7_b_harm_collection_v1"
DEST = OUT / "recovery_attempt_2_v1"
CANONICAL = "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python"
AUTHORIZATION = Path("/home/yixiuhong/.codex/attachments/a8893861-0939-4571-a4df-a0b313652123/pasted-text-1.txt")


def load(path: Path): return json.loads(path.read_text())


def main() -> None:
    if DEST.exists(): raise RuntimeError("versioned recovery destination already exists")
    if sys.executable != CANONICAL: raise RuntimeError(f"must run with canonical interpreter: {sys.executable}")
    resolved = Path(sys.executable).resolve()
    successful_launcher_path = ROOT / "outputs/f6_r2_task5_geometry_generalization/c2_versioned_launcher_runs/.residual-v1-20260721.failed/launcher.json"
    successful_launcher = load(successful_launcher_path)
    if successful_launcher["completed_branch_count"] != 144 or successful_launcher["exact_command"][2] != CANONICAL:
        raise RuntimeError("authoritative successful LIBERO launcher drift")
    blocked_route = load(OUT / "F7_B3_ROUTE.json")
    failure_lock_path = OUT / "infrastructure_failure_lock_v1/F7_B3_INFRASTRUCTURE_FAILURE_LOCK.json"
    failure_lock = load(failure_lock_path)
    if blocked_route["status"] != "F7_B_INFRASTRUCTURE_BLOCKED" or failure_lock["completed_reuse_registrations"] != 3:
        raise RuntimeError("attempt-1 failure scene drift")
    prefix = sorted((OUT / "branches/oc").rglob("branch_summary.json"))
    prefix_rows = [load(path) for path in prefix]
    if len(prefix_rows) != 3 or any(not row["base_evidence_reused"] or row["simulator_reset_count"] or row["provider_request_count"] for row in prefix_rows):
        raise RuntimeError("preserved prefix drift")
    config_path = ROOT / "configs/external_policy_identity.json"
    config = load(config_path)
    client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(config))
    health = dict(client.health())
    identity = client.identity().to_dict()
    identity_sha = sha256_json(identity)
    if health.get("status") != "healthy" or identity_sha != "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64":
        raise RuntimeError("frozen policy service identity drift")
    packages = {name: importlib.metadata.version(name) for name in ("libero", "robosuite", "numpy", "torch")}
    exact_attempt_1_shell = "set -o pipefail; Xvfb :97 -screen 0 1280x1024x24 -nolisten tcp ...; export DISPLAY=:97 LIBGL_ALWAYS_SOFTWARE=1 PYOPENGL_PLATFORM=glx; python scripts/run_f7_b3_harm_collection.py run-family --family OBJECT_CENTRIC_GEOMETRY_K8"
    environment = {
        "schema_version": "c3g_f7_b3_recovery_environment_lock_v1",
        "status": "PASS",
        "canonical_python": {
            "exact_path": sys.executable,
            "resolved_path": str(resolved),
            "version": sys.version,
            "implementation": platform.python_implementation(),
            "executable_sha256": sha256_file(resolved),
        },
        "canonical_authority": {
            "successful_launcher": successful_launcher_path.relative_to(ROOT).as_posix(),
            "successful_launcher_sha256": sha256_file(successful_launcher_path),
            "completed_libero_branches": 144,
            "exact_command": successful_launcher["exact_command"],
        },
        "package_versions": packages,
        "import_checks": {"libero": True, "robosuite": True, "numpy": True, "torch": True, "c3g": True, "service_client": True, "action_contract": True, "snapshot_loader": True},
        "service": {"endpoint": config["base_url"], "health": health, "identity_sha256": identity_sha, "config_sha256": sha256_file(config_path)},
        "attempt_1": {
            "wrong_python_exact_path": "/opt/miniconda3/bin/python",
            "exact_shell_command": exact_attempt_1_shell,
            "failure_route_sha256": sha256_file(OUT / "F7_B3_ROUTE.json"),
            "failure_lock_sha256": sha256_file(failure_lock_path),
            "traceback_sha256": sha256_file(OUT / "oc_runner.log"),
            "stdout_stderr": {
                "runner": sha256_file(OUT / "oc_runner.log"),
                "xvfb_stdout": sha256_file(OUT / "oc_xvfb_stdout.log"),
                "xvfb_stderr": sha256_file(OUT / "oc_xvfb_stderr.log"),
            },
        },
        "recovery_authorization": {"path": str(AUTHORIZATION), "sha256": sha256_file(AUTHORIZATION), "preserve_prefix_3": True, "continue_without_intermediate_authorization": True},
        "source_protocol_hashes": {
            path: sha256_file(ROOT / path)
            for path in (
                "c3g/experiments/f6_r2_execution.py",
                "c3g/experiments/f7_b3_harm_collection.py",
                "scripts/run_f7_b3_harm_collection.py",
                "outputs/f7_b_harm_collection_v1/F7_B_HARM_CANDIDATE_MAPPING.jsonl",
                "outputs/f7_b_harm_collection_v1/F7_B3_T0_EVIDENCE_LOCK.json",
                "outputs/f7_generator_v1_label_preflight_v1/F7_A_GENERATOR_V1_FREEZE.json",
                "outputs/f7_generator_v1_label_preflight_v1/F7_B_HARM_WORKLOAD.json",
            )
        },
        "simulator_reset_calls": 0,
        "provider_inference_calls": 0,
    }
    environment["environment_identity_sha256"] = sha256_json(environment)
    t0 = {
        "schema_version": "c3g_f7_b3_recovery_t0_v1",
        "status": "F7_B3_RECOVERY_T0_PASS",
        "environment_identity_sha256": environment["environment_identity_sha256"],
        "attempt_1_preserved_reuse_prefix": 3,
        "new_simulator_branches_completed": 0,
        "new_simulator_branches_remaining": 216,
        "reuse_registrations_completed": 3,
        "reuse_registrations_remaining": 69,
        "simulator_resets": 0,
        "provider_requests": 0,
        "recovery_execution": {"automatic_retry": False, "explicit_attempt": 2, "rerun_prefix_rows": 0},
        "forbidden_counts": {"discovery_rerun": 0, "calibration": 0, "locked": 0, "generator_v2": 0, "bank_mutation": 0, "tuning": 0, "training": 0},
    }
    t0["t0_sha256"] = sha256_json(t0)
    DEST.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".recovery_attempt_2_v1.", dir=DEST.parent))
    try:
        (staging / "F7_B3_RECOVERY_ENVIRONMENT_LOCK.json").write_text(json.dumps(environment, indent=2, sort_keys=True) + "\n")
        (staging / "F7_B3_RECOVERY_T0.json").write_text(json.dumps(t0, indent=2, sort_keys=True) + "\n")
        os.replace(staging, DEST)
    except Exception:
        import shutil
        shutil.rmtree(staging, ignore_errors=True)
        raise
    print(json.dumps({"status": t0["status"], "canonical_python": sys.executable, "imports": "PASS", "reset": 0, "provider": 0}, sort_keys=True))


if __name__ == "__main__": main()
