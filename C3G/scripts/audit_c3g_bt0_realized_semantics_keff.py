#!/usr/bin/env python3
"""BT0-S3 read-only realized semantics and tolerance-aware K_eff lock."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
Q1 = ROOT / "outputs/c3g_post_d1_staged_research_v1/q1_tolerance_diversity_v1/Q1_TOLERANCE_DIVERSITY_REPORT.json"
Q1V = ROOT / "outputs/c3g_post_d1_staged_research_v1/q1_tolerance_diversity_v1/Q1_TOLERANCE_DIVERSITY_INDEPENDENT_VALIDATION.json"
F4 = ROOT / "c3g/experiments/f4_task5_generator.py"
OUT = ROOT / "outputs/c3g_bt0_evidence_lock/BT0_REALIZED_SEMANTICS_AND_KEFF.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    report = json.loads(Q1.read_text())
    validation = json.loads(Q1V.read_text())
    source = F4.read_text()
    artifact = {
        "schema_version": "c3g_bt0_realized_semantics_keff_v1",
        "task_id": "C3G-BT0-S3-REALIZED-SEMANTICS-KEFF-20260807-01",
        "status": "PASS_CORRECTED_TOLERANCE_AWARE_REPORT",
        "source_report": str(Q1.relative_to(ROOT)),
        "source_report_sha256": sha256_file(Q1),
        "source_validation": str(Q1V.relative_to(ROOT)),
        "source_validation_sha256": sha256_file(Q1V),
        "source_f4_sha256": sha256_file(F4),
        "q1_status": report["status"],
        "q1_validation_status": validation["status"],
        "primary_tolerance": report["primary_tolerance"],
        "tolerance_aware_k_eff_by_task": report["primary_k_eff_by_task"],
        "exact_hash_k_by_task": {task: values["exact"]["K_eff"] for task, values in report["by_task_tolerance"].items()},
        "realized_semantics": {
            "executed_controller_consumer": "c3g.experiments.f4_task5_generator:_controller_action",
            "observed_action_semantics": ["bounded_cartesian_pose_offset", "wrist_yaw_offset", "fixed_duration_prefix", "handoff_to_frozen_pi05"],
            "unconsumed_or_unverified_labels_not_claimed_as_executed": ["preclose", "extra_hold", "lift_scale"],
            "skill_completed_claim": "not inferred from K_eff audit",
        },
        "limitations_preserved": report["limitations"],
        "outcome_fields_read": 0,
        "simulator_started": 0,
        "provider_requests": 0,
        "candidate_executions": 0,
        "automatic_retry": False,
        "main_text_rule": "Report tolerance-aware K_eff=3/5/3; exact-hash K=7 is appendix-only contrast.",
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")
    artifact["artifact_sha256"] = sha256_file(OUT)
    OUT.write_text(json.dumps(artifact, indent=2, sort_keys=True) + "\n")
    print(json.dumps({"path": str(OUT), "sha256": artifact["artifact_sha256"], "keff": artifact["tolerance_aware_k_eff_by_task"]}, indent=2))


if __name__ == "__main__":
    main()
