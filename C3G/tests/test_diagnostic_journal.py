import hashlib
import json
from pathlib import Path

from c3g.experiments.diagnostic_journal import DecisionDiagnosticJournal
from c3g.experiments.f0_r1_diagnostic import validate_replay_config
from c3g.policy.service_preflight import PolicyServiceHTTPError


def _config():
    return {
        "device": "cpu",
        "suite": "libero_spatial",
        "task_id": 0,
        "episode_index": 0,
        "environment_seed": 20260720,
        "execution_prefix": 10,
        "max_steps": 400,
        "policy_seed": 0,
        "observation_size": 64,
        "settle_steps": 10,
        "renderer_offsamples": 0,
    }


def test_replay_config_is_the_frozen_failure_episode():
    validate_replay_config(_config())


def test_journal_persists_pending_and_success_atomically(tmp_path):
    root = tmp_path / "journal"
    journal = DecisionDiagnosticJournal(root, protocol=_config())
    observation = b"observation"
    journal.record_before(
        decision_index=0,
        evidence={"observation_hash": hashlib.sha256(observation).hexdigest()},
        observation_bytes=observation,
        state_closure_bytes=b"state",
    )
    journal.record_success(
        decision_index=0,
        evidence={
            "raw_action_hash": "raw",
            "postprocessed_action_hash": "post",
            "environment_action_hash": "env",
            "response_identity_hash": "identity",
        },
    )
    decision = root / "decisions/decision-0000"
    assert (decision / "request_pending.json").is_file()
    assert (decision / "request_success.json").is_file()
    manifest = json.loads((root / "DIAGNOSTIC_MANIFEST.json").read_text())
    assert manifest["screen_status"] == "SCREEN_INCOMPLETE"
    assert manifest["task_selection_authorized"] is False
    assert not list(root.rglob("*.tmp"))


def test_journal_persists_complete_http_failure_evidence(tmp_path):
    root = tmp_path / "journal"
    journal = DecisionDiagnosticJournal(root, protocol=_config())
    observation = b"observation"
    journal.record_before(
        decision_index=3,
        evidence={"observation_hash": hashlib.sha256(observation).hexdigest()},
        observation_bytes=observation,
        state_closure_bytes=b"state",
    )
    error = PolicyServiceHTTPError(
        status_code=422,
        reason="Unprocessable Entity",
        headers={"Content-Type": "application/json"},
        response_body=b'{"error":"bad action"}',
        request_id="r3",
        request_hash="request-hash",
        observation_hash=hashlib.sha256(observation).hexdigest(),
        service_identity_sha256="identity",
        request_context={"task_id": 0, "episode_index": 0, "decision_index": 3, "environment_step": 30},
    )
    journal.record_failure(decision_index=3, error=error)
    decision = root / "decisions/decision-0003"
    assert (decision / "response_body.raw").read_bytes() == b'{"error":"bad action"}'
    failure = json.loads((decision / "request_failure.json").read_text())
    assert failure["status_code"] == 422
    assert failure["response_body_sha256"] == hashlib.sha256(b'{"error":"bad action"}').hexdigest()
    manifest = json.loads((root / "DIAGNOSTIC_MANIFEST.json").read_text())
    assert manifest["task_selection_authorized"] is False
    assert not list(root.rglob("*.tmp"))
