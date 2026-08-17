"""Fail-closed recovery gate for F4-A1a attempt 3."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from c3g.utils.hashing import sha256_file, sha256_json


PROTOCOL = "F4_A1A_RECOVERY_ATTEMPT_3_PROTOCOL.json"
AUTHORIZATION_LOCK = "F4_A1A_ATTEMPT_3_AUTHORIZATION_LOCK.json"
AUTHORIZED = "F4_A1A_RECOVERY_ATTEMPT_3_AUTHORIZED_NOT_RUN"
AWAITING = "F4_A1A_RECOVERY_ATTEMPT_3_AUTHORIZATION_REQUIRED"
CANONICAL = Path("outputs/f4_a1a_raw_success_collection")
ATTEMPT_1_ARCHIVE = Path("outputs/f4_a1a_raw_success_collection_attempt_1_pipeline_blocked")
ATTEMPT_2_ARCHIVE = Path("outputs/f4_a1a_raw_success_collection_attempt_2_pipeline_blocked")
ATTEMPT_2_WORK = Path("outputs/f4_a1a_raw_success_collection_attempt_2_failed_work")


class F4A1AAttempt3RecoveryError(RuntimeError):
    pass


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise F4A1AAttempt3RecoveryError(f"JSON object required: {path}")
    return value


def _verify_manifest(root: Path, directory: Path, expected_file_hash: str) -> bool:
    path = root / directory / "F4_A1A_MANIFEST.json"
    if sha256_file(path) != expected_file_hash:
        return False
    value = _json(path)
    canonical = {key: item for key, item in value.items() if key != "manifest_sha256"}
    return bool(
        value.get("manifest_sha256") == sha256_json(canonical)
        and all(
            sha256_file(root / directory / relative) == expected
            for relative, expected in value["files_sha256"].items()
        )
    )


def verify_attempt_3_recovery_authority(root: Path, *, require_authorized: bool = True) -> dict[str, Any]:
    protocol = _json(root / PROTOCOL)
    lock = _json(root / AUTHORIZATION_LOCK)
    authority = protocol["authority"]
    failure = _json(root / authority["attempt_2_failure_record"])
    report = _json(root / CANONICAL / "F4_A1A_REPORT.json")
    checks = {
        "authorization_attachment_sha256": sha256_file(
            Path(lock["authorization_attachment"])
        ) == lock["authorization_attachment_sha256"],
        "recovery_protocol_sha256": sha256_file(root / PROTOCOL)
        == lock["recovery_protocol_sha256"],
        "attempt_1_archive_preserved": (root / ATTEMPT_1_ARCHIVE).is_dir(),
        "attempt_1_manifest_exact": _verify_manifest(
            root, ATTEMPT_1_ARCHIVE, authority["attempt_1_archive_manifest_sha256"]
        ),
        "attempt_2_failure_hash": sha256_file(root / authority["attempt_2_failure_record"])
        == authority["attempt_2_failure_record_sha256"],
        "attempt_2_failure_route": failure.get("status") == "F4_A1A_PIPELINE_BLOCKED",
        "attempt_2_zero_rollouts": failure.get("completed_rollouts") == 0,
        "attempt_2_zero_provider_inference": failure.get("provider_inference_requests") == 0,
        "attempt_2_no_retry": failure.get("retry_performed") is False,
        "attempt_2_manifest_exact": _verify_manifest(
            root, CANONICAL, authority["attempt_2_manifest_sha256"]
        ),
        "attempt_2_report_hash": sha256_file(root / CANONICAL / "F4_A1A_REPORT.json")
        == authority["attempt_2_report_sha256"],
        "attempt_2_report_route": report.get("status") == "F4_A1A_PIPELINE_BLOCKED",
        "attempt_2_failed_work_preserved": (root / ATTEMPT_2_WORK).is_dir(),
        "attempt_2_archive_target_fresh": not (root / ATTEMPT_2_ARCHIVE).exists(),
        "canonical_output_present": (root / CANONICAL).is_dir(),
    }
    if not all(checks.values()):
        raise F4A1AAttempt3RecoveryError(
            f"F4_A1A_ATTEMPT_3_RECOVERY_INPUT_DRIFT: "
            f"{[key for key, passed in checks.items() if not passed]}"
        )
    if require_authorized:
        if protocol.get("status") != AUTHORIZED or protocol.get("recovery_authorized") is not True:
            raise F4A1AAttempt3RecoveryError(AWAITING)
        execution = _json(root / "F4_A1A_EXECUTION_PROTOCOL.json")
        if execution.get("status") != "F4_A1A_FORMAL_EXECUTION_AUTHORIZED_NOT_RUN":
            raise F4A1AAttempt3RecoveryError("F4_A1A_EXECUTION_PROTOCOL_NOT_REAUTHORIZED")
        mismatches = [
            relative
            for relative, expected in protocol["source_sha256"].items()
            if sha256_file(root / relative) != expected
        ]
        if mismatches:
            raise F4A1AAttempt3RecoveryError(f"F4_A1A_ATTEMPT_3_SOURCE_DRIFT: {mismatches}")
    return {"checks": checks, "protocol": protocol}


def verify_attempt_3_runtime_preflight(root: Path) -> dict[str, Any]:
    """Validate the exact interpreter/dependencies/env before any path mutation."""

    import libero
    import mujoco
    import robosuite

    protocol = _json(root / PROTOCOL)
    expected_python = "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python"
    expected_env = {
        "CUDA_VISIBLE_DEVICES": "",
        "C3G_DEVICE": "cpu",
        "OMP_NUM_THREADS": "4",
        "MKL_NUM_THREADS": "4",
        "MUJOCO_GL": "glx",
        "PYOPENGL_PLATFORM": "glx",
        "LIBGL_ALWAYS_SOFTWARE": "1",
        "MESA_LOADER_DRIVER_OVERRIDE": "llvmpipe",
    }
    checks = {
        "sys_executable_exact": sys.executable == expected_python,
        "libero_import_exact": Path(libero.__file__).resolve().is_relative_to(
            Path(expected_python).resolve().parents[1]
        ),
        "robosuite_import": bool(getattr(robosuite, "__version__", "")),
        "mujoco_import": bool(getattr(mujoco, "__version__", "")),
        "cpu_gl_environment_exact": all(
            os.environ.get(key) == value for key, value in expected_env.items()
        ),
        "xvfb_foreground_display_present": bool(os.environ.get("DISPLAY", "").strip()),
        "exact_launcher_command_locked": protocol.get("exact_formal_collection_command")
        == (
            "CUDA_VISIBLE_DEVICES= C3G_DEVICE=cpu OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 "
            "MUJOCO_GL=glx PYOPENGL_PLATFORM=glx LIBGL_ALWAYS_SOFTWARE=1 "
            "MESA_LOADER_DRIVER_OVERRIDE=llvmpipe xvfb-run -a "
            "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python "
            "scripts/run_f4_a1a_raw_success_collection_attempt_3.py"
        ),
        "attempt_3_work_fresh": not (
            root / "outputs/.f4_a1a_raw_success_collection.work"
        ).exists(),
        "attempt_2_archive_target_fresh": not (root / ATTEMPT_2_ARCHIVE).exists(),
    }
    if not all(checks.values()):
        raise F4A1AAttempt3RecoveryError(
            f"F4_A1A_ATTEMPT_3_BLOCKED_RUNTIME_PREFLIGHT: "
            f"{[key for key, passed in checks.items() if not passed]}"
        )
    return {
        "checks": checks,
        "sys_executable": sys.executable,
        "libero_file": str(libero.__file__),
        "robosuite_version": str(robosuite.__version__),
        "mujoco_version": str(mujoco.__version__),
        "environment": expected_env,
        "display": os.environ.get("DISPLAY"),
    }


def archive_attempt_2_for_authorized_recovery(root: Path) -> Path:
    verify_attempt_3_runtime_preflight(root)
    verify_attempt_3_recovery_authority(root, require_authorized=True)
    source = root / CANONICAL
    archive = root / ATTEMPT_2_ARCHIVE
    source.replace(archive)
    if source.exists() or not archive.is_dir():
        raise F4A1AAttempt3RecoveryError("F4_A1A_ATTEMPT_2_ARCHIVE_ATOMIC_MOVE_FAILED")
    return archive
