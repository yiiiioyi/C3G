import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


def test_validation_failure_closure_is_exact():
    root = Path("outputs/f4_a1a_raw_success_collection/validation_failures/attempt-3")
    manifest = json.loads((root / "ARCHIVE_MANIFEST.json").read_text())
    canonical = {key: value for key, value in manifest.items() if key != "manifest_sha256"}
    assert manifest["manifest_sha256"] == sha256_json(canonical)
    assert all(sha256_file(root / name) == expected for name, expected in manifest["files_sha256"].items())


def test_validation_recovery_authorization_is_exact():
    protocol = json.loads(Path("F4_A1A_VALIDATION_RECOVERY_PROTOCOL.json").read_text())
    validation = json.loads(Path("outputs/f4_a1a_raw_success_collection/F4_A1A_INDEPENDENT_VALIDATION.json").read_text())
    assert protocol["status"] == "F4_A1A_INDEPENDENT_VALIDATION_RECOVERY_ATTEMPT_4_PASS"
    assert protocol["automatic_retry"] is False
    assert protocol["attempt_4_result"]["checks_passed"] == protocol["attempt_4_result"]["checks_total"] == 101
    assert validation["status"] == "F4_A1A_INDEPENDENT_VALIDATION_PASS"
