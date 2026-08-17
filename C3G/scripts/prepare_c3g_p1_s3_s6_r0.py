#!/usr/bin/env python3
"""Lock the authoritative evidence and zero-execution boundary for P1-S3-S6-R0."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
S = P1 / "p1_s3_s6_execution_v1"
OUT = P1 / "p1_s3_s6_r0_exact_closure_recovery_v1"
REPORT = OUT / "P1_S3_S6_R0_T0_EVIDENCE_LOCK.json"
AUTH_TEXT = (
    Path.home()
    / ".codex/attachments/21d39d56-33ec-413f-8897-6c385f87f5df/pasted-text.txt"
)


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def atomic_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def tree_inventory(path: Path) -> dict:
    directories = sorted(
        str(item.relative_to(ROOT)) for item in path.rglob("*") if item.is_dir()
    )
    files = [
        {
            "path": str(item.relative_to(ROOT)),
            "bytes": item.stat().st_size,
            "sha256": sha256_file(item),
        }
        for item in sorted(path.rglob("*"))
        if item.is_file()
    ]
    return {
        "root": str(path.relative_to(ROOT)),
        "directories": directories,
        "files": files,
        "directory_count": len(directories),
        "file_count": len(files),
        "byte_count": sum(item["bytes"] for item in files),
        "inventory_sha256": sha256_json(
            {"directories": directories, "files": files}
        ),
    }


def main() -> int:
    if REPORT.exists():
        raise SystemExit("P1_S3_S6_R0_T0_NOT_FRESH")
    sources = {
        "authorization_text": AUTH_TEXT,
        "current_blocked_status": S / "P1_S3_S6_CURRENT_BLOCKED_STATUS.json",
        "s3_inventory": S / "P1_S3_FROZEN_PARENT_INVENTORY.jsonl",
        "s3_materialization": S / "P1_S3_PARENT_MATERIALIZATION_REPORT.json",
        "s3_validation": S / "P1_S3_PARENT_INDEPENDENT_VALIDATION.json",
        "s4_protocol": P1
        / "p1_s2_structured_selector_protocol_v1"
        / "P1_S2_FORMAL_COMPARISON_AND_STATISTICS_PROTOCOL.json",
        "s4_execution_order": S / "P1_S4_FORMAL_EXECUTION_ORDER.jsonl",
        "s4_runner": ROOT / "scripts/run_c3g_p1_s4_formal_1296.py",
        "s4_supervisor": ROOT / "scripts/supervise_c3g_p1_s4_formal_1296.py",
        "s4_t0": S / "P1_S4_FORMAL_EXECUTION_T0.json",
        "s4_t0_validation": S / "P1_S4_FORMAL_T0_INDEPENDENT_VALIDATION.json",
        "s4_shape_failure": S / "P1_S4_INFRASTRUCTURE_FAILURE_LOCK.json",
        "s4_closure_failure": S
        / "P1_S4_RUNTIME_CACHE_REPAIR_P1S3P046_FAILURE_LOCK.json",
        "s4_stdout": S / "P1_S4_SUPERVISOR.stdout.log",
        "s4_stderr": S / "P1_S4_SUPERVISOR.stderr.log",
        "runtime_contract": P1
        / "p1_t5_r5_runtime_recovery_v1"
        / "P1_T5_R5_FORMAL_LAUNCH_RUNTIME_CONTRACT.json",
        "runtime_identity": P1
        / "p1_t5_r5_runtime_recovery_v1"
        / "P1_T5_R5_RUNTIME_IDENTITY_DIAGNOSIS.json",
        "service_identity": ROOT / "configs/external_policy_identity.json",
        "exact_vector_contract": P1
        / "P1_T5_R0_EXACT_PERTURBATION_VECTOR_CONTRACT.json",
        "generator_v1": ROOT
        / "protocols/F4_TASK5_GENERATOR_GO_NO_GO_PROTOCOL.json",
        "selector_v1": P1
        / "p1_s2_structured_selector_protocol_v1"
        / "P1_S2_STRUCTURED_SELECTOR_V1.json",
        "metrics_protocol": P1
        / "p1_s2_structured_selector_protocol_v1"
        / "P1_S2_FORMAL_COMPARISON_AND_STATISTICS_PROTOCOL.json",
        "r6_metrics": P1 / "P1_T5_R6_FROZEN_METRICS.json",
        "r6_route": P1 / "P1_T5_R6_FROZEN_SCIENTIFIC_ROUTE.json",
        "r6_post_publication": P1 / "P1_T5_R6_POST_PUBLICATION_AUDIT.json",
    }
    missing = [name for name, path in sources.items() if not path.is_file()]
    if missing:
        raise SystemExit(f"P1_S3_S6_R0_T0_MISSING:{missing}")
    blocked = load(sources["current_blocked_status"])
    inventory = [
        json.loads(line)
        for line in sources["s3_inventory"].read_text().splitlines()
        if line
    ]
    formal_files = [
        item
        for item in (S / "s4_formal_execution").rglob("*")
        if item.is_file()
    ]
    checks = {
        "blocked_status_exact": blocked["status"]
        == (
            "P1_S3_S6_BLOCKED_EXACT_CLOSURE_IDENTITY_"
            "AWAITING_EXPLICIT_RECOVERY_AUTHORIZATION"
        ),
        "s3_inventory_54": len(inventory) == 54,
        "s3_all_validated": load(sources["s3_validation"])["status"]
        == "P1_S3_54_OF_54_PARENT_VALIDATION_PASS",
        "formal_complete_zero": len(formal_files) == 0
        and blocked["s4"]["formal_complete_branches"] == 0,
        "failure_parent_exact": blocked["failure_coordinate"] == "P1S3P-046",
        "latest_recovery_zero_scientific_execution": all(
            blocked["execution_counters_for_latest_recovery"][key] == 0
            for key in (
                "env_steps",
                "provider_requests",
                "candidate_executions",
                "candidate_outcome_reads",
            )
        ),
        "automatic_retry_zero": blocked["automatic_retry"] is False,
        "s5_s6_not_run": blocked["s5"] == "NOT_RUN"
        and blocked["s6"] == "NOT_RUN",
    }
    failed_scene = tree_inventory(S / "s4_formal_execution")
    s3_tree = tree_inventory(S / "s3_parent_materialization")
    report = {
        "schema_version": "c3g_p1_s3_s6_r0_t0_evidence_lock_v1",
        "status": (
            "P1_S3_S6_R0_T0_EVIDENCE_LOCK_PASS"
            if all(checks.values())
            else "P1_S3_S6_R0_T0_EVIDENCE_LOCK_BLOCKED"
        ),
        "checks": checks,
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "formal_branches_completed": 0,
        "formal_branches_target": 1296,
        "failed_parent": "P1S3P-046",
        "candidate_execution": 0,
        "provider_inference": 0,
        "outcome_reads": 0,
        "automatic_retry": False,
        "failure_scene_preservation": failed_scene,
        "s3_parent_evidence_tree": s3_tree,
        "source_sha256": {
            name: sha256_file(path) for name, path in sorted(sources.items())
        },
        "source_paths": {
            name: str(path.relative_to(ROOT))
            if path.is_relative_to(ROOT)
            else str(path)
            for name, path in sorted(sources.items())
        },
        "runner_sha256": sha256_file(Path(__file__)),
    }
    report["report_sha256"] = sha256_json(report)
    atomic_json(REPORT, report)
    print(report["status"])
    if not all(checks.values()):
        raise SystemExit(2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
