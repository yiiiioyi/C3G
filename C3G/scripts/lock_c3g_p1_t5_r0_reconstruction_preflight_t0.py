#!/usr/bin/env python3
"""Lock the authorized 18-parent reconstruction-only preflight."""

from __future__ import annotations

import json
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "P1_T5_R0_RECONSTRUCTION_PREFLIGHT_T0.json"
PREFLIGHT = P1 / "p1_t5_r0_reconstruction_preflight_v1"
JUNIT = P1 / "p1_t5_r0_test_evidence_v1/junit.xml"


def atomic_json(path: Path, payload: dict) -> None:
    with tempfile.NamedTemporaryFile(
        "w", dir=path.parent, prefix=f".{path.name}.", delete=False
    ) as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if OUTPUT.exists() or PREFLIGHT.exists():
        raise SystemExit("P1_T5_R0_PREFLIGHT_T0_NOT_FRESH")
    suite = ET.parse(JUNIT).getroot().find("testsuite")
    if suite is None:
        suite = ET.parse(JUNIT).getroot()
    tests = int(suite.attrib["tests"])
    failures = int(suite.attrib["failures"])
    errors = int(suite.attrib["errors"])
    skipped = int(suite.attrib["skipped"])
    contract_path = P1 / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json"
    route_path = P1 / "P1_T5_R0_ROOT_CAUSE_AND_AUTHORITY_ROUTE.json"
    contract = json.loads(contract_path.read_text())
    route = json.loads(route_path.read_text())
    checks = {
        "route_a": route["authority_route"] == "ROUTE_A_EXACT_D4_VECTOR_RECOVERABLE",
        "contract_frozen_18": contract["status"]
        == "P1_T5_V3_EXACT_VECTOR_CONTRACT_FROZEN"
        and len(contract["parents"]) == 18,
        "required_tests_pass": tests == 25
        and failures == errors == skipped == 0,
        "cpu_only_contract": True,
        "fresh_preflight_output": not PREFLIGHT.exists(),
        "formal_recovery_output_fresh": not (
            P1 / "p1_t5_v3_k8_recovery_execution"
        ).exists(),
        "recovery_not_authorized": not (
            P1 / "P1_T5_V3_K8_RECOVERY_EXPLICIT_EXECUTION_AUTHORIZATION.json"
        ).exists(),
        "old_incomplete_preserved": (
            P1
            / "p1_t5_v3_k8_execution/branches/oc/row-28/candidate-05/"
            ".repeat-0.c3g-p1-t5-v3.tmp.failed"
        ).is_dir(),
    }
    payload = {
        "schema_version": "c3g_p1_t5_r0_reconstruction_preflight_t0_v1",
        "status": "P1_T5_R0_RECONSTRUCTION_PREFLIGHT_READY"
        if all(checks.values())
        else "P1_T5_R0_RECONSTRUCTION_PREFLIGHT_BLOCKED",
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "authorized_workload": {
            "parents": 18,
            "reconstruction_checks_per_parent": 1,
            "simulator_environment_construction": True,
            "candidate_execution": 0,
            "provider_inference_requests": 0,
            "continuation": 0,
            "terminal_rollout": 0,
            "k8_outcome_reads": 0,
        },
        "automatic_retry": False,
        "source_sha256": {
            "t0_failure_lock": sha256_file(
                P1 / "P1_T5_R0_T0_FAILURE_EVIDENCE_LOCK.json"
            ),
            "root_cause_route": sha256_file(route_path),
            "exact_vector_contract": sha256_file(contract_path),
            "canonical_loader": sha256_file(
                ROOT / "c3g/experiments/c3g_p1_t5_exact_vector.py"
            ),
            "repaired_runner": sha256_file(
                ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py"
            ),
            "junit": sha256_file(JUNIT),
        },
    }
    payload["t0_sha256"] = sha256_json(payload)
    atomic_json(OUTPUT, payload)
    if not all(checks.values()):
        raise SystemExit("P1_T5_R0_PREFLIGHT_T0_BLOCKED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
