"""Fail-closed validator-only recovery after F4-A1a attempt-3 validation failure."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from c3g.utils.hashing import sha256_file, sha256_json


PROTOCOL = "F4_A1A_VALIDATION_RECOVERY_PROTOCOL.json"
AUTHORIZED = "F4_A1A_INDEPENDENT_VALIDATION_RECOVERY_ATTEMPT_4_AUTHORIZED_NOT_RUN"
AWAITING = "F4_A1A_INDEPENDENT_VALIDATION_RECOVERY_AUTHORIZATION_REQUIRED"


class F4A1AValidationRecoveryError(RuntimeError):
    pass


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise F4A1AValidationRecoveryError(f"JSON object required: {path}")
    return value


def verify_validation_recovery(root: Path, *, require_authorized: bool = True) -> dict[str, Any]:
    protocol = _json(root / PROTOCOL)
    output = root / "outputs/f4_a1a_raw_success_collection"
    manifest_path = output / "F4_A1A_MANIFEST.json"
    validation_path = output / "F4_A1A_INDEPENDENT_VALIDATION.json"
    report_path = output / "F4_A1A_REPORT.json"
    manifest = _json(manifest_path)
    canonical = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    checks = {
        "collector_report_hash": sha256_file(report_path) == protocol["authority"]["collector_report_sha256"],
        "collector_pass": _json(report_path).get("status") == "F4_A1A_RAW_SUCCESS_COLLECTION_PASS",
        "validation_failure_hash": sha256_file(validation_path) == protocol["authority"]["validation_failure_sha256"],
        "validation_failure_status": _json(validation_path).get("status") == "F4_A1A_INDEPENDENT_VALIDATION_FAIL",
        "manifest_file_hash": sha256_file(manifest_path) == protocol["authority"]["manifest_sha256"],
        "manifest_canonical": manifest.get("manifest_sha256") == sha256_json(canonical),
        "manifest_files_exact": all(
            sha256_file(output / relative) == expected
            for relative, expected in manifest["files_sha256"].items()
        ),
        "tracked_failure_hash": sha256_file(root / "F4_A1A_ATTEMPT_3_VALIDATION_FAILURE.json")
        == protocol["authority"]["tracked_failure_sha256"],
        "failure_archive_fresh": not (output / "validation_failures/attempt-3").exists(),
        "candidate_zero": protocol["candidate_branches"] == 0,
        "f4_a2_zero": protocol["f4_a2_branches"] == 0,
        "critic_zero": protocol["critic_training_runs"] == 0,
    }
    if not all(checks.values()):
        raise F4A1AValidationRecoveryError(
            f"F4_A1A_VALIDATION_RECOVERY_INPUT_DRIFT: "
            f"{[key for key, passed in checks.items() if not passed]}"
        )
    if require_authorized:
        if protocol.get("status") != AUTHORIZED or protocol.get("recovery_authorized") is not True:
            raise F4A1AValidationRecoveryError(AWAITING)
        mismatches = [
            relative for relative, expected in protocol["source_sha256"].items()
            if sha256_file(root / relative) != expected
        ]
        if mismatches:
            raise F4A1AValidationRecoveryError(f"F4_A1A_VALIDATION_RECOVERY_SOURCE_DRIFT: {mismatches}")
    return {"checks": checks, "protocol": protocol}


def archive_failed_validation(root: Path) -> Path:
    verify_validation_recovery(root, require_authorized=True)
    output = root / "outputs/f4_a1a_raw_success_collection"
    final = output / "validation_failures/attempt-3"
    temporary = output / "validation_failures/.attempt-3.tmp"
    temporary.mkdir(parents=True)
    shutil.copy2(output / "F4_A1A_INDEPENDENT_VALIDATION.json", temporary)
    shutil.copy2(output / "F4_A1A_MANIFEST.json", temporary)
    shutil.copy2(root / "F4_A1A_ATTEMPT_3_VALIDATION_FAILURE.json", temporary)
    files = {path.name: sha256_file(path) for path in sorted(temporary.iterdir())}
    archive_manifest = {
        "schema_version": "c3g_f4_a1a_validation_failure_archive_v1",
        "attempt_index": 3,
        "status": "F4_A1A_INDEPENDENT_VALIDATION_FAIL",
        "files_sha256": files,
    }
    archive_manifest["manifest_sha256"] = sha256_json(archive_manifest)
    (temporary / "ARCHIVE_MANIFEST.json").write_text(
        json.dumps(archive_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    temporary.replace(final)
    return final
