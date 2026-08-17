#!/usr/bin/env python3
"""Freeze the pre-OFG authority state without starting a simulator or provider."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_ofg_r1_v1/t0_authority_lock"
LOCK = OUT / "OFG_T0_AUTHORITY_LOCK.json"
LOCK_MD = OUT / "OFG_T0_AUTHORITY_LOCK.md"

ARTIFACTS = {
    "progress_before_t0": "C3G_PROGRESS.md",
    "frozen_policy_identity": "configs/external_policy_identity.json",
    "frozen_k8_source": "c3g/candidates/eqcrg_v2.py",
    "b2_branch_engine": "scripts/run_c3g_post_d1_b2_eqcrg_formal_144.py",
    "s4_completion": "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_r6r2_s4_s6_formal_execution_v1/s4_formal_execution/P1_S4_FORMAL_COMPLETION.json",
    "s4_completion_validation": "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_r6r2_s4_s6_formal_execution_v1/P1_S4_COMPLETION_INDEPENDENT_VALIDATION.json",
    "c1_baseline_audit": "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_q2_d0_d1_baseline_separability_v1/Q2_D0_FULL_BASELINE_AUDIT.json",
    "c1_baseline_validation": "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_q2_d0_d1_baseline_separability_v1/Q2_D0_INDEPENDENT_VALIDATION.json",
    "b2_completion": "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1/recovery_v2/B2_FORMAL_COMPLETION.json",
    "b2_completion_validation": "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1/recovery_v2/B2_FORMAL_COMPLETION_INDEPENDENT_VALIDATION.json",
    "b2_metrics": "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1/recovery_v2/B2_FROZEN_METRICS.json",
    "b2_metrics_validation": "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1/recovery_v2/B2_METRICS_AND_ROUTE_INDEPENDENT_VALIDATION.json",
    "b3_parent_report": "outputs/c3g_post_d1_staged_research_v1/b3_narrowed_confirmatory_v1/parent_gate_recovery_v2/B3_PARENT_GATE_REPORT.json",
    "b3_parent_validation": "outputs/c3g_post_d1_staged_research_v1/b3_narrowed_confirmatory_v1/parent_gate_recovery_v2/B3_PARENT_GATE_INDEPENDENT_VALIDATION.json",
    "selector_diagnostic": "outputs/c3g_post_d1_staged_research_v1/c1_policy_contract_consensus_recovery_v2/C1_POLICY_CONTRACT_SELECTOR_DIAGNOSTIC.json",
    "selector_diagnostic_validation": "outputs/c3g_post_d1_staged_research_v1/c1_policy_contract_consensus_recovery_v2/C1_POLICY_CONTRACT_DIAGNOSTIC_INDEPENDENT_VALIDATION.json",
    "oeta_failed_pair_report": "outputs/c3g_post_d1_staged_research_v1/oeta_observation_equivalent_twins_v1/pair_materialization_v1/OETA_PAIR_MATERIALIZATION_REPORT.json",
    "oeta_recovery_v2_protocol": "outputs/c3g_post_d1_staged_research_v1/oeta_observation_equivalent_twins_v1/OETA_PAIR_GATE_RECOVERY_V2_PROTOCOL.json",
    "oeta_recovery_v2_static_validation": "outputs/c3g_post_d1_staged_research_v1/oeta_observation_equivalent_twins_v1/OETA_PAIR_GATE_RECOVERY_V2_STATIC_INDEPENDENT_VALIDATION.json",
}

FORBIDDEN_PROCESS_FRAGMENTS = (
    "materialize_c3g_post_d1_b3_parents.py",
    "run_c3g_post_d1_b3_formal_1296.py",
    "supervise_c3g_post_d1_b3",
    "materialize_c3g_post_d1_oeta_twins.py",
    "materialize_c3g_post_d1_oeta_twins_recovery_v2.py",
    "run_c3g_post_d1_oeta_formal_1008.py",
    "run_c3g_post_d1_oeta_formal_1008_recovery_v2.py",
    "run_c3g_ofg",
    "supervise_c3g_ofg",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def atomic_text(path: Path, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        handle.write(value)
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_json(path: Path, value: object) -> None:
    atomic_text(path, json.dumps(value, indent=2, sort_keys=True) + "\n")


def load(relative: str) -> dict:
    return json.loads((ROOT / relative).read_text())


def relevant_processes() -> list[dict[str, object]]:
    result = subprocess.run(
        ["ps", "-eo", "pid=,ppid=,etime=,stat=,args="],
        text=True,
        capture_output=True,
        check=True,
    )
    current = os.getpid()
    parent = os.getppid()
    rows = []
    for line in result.stdout.splitlines():
        fields = line.strip().split(None, 4)
        if len(fields) != 5:
            continue
        pid, ppid, elapsed, stat, args = fields
        if int(pid) in {current, parent}:
            continue
        if any(fragment in args for fragment in FORBIDDEN_PROCESS_FRAGMENTS):
            rows.append(
                {
                    "pid": int(pid),
                    "ppid": int(ppid),
                    "elapsed": elapsed,
                    "stat": stat,
                    "args": args,
                }
            )
    return rows


def main() -> int:
    if OUT.exists():
        raise SystemExit("OFG_T0_OUTPUT_NOT_FRESH")
    missing = [relative for relative in ARTIFACTS.values() if not (ROOT / relative).is_file()]
    if missing:
        raise SystemExit(f"OFG_T0_REQUIRED_ARTIFACT_MISSING:{missing}")

    s4 = load(ARTIFACTS["s4_completion"])
    s4_validation = load(ARTIFACTS["s4_completion_validation"])
    d0 = load(ARTIFACTS["c1_baseline_audit"])
    b2 = load(ARTIFACTS["b2_completion"])
    b2_validation = load(ARTIFACTS["b2_completion_validation"])
    b2_metrics = load(ARTIFACTS["b2_metrics"])
    b3 = load(ARTIFACTS["b3_parent_report"])
    b3_validation = load(ARTIFACTS["b3_parent_validation"])
    selector = load(ARTIFACTS["selector_diagnostic"])
    oeta = load(ARTIFACTS["oeta_failed_pair_report"])
    oeta_recovery = load(ARTIFACTS["oeta_recovery_v2_static_validation"])
    processes = relevant_processes()

    checks = {
        "s4_complete_1296": s4.get("branches") == 1296
        and s4_validation.get("status") == "P1_S4_1296_COMPLETION_INDEPENDENT_VALIDATION_PASS",
        "c1_strongest_51_of_54": d0.get("status")
        == "D0_FULL_BASELINE_AUDIT_COMPLETE_C1_STRONGEST_FIXED_C1_C6_ORACLE_PAIR_EXPLORATORY",
        "selector_claim_not_supported": selector.get("status")
        == "POLICY_INTERNAL_SIGNAL_NOT_SUFFICIENT_FOR_C1_C6_SELECTION",
        "b2_complete_144": b2.get("completed") == 144
        and b2_validation.get("status") == "B2_FORMAL_144_INDEPENDENT_COMPLETION_VALIDATION_PASS",
        "b2_oracle_4_of_6": b2_metrics.get("oracle_at_8_success_parents") == 4
        and b2_metrics.get("strongest_fixed_success_parents") == 4,
        "b3_blocked_52_of_54": b3.get("passed") == 52
        and b3.get("total") == 54
        and b3_validation.get("status") == "B3_PARENT_GATE_INDEPENDENT_VALIDATION_FAIL_FORMAL_BLOCKED",
        "b3_formal_not_started": b3.get("formal_execution_started") is False,
        "oeta_failed_scene_preserved": oeta.get("status")
        == "OETA_PAIR_GATE_FAIL_FORMAL_EXECUTION_BLOCKED"
        and oeta.get("total") == 21,
        "oeta_recovery_static_pass_unexecuted": oeta_recovery.get("status")
        == "OETA_RECOVERY_V2_STATIC_INDEPENDENT_VALIDATION_PASS_PAIR_EXECUTION_AWAITING_CONFIRMATION",
        "no_forbidden_runner_live": not processes,
    }
    status = "OFG_T0_AUTHORITY_LOCK_PASS_T1_AUTHORIZED" if all(checks.values()) else "OFG_T0_AUTHORITY_LOCK_FAIL_CLOSED"
    artifact_rows = {
        name: {"path": relative, "sha256": sha256_file(ROOT / relative)}
        for name, relative in ARTIFACTS.items()
    }
    value = {
        "schema_version": "c3g_ofg_r1_t0_authority_lock_v1",
        "task_id": "C3G-OFG-R1-T0",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "checks": checks,
        "artifacts": artifact_rows,
        "live_forbidden_processes": processes,
        "state": {
            "b3": "PAUSED_SECONDARY_AUDIT_NO_FORMAL_EXECUTION",
            "b3_parent_gate": "52_OF_54_FAIL_CLOSED",
            "b3_formal": "0_OF_1296",
            "oeta_formal": "FROZEN_PENDING_OPPORTUNITY_GATE_0_OF_1008",
            "oeta_pair_recovery_v2": "STATIC_PASS_UNEXECUTED",
            "ofg": "T0_LOCKED_T1_PENDING" if all(checks.values()) else "T0_BLOCKED",
        },
        "counter_snapshot": {
            "simulator_resets": 0,
            "env_steps": 0,
            "provider_requests": 0,
            "candidate_executions": 0,
            "outcome_reads": 0,
            "formal_branches": 0,
            "automatic_retry": False,
        },
        "estimand_clarification": {
            "ofg_primary_estimand": "recovery opportunity in a preregistered eligible case-control parent cohort",
            "natural_task_success_rate_estimand": False,
            "reason": "six Base failures plus two Base successes are fixed by design, so Base success is 25 percent by construction",
            "gate_unchanged": "at least 3 of 4 tasks with Oracle-minus-Base >= 20 percentage points",
        },
        "t1_authorized": all(checks.values()),
        "b3_formal_authorized": False,
        "oeta_formal_authorized": False,
    }
    value["lock_payload_sha256"] = hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    atomic_json(LOCK, value)
    atomic_text(
        LOCK_MD,
        "# OFG-R1 T0 Authority Lock\n\n"
        f"- Status: `{status}`\n"
        f"- Progress SHA256 before T0: `{artifact_rows['progress_before_t0']['sha256']}`\n"
        "- B3: `PAUSED_SECONDARY_AUDIT_NO_FORMAL_EXECUTION`, formal `0/1296`.\n"
        "- OETA formal: `FROZEN_PENDING_OPPORTUNITY_GATE`, formal `0/1008`.\n"
        f"- Forbidden OFG/B3/OETA runners live: `{len(processes)}`.\n"
        "- OFG estimand: opportunity in the preregistered eligible case-control parent cohort; not natural-distribution task success uplift.\n"
        "- This lock performed 0 simulator resets, 0 env.steps, 0 provider requests, 0 Candidate executions and 0 outcome reads.\n",
    )
    print(json.dumps({"status": status, "checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
