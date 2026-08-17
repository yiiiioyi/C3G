from pathlib import Path

import json


def test_attempt_1_recovery_protocol_preserves_completed_failure_route():
    result = json.loads(Path("F4_A1A_RECOVERY_PROTOCOL.json").read_text())
    assert result["attempt_2_result"]["status"] == "F4_A1A_PIPELINE_BLOCKED"
    assert result["attempt_2_result"]["completed_rollouts"] == 0
    assert result["attempt_2_result"]["provider_inference_requests"] == 0


def test_attempt_2_is_closed_without_retry():
    result = json.loads(Path("F4_A1A_RECOVERY_PROTOCOL.json").read_text())
    assert result["status"] == "F4_A1A_RECOVERY_ATTEMPT_2_PIPELINE_BLOCKED"
    assert result["automatic_retry"] is False
    assert result["attempt_2_result"]["retry_performed"] is False
