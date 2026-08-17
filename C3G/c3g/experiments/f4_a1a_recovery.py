"""Fail-closed recovery preparation for F4-A1a attempt 2.

This module never launches a simulator itself.  It verifies and atomically archives
the attempt-1 pipeline-blocked publication so the canonical formal output path can
be reused only after a separately recorded recovery authorization.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from c3g.utils.hashing import sha256_file, sha256_json


RECOVERY_PROTOCOL = "F4_A1A_RECOVERY_PROTOCOL.json"
AUTHORIZED = "F4_A1A_RECOVERY_ATTEMPT_2_AUTHORIZED_NOT_RUN"
AWAITING = "F4_A1A_RECOVERY_ATTEMPT_2_AUTHORIZATION_REQUIRED"
ATTEMPT_1 = "outputs/f4_a1a_raw_success_collection"
ARCHIVE = "outputs/f4_a1a_raw_success_collection_attempt_1_pipeline_blocked"


class F4A1ARecoveryError(RuntimeError):
    pass


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise F4A1ARecoveryError(f"JSON object required: {path}")
    return value


def verify_attempt_1_publication(root: Path) -> dict[str, Any]:
    protocol = _json(root / RECOVERY_PROTOCOL)
    failure_path = root / protocol["attempt_1_authority"]["failure_record"]
    output = root / ATTEMPT_1
    manifest_path = output / "F4_A1A_MANIFEST.json"
    report_path = output / "F4_A1A_REPORT.json"
    checks = {
        "failure_record_sha256": sha256_file(failure_path)
        == protocol["attempt_1_authority"]["failure_record_sha256"],
        "manifest_file_sha256": sha256_file(manifest_path)
        == protocol["attempt_1_authority"]["manifest_sha256"],
        "report_file_sha256": sha256_file(report_path)
        == protocol["attempt_1_authority"]["report_sha256"],
    }
    failure = _json(failure_path)
    report = _json(report_path)
    manifest = _json(manifest_path)
    canonical = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    checks.update(
        {
            "failure_route": failure.get("status") == "F4_A1A_PIPELINE_BLOCKED",
            "failure_zero_rollouts": failure.get("completed_rollouts") == 0,
            "failure_zero_provider_requests": failure.get("provider_inference_requests") == 0,
            "no_retry_performed": failure.get("retry_performed") is False,
            "report_route": report.get("status") == "F4_A1A_PIPELINE_BLOCKED",
            "manifest_route": manifest.get("status") == "F4_A1A_PIPELINE_BLOCKED",
            "manifest_canonical": manifest.get("manifest_sha256") == sha256_json(canonical),
            "manifest_files_exact": all(
                sha256_file(output / relative) == expected
                for relative, expected in manifest["files_sha256"].items()
            ),
            "canonical_output_present": output.is_dir(),
            "archive_target_fresh": not (root / ARCHIVE).exists(),
        }
    )
    if not all(checks.values()):
        raise F4A1ARecoveryError(
            f"F4_A1A_RECOVERY_BLOCKED_ATTEMPT_1_DRIFT: "
            f"{[key for key, passed in checks.items() if not passed]}"
        )
    return {"checks": checks, "protocol": protocol}


def verify_recovery_authority(root: Path) -> dict[str, Any]:
    result = verify_attempt_1_publication(root)
    protocol = result["protocol"]
    if protocol.get("status") != AUTHORIZED or protocol.get("recovery_authorized") is not True:
        raise F4A1ARecoveryError(AWAITING)
    execution = _json(root / "F4_A1A_EXECUTION_PROTOCOL.json")
    if execution.get("status") != "F4_A1A_FORMAL_EXECUTION_AUTHORIZED_NOT_RUN":
        raise F4A1ARecoveryError("F4_A1A_EXECUTION_PROTOCOL_NOT_REAUTHORIZED")
    if protocol.get("automatic_retry") is not False or protocol.get("attempt_index") != 2:
        raise F4A1ARecoveryError("F4_A1A_RECOVERY_PROTOCOL_DRIFT")
    source_mismatches = [
        relative
        for relative, expected in protocol.get("recovery_source_sha256", {}).items()
        if sha256_file(root / relative) != expected
    ]
    if source_mismatches or len(protocol.get("recovery_source_sha256", {})) != 2:
        raise F4A1ARecoveryError(
            f"F4_A1A_RECOVERY_SOURCE_DRIFT: {source_mismatches}"
        )
    return result


def archive_attempt_1_for_authorized_recovery(root: Path) -> Path:
    verify_recovery_authority(root)
    source = root / ATTEMPT_1
    archive = root / ARCHIVE
    source.replace(archive)
    if source.exists() or not archive.is_dir():
        raise F4A1ARecoveryError("F4_A1A_ATTEMPT_1_ARCHIVE_ATOMIC_MOVE_FAILED")
    return archive
