#!/usr/bin/env python3
"""Independent validator for the Post-D1 B0/B1 static audit."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/b0_b1_static_identity_v1"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    report = json.loads((OUT / "B0_STATIC_TASK_IDENTITY_AUDIT.json").read_text())
    contract = json.loads((OUT / "B1_STATIC_EXECUTABLE_CONTRACT_AUDIT.json").read_text())
    replacements = report["outcome_blind_position_v2_reselection"]
    checks = {
        "original_three_rejected": report["original_identity_pass_count"] == 0 and report["original_identity_total"] == 3,
        "authorized_suites_exact": report["frozen_authorized_suites"] == ["libero_goal_swap", "libero_spatial_swap"],
        "replacement_count": len(replacements) == 3,
        "replacement_assets_exact": all(Path(row["bddl_path"]).is_file() and digest(Path(row["bddl_path"])) == row["bddl_sha256"] and Path(row["init_path"]).is_file() and digest(Path(row["init_path"])) == row["init_sha256"] for row in replacements),
        "replacement_outcome_blind": all(row["selection_uses_candidate_outcome"] is False for row in replacements),
        "runtime_not_claimed": all(row["runtime_validated"] is False for row in replacements),
        "b2_not_started": report["b2_authorized_to_start"] is False,
        "zero_execution": all(report[key] == 0 for key in ("candidate_outcome_read", "simulator_reset", "env_step", "provider_request", "candidate_execution")),
        "contract_runtime_not_claimed": contract["runtime_witnesses_observed"] == 0,
        "no_retry": report["automatic_retry"] is False and contract["automatic_retry"] is False,
    }
    passed = all(checks.values())
    validation = {
        "schema_version": "c3g_post_d1_b0_b1_static_independent_validation_v1",
        "status": "B0_B1_STATIC_INDEPENDENT_VALIDATION_PASS" if passed else "B0_B1_STATIC_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
    }
    target = OUT / "B0_B1_STATIC_INDEPENDENT_VALIDATION.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n")
    temporary.replace(target)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
