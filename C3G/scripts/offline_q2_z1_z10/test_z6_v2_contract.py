#!/usr/bin/env python3
"""Standalone synthetic validator for the Z6 contract design."""

from __future__ import annotations

import copy
import hashlib
import json


TOP = {"contract_id", "candidate_class_id", "task_adapter_id", "fraction", "operators", "consumption_edges", "witness_requirements", "fallback", "static_contract_sha256"}
OP = {"operator_id", "kind", "value", "dtype", "shape", "producer", "consumer"}
KINDS = {"target_offset", "wrist_yaw", "gripper_transition", "hold_duration", "lift_scale", "noop_base"}


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def seal(value):
    value = copy.deepcopy(value)
    value["static_contract_sha256"] = digest({k: v for k, v in value.items() if k != "static_contract_sha256"})
    return value


def validate(value):
    if set(value) != TOP or type(value["fraction"]) not in {int, float} or value["fraction"] != 0.5:
        return False
    if value["fallback"] not in {"RETURN_C2", "ABSTAIN"}:
        return False
    operators = value["operators"]
    if not operators or any(set(op) != OP or op["kind"] not in KINDS for op in operators):
        return False
    ids = [op["operator_id"] for op in operators]
    if len(ids) != len(set(ids)) or any(not op["producer"] or not op["consumer"] for op in operators):
        return False
    if any(type(op["value"]) is bool for op in operators):
        return False
    edges = value["consumption_edges"]
    if any(set(e) != {"from", "to"} for e in edges):
        return False
    adjacency = {operator_id: [] for operator_id in ids}
    for edge in edges:
        if edge["from"] in adjacency:
            adjacency[edge["from"]].append(edge["to"])
    visiting, visited = set(), set()
    def visit(node):
        if node in visiting:
            return False
        if node in visited:
            return True
        visiting.add(node)
        for target in adjacency.get(node, []):
            if target in adjacency and not visit(target):
                return False
        visiting.remove(node); visited.add(node)
        return True
    if not all(visit(node) for node in ids):
        return False
    witnesses = value["witness_requirements"]
    if len(witnesses) != len(ids) or {w["operator_id"] for w in witnesses} != set(ids):
        return False
    if any("outcome" in json.dumps(w).lower() or "terminal_success" in json.dumps(w).lower() for w in witnesses):
        return False
    return value["static_contract_sha256"] == digest({k: v for k, v in value.items() if k != "static_contract_sha256"})


def fixture():
    raw = {"contract_id": "QCRC-C1-v2", "candidate_class_id": "RC1", "task_adapter_id": "TASK-A", "fraction": 0.5, "operators": [{"operator_id": "offset", "kind": "target_offset", "value": [0.0, 0.0, 0.03], "dtype": "float64", "shape": [3], "producer": "mod:make_target@sha", "consumer": "controller.goal_pos@pre_candidate"}], "consumption_edges": [{"from": "offset", "to": "controller.goal_pos"}], "witness_requirements": [{"operator_id": "offset", "consumer_path": "controller.goal_pos", "checkpoint": "pre_candidate", "expected_effect": "exact +z offset", "evidence_fields": ["value_sha256", "action_prefix_sha256", "state_prefix_sha256", "contact_event_prefix_sha256"]}], "fallback": "RETURN_C2"}
    return seal(raw)


def main():
    tests = {"valid": validate(fixture())}
    for name, mutate in {
        "missing_producer": lambda x: x["operators"][0].__setitem__("producer", ""),
        "missing_consumer": lambda x: x["operators"][0].__setitem__("consumer", ""),
        "missing_witness": lambda x: x.__setitem__("witness_requirements", []),
        "unknown_field": lambda x: x.__setitem__("extra", 1),
        "bool_fraction": lambda x: x.__setitem__("fraction", True),
        "fraction_drift": lambda x: x.__setitem__("fraction", 0.75),
        "forbidden_outcome": lambda x: x["witness_requirements"][0].__setitem__("expected_effect", "terminal_success outcome"),
        "hash_drift": lambda x: x["operators"][0].__setitem__("value", [1, 2, 3]),
    }.items():
        item = fixture(); mutate(item); tests[name] = not validate(item)
    duplicate = fixture(); duplicate["operators"].append(copy.deepcopy(duplicate["operators"][0])); duplicate = seal({k: v for k, v in duplicate.items() if k != "static_contract_sha256"}); tests["duplicate_operator"] = not validate(duplicate)
    cycle = fixture(); cycle["operators"].append({"operator_id": "yaw", "kind": "wrist_yaw", "value": 0.1, "dtype": "float64", "shape": [], "producer": "m:y@h", "consumer": "offset"}); cycle["consumption_edges"] = [{"from": "offset", "to": "yaw"}, {"from": "yaw", "to": "offset"}]; cycle["witness_requirements"].append({"operator_id": "yaw", "consumer_path": "offset", "checkpoint": "pre_candidate", "expected_effect": "yaw", "evidence_fields": []}); cycle = seal({k: v for k, v in cycle.items() if k != "static_contract_sha256"}); tests["cycle"] = not validate(cycle)
    declared = ["RC0", "RC1", "RC2"]
    realized = {"RC0": "h0", "RC1": "h1", "RC2": "h1"}
    tests["nominal_class_collapse_detected"] = len(declared) != len(set(realized.values()))
    report = {"status": "Z6_V2_CONTRACT_SYNTHETIC_PASS" if all(tests.values()) else "Z6_V2_CONTRACT_SYNTHETIC_FAIL", "checks": tests, "checks_passed": sum(tests.values()), "checks_total": len(tests)}
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if all(tests.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
