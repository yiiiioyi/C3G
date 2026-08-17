#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


BLOCKED = "PIPELINE_BLOCKED_INSUFFICIENT_FAILURE_EVIDENCE"


def load_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-root", type=Path, default=Path.cwd())
    args = parser.parse_args()
    root = args.repo_root.resolve()
    protocol = load_json(root / "F2_T5_FAILURE_RECOVERABILITY_PROTOCOL.json")
    report = load_json(root / "F2_T5_FAILURE_RECOVERABILITY_REPORT.json")
    output = root / str(protocol["outputs"]["output_dir"])
    failures = load_json(output / "failure_episode_rows.json")
    stage_rows = [
        json.loads(line)
        for line in (output / "stage_evidence_rows.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip()
    ]
    route = load_json(output / "route_decision.json")
    checks = {
        "protocol_hash_exact": report["protocol_sha256"]
        == sha256_file(root / "F2_T5_FAILURE_RECOVERABILITY_PROTOCOL.json"),
        "route_is_insufficient_evidence_block": report["status"] == BLOCKED
        and route["status"] == BLOCKED,
        "selected_task_exact": report["selected_task"]["suite"]
        == "libero_spatial_swap"
        and int(report["selected_task"]["task_id"]) == 5,
        "six_episode_rows": len(stage_rows) == 6,
        "two_success_four_failure": sum(
            bool(row["terminal_success"]) for row in stage_rows
        )
        == 2
        and sum(not bool(row["terminal_success"]) for row in stage_rows) == 4,
        "all_failures_time_limit": len(failures) == 4
        and all(row["terminal_reason"] == "TIME_LIMIT" for row in failures),
        "no_guessed_failure_labels": all(
            row["primary_failure_type"] is None
            and row["action_recoverable"] is None
            and row["label_status"] == "INSUFFICIENT_EVIDENCE"
            for row in failures
        ),
        "all_failures_evidence_incomplete": all(
            not row["evidence_complete"]
            for row in stage_rows
            if not bool(row["terminal_success"])
        ),
        "recoverability_not_computed": report["evidence_audit"][
            "recoverable_count"
        ]
        is None
        and report["evidence_audit"]["recoverable_proportion"] is None,
        "all_72_bundle_hashes_locked": report["authority_lock"][
            "episode_bundle_count"
        ]
        == 72
        and len(report["authority_lock"]["episode_bundles"]) == 72,
        "no_prohibited_execution": all(
            value in (False, 0)
            for value in report["execution_boundaries"].values()
        ),
        "f2_t6_not_authorized": report["continue_gate"]["f2_t6_authorized"]
        is False
        and route["f2_t6_candidate_truth_audit_authorized"] is False,
        "infrastructure_failures_zero": report["continue_gate"][
            "required_infrastructure_failure_count"
        ]
        == 0,
    }
    if not all(checks.values()):
        failed = [key for key, value in checks.items() if not value]
        raise SystemExit(f"independent validation failed: {failed}")
    validation = {
        "schema_version": "c3g_f2_t5_independent_validation_v1",
        "material_passport": {
            "origin_skill": "experiment-agent",
            "origin_mode": "validate",
            "origin_date": datetime.now(timezone.utc).isoformat(),
            "verification_status": "VERIFIED",
            "version_label": "f2_t5_independent_validation_v1",
        },
        "status": "F2_T5_INDEPENDENT_VALIDATION_PASS",
        "validated_route": BLOCKED,
        "checks": checks,
        "report_sha256": sha256_file(
            root / "F2_T5_FAILURE_RECOVERABILITY_REPORT.json"
        ),
        "failure_rows_sha256": sha256_file(output / "failure_episode_rows.json"),
        "stage_rows_sha256": sha256_file(output / "stage_evidence_rows.jsonl"),
        "route_sha256": sha256_file(output / "route_decision.json"),
    }
    path = output / str(protocol["outputs"]["independent_validation"])
    path.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n")
    print(json.dumps(validation, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
