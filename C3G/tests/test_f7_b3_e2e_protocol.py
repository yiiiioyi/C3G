import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _load(path):
    return json.loads(path.read_text())


def _lines(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _self_hash(document, field):
    return _hash({key: value for key, value in document.items() if key != field}) == document[field]


def test_f7_b3_t0_inventory_is_exact():
    output = ROOT / "outputs/f7_b_harm_collection_v1"
    t0 = _load(output / "F7_B3_T0_EVIDENCE_LOCK.json")
    mapping = _lines(output / "F7_B_HARM_CANDIDATE_MAPPING.jsonl")
    assert _self_hash(t0, "t0_sha256")
    assert t0["workload"] == {"formal": 288, "reuse": 72, "new": 216}
    assert len(mapping) == 96
    assert {row["canonical_row"] for row in mapping} == {20, 13, 6, 24, 49, 35}
    assert {row["candidate_index"] for row in mapping} == {0, 1, 2, 7}
    assert all(row["candidate_outcome_fields_read"] == 0 for row in mapping)


def test_recovery_environment_is_canonical_and_zero_execution():
    recovery = ROOT / "outputs/f7_b_harm_collection_v1/recovery_attempt_2_v1"
    environment = _load(recovery / "F7_B3_RECOVERY_ENVIRONMENT_LOCK.json")
    t0 = _load(recovery / "F7_B3_RECOVERY_T0.json")
    validation = _load(recovery / "F7_B3_RECOVERY_INDEPENDENT_VALIDATION.json")
    assert _self_hash(environment, "environment_identity_sha256")
    assert _self_hash(t0, "t0_sha256")
    assert _self_hash(validation, "validation_sha256")
    assert environment["canonical_python"]["exact_path"] == "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python"
    assert t0["attempt_1_preserved_reuse_prefix"] == 3
    assert t0["simulator_resets"] == t0["provider_requests"] == 0
    assert t0["recovery_execution"]["rerun_prefix_rows"] == 0


def test_label_protocol_and_feasibility_gate_are_frozen():
    preflight = ROOT / "outputs/f7_generator_v1_label_preflight_v1"
    label_protocol = _load(preflight / "F7_B_COUNTERFACTUAL_LABEL_PROTOCOL.json")
    feasibility = _load(ROOT / "outputs/f7_b_harm_collection_v1/label_feasibility_v1/F7_B_LABEL_FEASIBILITY_PROTOCOL.json")
    assert _self_hash(label_protocol, "document_sha256")
    assert _self_hash(feasibility, "protocol_sha256")
    assert feasibility["status"] == "FROZEN_BEFORE_HARM_OUTCOMES_AVAILABLE"
    assert feasibility["splitting"]["method"] == "LEAVE_ONE_PARENT_OUT"
    assert feasibility["execution_boundary"]["harm_outcome_fields_read"] == 0
    assert feasibility["pass_gate"]["repeat_instability_max"] == 0.25


def test_pair_label_truth_table():
    def label(base, candidate):
        if sum(base) not in (0, 3) or sum(candidate) not in (0, 3):
            return "UNSTABLE"
        if sum(base) == 0 and sum(candidate) == 3:
            return "STABLE_RESCUE"
        if sum(base) == 0:
            return "STABLE_SAME_FAILURE"
        if sum(candidate) == 0:
            return "STABLE_HARM"
        return "STABLE_SAME_SUCCESS"

    assert label([False] * 3, [True] * 3) == "STABLE_RESCUE"
    assert label([False] * 3, [False] * 3) == "STABLE_SAME_FAILURE"
    assert label([True] * 3, [False] * 3) == "STABLE_HARM"
    assert label([True] * 3, [True] * 3) == "STABLE_SAME_SUCCESS"
    assert label([True] * 3, [True, False, True]) == "UNSTABLE"
