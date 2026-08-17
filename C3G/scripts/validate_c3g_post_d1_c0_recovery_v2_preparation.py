#!/usr/bin/env python3
"""Static independent preparation gate for C0 Recovery V2."""

from __future__ import annotations

import ast
import json
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_post_d1_staged_research_v1/c0_recovery_v2_control"
OUTPUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/c0_signal_access_recovery_v2"
LOCK = ROOT / "outputs/c3g_post_d1_staged_research_v1/c0_launcher_attempt1_failure/C0_ATTEMPT1_LAUNCHER_FAILURE_LOCK.json"
RUNNER = ROOT / "scripts/run_c3g_post_d1_c0_signal_access.py"
VALIDATOR = ROOT / "scripts/validate_c3g_post_d1_c0_signal_access.py"
SUPERVISOR = ROOT / "scripts/supervise_c3g_post_d1_c0_recovery_v2.py"
CONFIG = ROOT / "configs/external_policy_identity.json"
SERVICE_EQUIVALENCE = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_r6r2_s4_suffix_recovery_v1/P1_S4_SUFFIX_SERVICE_EQUIVALENCE.json"


def main() -> int:
    lock = json.loads(LOCK.read_text())
    config = json.loads(CONFIG.read_text())
    equivalence = json.loads(SERVICE_EQUIVALENCE.read_text())
    runner_text = RUNNER.read_text()
    tree = ast.parse(runner_text)
    imports = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module}
    supervisor_text = SUPERVISOR.read_text()
    checks = {
        "attempt1_locked_zero_requests": lock["status"] == "C0_ATTEMPT1_PRE_MAIN_PYTHONPATH_FAILURE_LOCKED" and lock["action_inference"] == lock["simulator_reset"] == lock["candidate_execution"] == 0,
        "seed_plan_unchanged": "SEED_PLAN = (0, 0, 0, 1, 2, 3, 4)" in runner_text,
        "same_fixed_observation_authority": 'P1_T5_R3_FIXED_PROBE_AUTHORITY.json' in runner_text,
        "v3_config_only_live_authority": 'CONFIG = ROOT / "configs/external_policy_identity.json"' in runner_text and config["registration_status"] == "S1_D2_V3_IDENTITY_REGISTERED",
        "no_simulator_or_candidate_import": not any(module.startswith("c3g.sim") or module.startswith("c3g.candidates") for module in imports),
        "request_accounting_exact": '"planned_http_requests": 20' in runner_text and '"http_identity_requests": 10' in runner_text and '"http_action_requests": 7' in runner_text,
        "historical_v3_equivalence_pass": equivalence["status"] == "P1_S4_SUFFIX_SERVICE_EQUIVALENCE_PASS" and equivalence["source_sha256"]["config"] == sha256_file(CONFIG),
        "authorization_gate_fail_closed": "C0_RECOVERY_V2_EXPLICIT_AUTHORIZATION_MISSING" in supervisor_text and "C0_RECOVERY_V2_AUTHORIZATION_INVALID" in supervisor_text,
        "fresh_output_and_logs": not OUTPUT.exists() and not (CONTROL / "C0_RECOVERY_V2.stdout.log").exists() and not (CONTROL / "C0_RECOVERY_V2.stderr.log").exists(),
        "no_authorization_yet": not (CONTROL / "C0_RECOVERY_V2_AUTHORIZATION.json").exists(),
    }
    passed = all(checks.values())
    value = {
        "schema_version": "c3g_post_d1_c0_recovery_v2_preparation_validation_v1",
        "status": "C0_RECOVERY_V2_PREPARATION_PASS_AWAITING_EXPLICIT_AUTHORIZATION" if passed else "C0_RECOVERY_V2_PREPARATION_BLOCKED",
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "bounded_repairs": ["launcher PYTHONPATH via frozen runtime environment", "obsolete V2 registration -> existing frozen V3 registration", "correct endpoint-request accounting only"],
        "seed_plan_changed": False,
        "observation_changed": False,
        "signal_gate_changed": False,
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
        "automatic_retry": False,
        "source_sha256": {
            "attempt1_lock": sha256_file(LOCK),
            "runner": sha256_file(RUNNER),
            "validator": sha256_file(VALIDATOR),
            "supervisor": sha256_file(SUPERVISOR),
            "v3_config": sha256_file(CONFIG),
            "service_equivalence": sha256_file(SERVICE_EQUIVALENCE),
        },
    }
    value["validation_sha256"] = sha256_json(value)
    CONTROL.mkdir(parents=True, exist_ok=True)
    target = CONTROL / "C0_RECOVERY_V2_PREPARATION_VALIDATION.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(target)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
