import json
from pathlib import Path

from c3g.utils.hashing import sha256_file


def test_attempt_1_and_attempt_2_failure_evidence_is_exact():
    protocol = json.loads(Path("F4_A1A_RECOVERY_ATTEMPT_3_PROTOCOL.json").read_text())
    attempt_1 = Path(protocol["authority"]["attempt_1_archive_manifest"])
    attempt_2 = Path("outputs/f4_a1a_raw_success_collection_attempt_2_pipeline_blocked/F4_A1A_MANIFEST.json")
    assert sha256_file(attempt_1) == protocol["authority"]["attempt_1_archive_manifest_sha256"]
    assert sha256_file(attempt_2) == protocol["authority"]["attempt_2_manifest_sha256"]


def test_attempt_3_authorization_and_source_hashes_are_exact():
    protocol = json.loads(Path("F4_A1A_RECOVERY_ATTEMPT_3_PROTOCOL.json").read_text())
    lock = json.loads(Path("F4_A1A_ATTEMPT_3_AUTHORIZATION_LOCK.json").read_text())
    assert protocol["recovery_authorized"] is True
    assert protocol["automatic_retry"] is False
    assert sha256_file(Path("F4_A1A_RECOVERY_ATTEMPT_3_PROTOCOL.json")) == lock["recovery_protocol_sha256"]
    assert all(sha256_file(Path(name)) == expected for name, expected in protocol["source_sha256"].items())
