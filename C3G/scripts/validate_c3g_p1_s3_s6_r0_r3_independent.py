#!/usr/bin/env python3
"""Independent offline validation of R0-R3 test-debt remediation."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
R1 = P1 / "p1_s3_s6_r0_r1_serialization_recovery_v1"
R2 = P1 / "p1_s3_s6_r0_r2_test_disposal_audit_v1"
R3 = P1 / "p1_s3_s6_r0_r3_test_debt_remediation_v1"
S = P1 / "p1_s3_s6_execution_v1"
TESTS = [
    ROOT / "tests/test_c3g_p1_t5_r0_exact_vector_contract.py",
    ROOT / "tests/test_c3g_p1_t5_r5_acceptance.py",
    ROOT / "tests/test_c3g_p1_t5_v3_protocol.py",
]


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    t0 = load(R3 / "P1_S3_S6_R0_R3_T0_EVIDENCE_LOCK.json")
    matrix = load(R3 / "P1_S3_S6_R0_R3_SEVEN_ITEM_DISPOSITION_MATRIX.json")
    evidence = load(R3 / "P1_S3_S6_R0_R3_REMEDIATION_EVIDENCE.json")
    status = load(R3 / "P1_S3_S6_R0_R3_STATUS.json")
    attribution = load(R2 / "P1_S3_S6_R0_R2_FAILURE_ATTRIBUTION.json")
    inventory = load(R2 / "P1_S3_S6_R0_R2_SEVEN_FAILURES_INVENTORY.json")
    junit = ET.parse(R3 / "P1_S3_S6_R0_R3_FULL_SUITE_JUNIT.xml").getroot()
    suite = junit.find("testsuite")
    if suite is None and junit.tag == "testsuite":
        suite = junit
    assert suite is not None

    original_nodes = [row["node_id"] for row in inventory["failures"]]
    original_categories = [
        row["classification"] for row in attribution["failures"]
    ]
    matrix_nodes = [row["node_id"] for row in matrix["items"]]
    matrix_categories = [row["category"] for row in matrix["items"]]
    repair_nodes = [row["node_id"] for row in evidence["repairs"]]
    forbidden = re.compile(
        r"pytest\.mark\.(?:skip|xfail)|pytest\.(?:skip|xfail)|"
        r"@unittest\.skip"
    )
    test_text = "\n".join(path.read_text() for path in TESTS)
    diff_check = subprocess.run(
        ["git", "diff", "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    before = t0["source_sha256"]
    after = evidence["production_sha256_after_r3"]
    checks = {
        "r2_route_exact": load(R2 / "P1_S3_S6_R0_R2_STATUS.json")["status"]
        == "P1_S3_S6_R0_R2_PATCH_NOT_CAUSAL_HISTORICAL_TEST_DEBT_REMEDIATION_REQUIRED",
        "exactly_seven_original_failures": len(original_nodes) == 7,
        "matrix_nodes_exact": matrix_nodes == original_nodes,
        "attribution_categories_unchanged": matrix_categories
        == original_categories,
        "seven_repairs_registered": repair_nodes == original_nodes,
        "seven_individual_pass": evidence["isolation_validation"][
            "seven_individual"
        ]
        == "PASS_7_OF_7",
        "forward_and_reverse_pass": evidence["isolation_validation"][
            "forward_fixed_order"
        ]
        == "PASS_7_OF_7"
        and evidence["isolation_validation"]["reverse_fixed_order"]
        == "PASS_7_OF_7",
        "no_skip_xfail": forbidden.search(test_text) is None
        and evidence["full_suite"]["skipped"] == 0
        and evidence["full_suite"]["xfail"] == 0,
        "full_suite_497_green": int(suite.attrib["tests"]) == 497
        and int(suite.attrib["failures"]) == 0
        and int(suite.attrib["errors"]) == 0
        and int(suite.attrib["skipped"]) == 0,
        "full_suite_single_run": evidence["full_suite"]["runs"] == 1,
        "cpu_guard_pass": evidence["engineering_acceptance"]["cpu_guard"][
            "status"
        ]
        == "PASS"
        and evidence["engineering_acceptance"]["cpu_guard"][
            "selected_device"
        ]
        == "cpu"
        and evidence["engineering_acceptance"]["cpu_guard"][
            "cuda_visible_devices"
        ]
        == "",
        "git_diff_check_pass": diff_check.returncode == 0,
        "production_scientific_hashes_exact": (
            before["diagnostic_serialization_patch"]
            == after["diagnostic_serialization_patch"]
            == sha256(ROOT / "scripts/diagnose_c3g_p1_s3_s6_r0_closure.py")
            and before["v3_guarded_runner"]
            == after["v3_guarded_runner"]
            == sha256(ROOT / "scripts/run_c3g_p1_t5_v3_k8_guarded.py")
            and before["r6_guarded_runner"]
            == after["r6_guarded_runner"]
            == sha256(ROOT / "scripts/run_c3g_p1_t5_r6_full_432_guarded.py")
            and before["r5_runtime"]
            == after["r5_runtime"]
            == sha256(ROOT / "c3g/experiments/c3g_p1_t5_r5_runtime.py")
        ),
        "test_hashes_exact": (
            sha256(TESTS[0])
            == evidence["test_sha256_after_r3"]["test_exact_vector"]
            and sha256(TESTS[1])
            == evidence["test_sha256_after_r3"]["test_r5_acceptance"]
            and sha256(TESTS[2])
            == evidence["test_sha256_after_r3"]["test_v3_protocol"]
        ),
        "r0_t1_not_executed": not (
            P1 / "p1_s3_s6_r0_r1_field_inventory_v1"
        ).exists()
        and evidence["forbidden_execution"]["r0_t1"] == 0,
        "r0_t2_and_54_preflight_not_run": evidence["forbidden_execution"][
            "r0_t2"
        ]
        == 0
        and evidence["forbidden_execution"]["parent_preflight_54"] == 0,
        "s4_zero_of_1296": sum(
            1 for path in (S / "s4_formal_execution").rglob("*") if path.is_file()
        )
        == 0
        and evidence["forbidden_execution"]["formal_s4_branches"] == 0,
        "provider_candidate_outcome_zero": evidence["forbidden_execution"][
            "provider_inferences"
        ]
        == 0
        and evidence["forbidden_execution"]["candidate_executions"] == 0
        and evidence["forbidden_execution"]["outcome_reads"] == 0,
        "final_status_exact": status["status"]
        == "P1_S3_S6_R0_R3_FULL_TEST_SUITE_GREEN_R0_T1_REAUTHORIZATION_READY"
        and status["r0_t1"] == "AUTHORIZED_NOT_RUN"
        and status["r0_t2"] == "NOT_AUTHORIZED",
    }
    passed = sum(bool(value) for value in checks.values())
    report = {
        "schema_version": "c3g_p1_s3_s6_r0_r3_independent_validation_v1",
        "status": (
            "P1_S3_S6_R0_R3_INDEPENDENT_VALIDATION_PASS"
            if passed == len(checks)
            else "P1_S3_S6_R0_R3_INDEPENDENT_VALIDATION_FAIL"
        ),
        "date": "2026-07-27",
        "checks": checks,
        "checks_passed": passed,
        "checks_total": len(checks),
        "imports_remediation_implementation": False,
        "simulator_resets": 0,
        "env_steps": 0,
        "provider_inferences": 0,
        "candidate_executions": 0,
        "outcome_reads": 0,
        "source_sha256": {
            "t0": sha256(R3 / "P1_S3_S6_R0_R3_T0_EVIDENCE_LOCK.json"),
            "matrix": sha256(
                R3 / "P1_S3_S6_R0_R3_SEVEN_ITEM_DISPOSITION_MATRIX.json"
            ),
            "evidence": sha256(
                R3 / "P1_S3_S6_R0_R3_REMEDIATION_EVIDENCE.json"
            ),
            "junit": sha256(
                R3 / "P1_S3_S6_R0_R3_FULL_SUITE_JUNIT.xml"
            ),
            "status": sha256(R3 / "P1_S3_S6_R0_R3_STATUS.json"),
        },
    }
    atomic_json(
        R3 / "P1_S3_S6_R0_R3_INDEPENDENT_VALIDATION.json", report
    )
    print(report["status"])
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
