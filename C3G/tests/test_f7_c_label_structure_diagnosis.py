import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f7_c_label_structure_diagnosis_v1"


def load(name):
    return json.loads((OUT / name).read_text())


def object_hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def test_f7_c_unique_route_and_precedence_are_frozen():
    protocol = load("F7_C_DIAGNOSIS_PROTOCOL.json")
    route = load("F7_C_DIAGNOSIS_ROUTE.json")
    assert route["route_precedence"] == protocol["route_precedence"]
    assert route["status"] == "F7_C_STATIC_GATE_UNLEARNABLE"
    assert route["decision_inputs"] == {
        "prefix_response_gate_pass": False,
        "support_retrieval_gate_pass": False,
        "interaction_gate_pass_diagnostic_only": False,
        "insufficient_parent_diversity": False,
    }


def test_f7_c_outputs_are_self_hashed_and_independently_validated():
    fields = {
        "F7_C_T0_EVIDENCE_LOCK.json": "t0_sha256",
        "F7_C_DIAGNOSIS_PROTOCOL.json": "protocol_sha256",
        "F7_C_LABEL_STRUCTURE_AUDIT.json": "structure_sha256",
        "F7_C_SUPPORT_DOMAIN_AUDIT.json": "support_sha256",
        "F7_C_SIMPLE_TRANSFERABILITY_AUDIT.json": "transfer_sha256",
        "F7_C_EARLY_RESPONSE_AUDIT.json": "early_sha256",
        "F7_C_DIAGNOSIS_ROUTE.json": "route_sha256",
        "F7_C_DIAGNOSIS_INDEPENDENT_VALIDATION.json": "validation_sha256",
        "F7_C_DIAGNOSIS_POST_AUDIT.json": "audit_sha256",
    }
    for name, field in fields.items():
        document = load(name)
        assert object_hash({key: value for key, value in document.items() if key != field}) == document[field]
    validation = load("F7_C_DIAGNOSIS_INDEPENDENT_VALIDATION.json")
    audit = load("F7_C_DIAGNOSIS_POST_AUDIT.json")
    assert validation["status"] == "PASS" and validation["checks_passed"] == validation["checks_total"] == 19
    assert audit["status"] == "PASS" and audit["checks_passed"] == audit["checks_total"] == 13


def test_f7_c_forbidden_execution_stayed_zero():
    route = load("F7_C_DIAGNOSIS_ROUTE.json")
    counters = route["execution_counters"]
    assert counters["baseline_model_fits"] == 60
    assert all(value == 0 for key, value in counters.items() if key != "baseline_model_fits")
    assert not (ROOT / "outputs/f7_c_timing_handoff_v1").exists()
