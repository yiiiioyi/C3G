#!/usr/bin/env python3
"""Independently validate Post-D1 A0-A3 without importing its builder."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/a0_evidence_protocol_lock"
EVIDENCE = OUT / "POST_D1_A0_EVIDENCE_LOCK.json"
PROTOCOL = OUT / "POST_D1_STAGED_PROTOCOL.json"
STATUS = OUT / "POST_D1_A0_A3_STATUS.json"
REPORT = OUT / "POST_D1_A0_A3_INDEPENDENT_VALIDATION.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_object(path: Path) -> dict:
    value = json.loads(path.read_text())
    if not isinstance(value, dict):
        raise ValueError(f"not object:{path}")
    return value


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True, ensure_ascii=False)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    if REPORT.exists():
        raise SystemExit("POST_D1_A0_VALIDATION_NOT_FRESH")
    checks: list[dict] = []

    def check(name: str, passed: bool, detail: object) -> None:
        checks.append({"name": name, "pass": bool(passed), "detail": detail})

    for path in (EVIDENCE, PROTOCOL, STATUS):
        check(f"canonical_parse:{path.name}", isinstance(read_object(path), dict), path.stat().st_size)
    evidence = read_object(EVIDENCE)
    protocol = read_object(PROTOCOL)
    status = read_object(STATUS)

    check("evidence_status", evidence.get("status") == "POST_D1_A0_AUTHORITATIVE_EVIDENCE_LOCKED", evidence.get("status"))
    check("protocol_status", protocol.get("status") == "POST_D1_A1_A3_STAGED_PROTOCOL_FROZEN", protocol.get("status"))
    check("a0_a3_status", status.get("status") == "POST_D1_A0_A3_PASS_B0_B1_C0_AUTHORIZED", status.get("status"))

    inventory = evidence.get("source_inventory", {})
    inventory_ok = True
    inventory_detail = {}
    for name, row in sorted(inventory.items()):
        path = ROOT / row["path"]
        actual = sha256_file(path) if path.is_file() else None
        inventory_detail[name] = {"expected": row["sha256"], "actual": actual}
        inventory_ok &= actual == row["sha256"]
    check("all_source_hashes_exact", inventory_ok and len(inventory) == 20, inventory_detail)

    facts = evidence.get("facts", {})
    check("s4_1296_exact", facts.get("s4_formal_branches") == "1296/1296", facts.get("s4_formal_branches"))
    check("c1_strongest_fixed_exact", facts.get("d0_strongest_fixed") == {"candidate_id": 1, "success_parents": 51, "parents": 54}, facts.get("d0_strongest_fixed"))
    check("d1_negative_exact", facts.get("d1_label_counts") == {"c6_harm_vs_c1": 7, "c6_rescue_over_c1": 3, "tie": 44}, facts.get("d1_label_counts"))
    check("old_risk_and_108_remain_false", facts.get("d1_old_risk_contract_authorized") is False and facts.get("d1_old_108_cohort_authorized") is False, [facts.get("d1_old_risk_contract_authorized"), facts.get("d1_old_108_cohort_authorized")])
    check("k8_to_k7_duplicate_preserved", facts.get("formal_k") == 8 and facts.get("historical_realized_k_eff") == 7 and facts.get("candidate_2_7_duplicate") is True, [facts.get("formal_k"), facts.get("historical_realized_k_eff"), facts.get("candidate_2_7_duplicate")])
    check("three_tasks_runtime_unvalidated", len(facts.get("registered_tasks", [])) == 3 and facts.get("task_runtime_compatibility_validated") is False, facts.get("registered_tasks"))
    check("idea_spark_three_failures_preserved", facts.get("idea_spark_abandoned_candidates") == 3, facts.get("idea_spark_abandoned_candidates"))

    methods = protocol.get("selector_methods", [])
    check("bounded_three_method_ladder", methods == ["S1_FROZEN_POLICY_INTERNAL_EVIDENCE", "S2_OUTCOME_BLIND_BOUNDED_DIAGNOSTIC_PROBE", "S3_OUTCOME_BLIND_GENERATOR_V2_OPPORTUNITY_REDESIGN"], methods)
    check("workload_caps_exact", protocol.get("workload_caps") == {"b2": 144, "b3": 1296, "s2_pilot": 144, "s3_pilot": 144, "e": 810, "f": 1620}, protocol.get("workload_caps"))
    check("next_stages_exact", status.get("next_stages") == ["B0_B1_RUNTIME_CONTRACT_AUDIT", "C0_SIGNAL_ACCESS_AUDIT"], status.get("next_stages"))
    check("generated_file_hashes_exact", status.get("evidence_file_sha256") == sha256_file(EVIDENCE) and status.get("protocol_file_sha256") == sha256_file(PROTOCOL), {"evidence": sha256_file(EVIDENCE), "protocol": sha256_file(PROTOCOL)})

    counters = evidence.get("counters", {})
    check("zero_execution_counters", all(counters.get(key) == 0 for key in ("simulator_reset", "env_step", "provider_request", "candidate_execution", "calibration", "locked", "automatic_retry")), counters)
    check("no_formal_execution_or_outcome", status.get("formal_execution_started") is False and status.get("scientific_outcome_generated") is False, {"formal": status.get("formal_execution_started"), "outcome": status.get("scientific_outcome_generated")})

    passed = all(row["pass"] for row in checks)
    report = {
        "schema_version": "c3g_post_d1_a0_a3_independent_validation_v1",
        "status": "POST_D1_A0_A3_INDEPENDENT_VALIDATION_PASS" if passed else "POST_D1_A0_A3_INDEPENDENT_VALIDATION_FAIL",
        "validator_imports_builder": False,
        "checks_passed": sum(row["pass"] for row in checks),
        "checks_total": len(checks),
        "checks": checks,
    }
    atomic_json(REPORT, report)
    print(report["status"])
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
