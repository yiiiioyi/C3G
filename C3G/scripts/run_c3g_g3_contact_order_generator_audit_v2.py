#!/usr/bin/env python3
"""Versioned G3-C V2 runner: goal-subject target disambiguation only."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
V1_RUNNER = ROOT / "scripts/run_c3g_g3_contact_order_generator_audit_v1.py"
V2 = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v2"


def load_v1():
    spec = importlib.util.spec_from_file_location("g3c_v1_runner", V1_RUNNER)
    if spec is None or spec.loader is None:
        raise RuntimeError("G3C_V2_V1_RUNNER_IMPORT_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def goal_subject(adapter):
    definition = adapter.task_definition
    if definition is None or not definition.goal_state or len(definition.goal_state[0]) < 2:
        raise RuntimeError("G3C_V2_BDDL_GOAL_SUBJECT_UNAVAILABLE")
    target = str(definition.goal_state[0][1])
    if target not in adapter.env.env.obj_body_id:
        raise RuntimeError(f"G3C_V2_BDDL_GOAL_SUBJECT_NOT_RUNTIME_OBJECT:{target}")
    return target


def rewrite_result(module) -> None:
    if not module.REPORT.exists():
        return
    value = json.loads(module.REPORT.read_text())
    value["schema_version"] = "c3g_g3_contact_order_generator_audit_report_v2"
    value["status"] = "G3C_V2_OUTCOME_BLIND_GENERATOR_AUDIT_PASS_G3D_READY_NOT_EXECUTED" if value.get("failures") == [] else "G3C_V2_OUTCOME_BLIND_GENERATOR_AUDIT_FAIL_CLOSED"
    value["repair"] = {"target_selector": "official_bddl_goal_subject", "v1_failure_preserved": "outputs/c3g_g3_contact_order_generator_audit/v1/G3_CONTACT_ORDER_GENERATOR_AUDIT_FAILURE_V1.json", "automatic_retry": False}
    value.pop("report_sha256", None)
    value["report_sha256"] = module.sha256_json(value)
    module.atomic_json(module.REPORT, value)
    if module.FAILURE.exists():
        failure = json.loads(module.FAILURE.read_text())
        failure["schema_version"] = "c3g_g3_contact_order_generator_audit_failure_v2"
        failure["status"] = "G3C_V2_RUNTIME_FAIL_CLOSED"
        module.atomic_json(module.FAILURE, failure)


def main() -> int:
    module = load_v1()
    module.PROTO = V2 / "G3_CONTACT_ORDER_GENERATOR_AUDIT_PROTOCOL_V2.json"
    module.AUTH = V2 / "G3_CONTACT_ORDER_GENERATOR_AUDIT_AUTHORIZATION_V2.json"
    module.OUT = V2
    module.REPORT = V2 / "G3_CONTACT_ORDER_GENERATOR_AUDIT_REPORT_V2.json"
    module.T0 = V2 / "G3_CONTACT_ORDER_GENERATOR_AUDIT_T0_V2.json"
    module.FAILURE = V2 / "G3_CONTACT_ORDER_GENERATOR_AUDIT_FAILURE_V2.json"
    module._task_target = goal_subject
    code = module.main()
    rewrite_result(module)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
