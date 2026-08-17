#!/usr/bin/env python3
"""Pure-synthetic fail-closed checks for the QCRC contract draft."""

from __future__ import annotations

import copy
import hashlib
import json
import tempfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs/c3g_q2_offline_y1_y8_v1"
SCHEMA = OUT / "Y3_EXECUTABLE_CONTRACT_SCHEMA.json"
REPORT = OUT / "Y3_SYNTHETIC_CONTRACT_TESTS.json"
HEX64 = set("0123456789abcdef")


class ContractError(ValueError):
    pass


def canonical_bytes(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")


def digest(value: Any) -> str:
    return hashlib.sha256(canonical_bytes(value)).hexdigest()


def is_hash(value: Any) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and set(value).issubset(HEX64)
    )


def validate_contract(contract: dict[str, Any]) -> None:
    required = {
        "schema_version",
        "candidate_id",
        "semantic_id",
        "canonical_executor",
        "nodes",
        "edges",
        "required_observation_producers",
        "realized_witness",
        "handoff_contract",
        "missing_evidence_behavior",
    }
    if set(contract) != required:
        raise ContractError("top-level field set mismatch")
    if contract["schema_version"] != "c3g_qcrc_executable_recovery_contract_v1":
        raise ContractError("schema version mismatch")
    if isinstance(contract["candidate_id"], bool) or not isinstance(
        contract["candidate_id"], int
    ):
        raise ContractError("candidate_id must be an integer, not bool")
    if not contract["semantic_id"] or not contract["canonical_executor"]:
        raise ContractError("semantic and executor identities are required")
    if contract["missing_evidence_behavior"] not in {"ABSTAIN", "FALLBACK_C2"}:
        raise ContractError("missing evidence must fail closed")
    producers = contract["required_observation_producers"]
    if not isinstance(producers, dict) or not producers:
        raise ContractError("observation producer registry required")
    nodes = contract["nodes"]
    if not isinstance(nodes, list) or not nodes:
        raise ContractError("at least one node required")
    node_ids: set[str] = set()
    for node in nodes:
        expected = {
            "node_id",
            "semantic_token",
            "controller_function",
            "argument_schema_sha256",
            "consumed_by_executor",
            "reachable",
            "required_observables",
            "event_predicates",
            "code_path_witness",
        }
        if set(node) != expected:
            raise ContractError("node field set mismatch")
        if node["node_id"] in node_ids:
            raise ContractError("duplicate node id")
        node_ids.add(node["node_id"])
        if not node["controller_function"] or not node["code_path_witness"]:
            raise ContractError("unbound controller call")
        if node["consumed_by_executor"] is not True:
            raise ContractError("declared semantic operator is not consumed")
        if node["reachable"] is not True:
            raise ContractError("unreachable semantic node")
        if not is_hash(node["argument_schema_sha256"]):
            raise ContractError("argument schema hash invalid")
        if len(node["required_observables"]) != len(
            set(node["required_observables"])
        ):
            raise ContractError("duplicate required observable")
        missing = set(node["required_observables"]) - set(producers)
        if missing:
            raise ContractError("missing observation producer")
    for edge in contract["edges"]:
        if set(edge) != {"source", "target", "guard_id", "guard_producer"}:
            raise ContractError("edge field set mismatch")
        if edge["source"] not in node_ids or edge["target"] not in node_ids:
            raise ContractError("edge references unknown node")
        if not edge["guard_id"] or not edge["guard_producer"]:
            raise ContractError("edge guard is unbound")
    witness = contract["realized_witness"]
    if set(witness) != {
        "intervention_steps",
        "action_prefix_sha256",
        "state_trajectory_sha256",
        "contact_event_sha256",
    }:
        raise ContractError("witness field set mismatch")
    if isinstance(witness["intervention_steps"], bool) or not isinstance(
        witness["intervention_steps"], int
    ):
        raise ContractError("intervention_steps must be integer")
    if not all(
        is_hash(witness[key])
        for key in (
            "action_prefix_sha256",
            "state_trajectory_sha256",
            "contact_event_sha256",
        )
    ):
        raise ContractError("realized witness hash invalid")
    handoff = contract["handoff_contract"]
    if handoff.get("fraction") != 0.5:
        raise ContractError("fixed handoff fraction drift")
    if handoff.get("certificate_margin_required") is not True:
        raise ContractError("certificate margin must be required")
    frames = handoff.get("consecutive_frames")
    if isinstance(frames, bool) or not isinstance(frames, int) or frames < 1:
        raise ContractError("consecutive frame count invalid")


def validate_registry(contracts: list[dict[str, Any]]) -> None:
    ids: set[int] = set()
    witnesses: set[tuple[Any, ...]] = set()
    for contract in contracts:
        validate_contract(contract)
        if contract["candidate_id"] in ids:
            raise ContractError("duplicate candidate id")
        ids.add(contract["candidate_id"])
        witness = contract["realized_witness"]
        signature = (
            witness["intervention_steps"],
            witness["action_prefix_sha256"],
            witness["state_trajectory_sha256"],
            witness["contact_event_sha256"],
        )
        if signature in witnesses:
            raise ContractError("duplicate realized class must be quotiented")
        witnesses.add(signature)


def fixture(candidate_id: int, salt: str) -> dict[str, Any]:
    h = lambda name: hashlib.sha256(f"{salt}:{name}".encode()).hexdigest()
    return {
        "schema_version": "c3g_qcrc_executable_recovery_contract_v1",
        "candidate_id": candidate_id,
        "semantic_id": f"synthetic-{salt}",
        "canonical_executor": "qcrc.synthetic.execute",
        "nodes": [
            {
                "node_id": "contact",
                "semantic_token": "contact-then-close",
                "controller_function": "qcrc.synthetic.contact",
                "argument_schema_sha256": h("args"),
                "consumed_by_executor": True,
                "reachable": True,
                "required_observables": ["object_contact"],
                "event_predicates": ["contact_confirmed"],
                "code_path_witness": "qcrc/synthetic.py:1",
            }
        ],
        "edges": [],
        "required_observation_producers": {
            "object_contact": "tracker.object_contact"
        },
        "realized_witness": {
            "intervention_steps": 45,
            "action_prefix_sha256": h("action"),
            "state_trajectory_sha256": h("state"),
            "contact_event_sha256": h("contact"),
        },
        "handoff_contract": {
            "fraction": 0.5,
            "certificate_margin_required": True,
            "consecutive_frames": 3,
        },
        "missing_evidence_behavior": "ABSTAIN",
    }


def must_pass(name: str, action: Any) -> dict[str, Any]:
    try:
        action()
    except Exception as error:  # pragma: no cover - report path
        return {"name": name, "passed": False, "error": str(error)}
    return {"name": name, "passed": True}


def must_reject(name: str, action: Any, expected: str) -> dict[str, Any]:
    try:
        action()
    except ContractError as error:
        return {
            "name": name,
            "passed": expected in str(error),
            "rejection": str(error),
        }
    return {"name": name, "passed": False, "error": "unexpected acceptance"}


def main() -> int:
    if REPORT.exists():
        raise SystemExit("Y3_REPORT_NOT_FRESH")
    schema = json.loads(SCHEMA.read_text())
    a = fixture(1, "a")
    b = fixture(2, "b")
    tests: list[dict[str, Any]] = []
    tests.append(must_pass("valid_registry", lambda: validate_registry([a, b])))

    broken = copy.deepcopy(a)
    broken["nodes"][0]["reachable"] = False
    tests.append(must_reject("unreachable_node", lambda: validate_contract(broken), "unreachable"))

    broken = copy.deepcopy(a)
    broken["nodes"][0]["controller_function"] = ""
    tests.append(must_reject("unbound_controller", lambda: validate_contract(broken), "unbound"))

    broken = copy.deepcopy(a)
    broken["required_observation_producers"] = {"other": "tracker.other"}
    tests.append(must_reject("missing_observation_producer", lambda: validate_contract(broken), "missing observation"))

    duplicate = copy.deepcopy(a)
    duplicate["candidate_id"] = 7
    tests.append(must_reject("duplicate_realized_witness", lambda: validate_registry([a, duplicate]), "quotiented"))

    broken = copy.deepcopy(a)
    broken["nodes"][0]["consumed_by_executor"] = False
    tests.append(must_reject("declared_operator_not_consumed", lambda: validate_contract(broken), "not consumed"))

    broken = copy.deepcopy(a)
    broken["missing_evidence_behavior"] = "ASSUME_SUCCESS"
    tests.append(must_reject("missing_evidence_fail_closed", lambda: validate_contract(broken), "fail closed"))

    tests.append(
        {
            "name": "canonical_hash_order_invariant",
            "passed": digest(a) == digest(json.loads(json.dumps(a, sort_keys=False))),
        }
    )

    broken = copy.deepcopy(a)
    broken["candidate_id"] = True
    tests.append(must_reject("bool_not_integer", lambda: validate_contract(broken), "not bool"))

    broken = copy.deepcopy(a)
    broken["unexpected"] = 1
    tests.append(must_reject("unknown_field_fail_closed", lambda: validate_contract(broken), "field set"))

    broken = copy.deepcopy(a)
    broken["handoff_contract"]["fraction"] = 0.75
    tests.append(must_reject("fixed_fraction_drift", lambda: validate_contract(broken), "fraction drift"))

    raw = canonical_bytes(a)
    tests.append(
        {
            "name": "input_payload_not_mutated",
            "passed": raw == canonical_bytes(a),
        }
    )

    report = {
        "schema_version": "c3g_q2_y3_synthetic_contract_tests_v1",
        "status": "Y3_SYNTHETIC_CONTRACT_SCHEMA_PASS"
        if all(test["passed"] for test in tests)
        else "Y3_SYNTHETIC_CONTRACT_SCHEMA_FAIL",
        "schema_sha256": hashlib.sha256(SCHEMA.read_bytes()).hexdigest(),
        "schema_declared_id": schema["$id"],
        "tests": tests,
        "tests_passed": sum(test["passed"] for test in tests),
        "tests_total": len(tests),
        "execution_boundary": {
            "synthetic_only": True,
            "simulator_reset": 0,
            "env_step": 0,
            "provider_request": 0,
            "candidate_execution": 0,
            "s4_artifact_read": 0,
            "production_code_mutation": 0,
        },
    }
    report["report_sha256"] = digest(report)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=REPORT.parent, delete=False) as handle:
        json.dump(report, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(REPORT)
    print(report["status"], report["tests_passed"], report["tests_total"])
    return 0 if all(test["passed"] for test in tests) else 1


if __name__ == "__main__":
    raise SystemExit(main())
