#!/usr/bin/env python3
"""Independent, no-simulator validator for the published B0 runtime evidence."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_post_d1_staged_research_v1/b0_position_runtime_preflight_v1"


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    report = json.loads((OUT / "B0_RUNTIME_PREFLIGHT_REPORT.json").read_text())
    t0 = json.loads((OUT / "B0_RUNTIME_T0.json").read_text())
    rows = report["rows"]
    static = json.loads((ROOT / "outputs/c3g_post_d1_staged_research_v1/b0_b1_static_identity_v1/B0_STATIC_TASK_IDENTITY_AUDIT.json").read_text())
    by_id = {row["task_id"]: row for row in static["outcome_blind_position_v2_reselection"]}
    checks = {
        "three_unique_tasks": len(rows) == len({row["task_id"] for row in rows}) == 3,
        "all_runtime_pass": all(row["status"] == "PASS" and row["runtime_gate_pass"] is True for row in rows),
        "identity_layers_exact": all(row["closure_exact"] and row["observation_exact"] and row["contact_exact"] for row in rows),
        "observation_contract": all(row["observation_required_keys_pass"] and row["observation_all_finite"] for row in rows),
        "passive_action_acceptance": all(row["controller_passive_action_accepted"] for row in rows),
        "asset_hashes_recomputed": all(digest(Path(by_id[row["task_id"]]["bddl_path"])) == by_id[row["task_id"]]["bddl_sha256"] and digest(Path(by_id[row["task_id"]]["init_path"])) == by_id[row["task_id"]]["init_sha256"] for row in rows),
        "bounded_execution": sum(row["simulator_reset"] for row in rows) == 3 and sum(row["env_step"] for row in rows) == 33,
        "zero_provider_candidate_outcome": all(row["provider_request"] == row["candidate_execution"] == row["outcome_read"] == 0 for row in rows),
        "t0_passive_exact": t0["passive_action"] == [0, 0, 0, 0, 0, 0, -1] and t0["automatic_retry"] is False,
        "b2_not_started": report["b2_authorized_to_start"] is False,
    }
    passed = all(checks.values())
    value = {
        "schema_version": "c3g_post_d1_b0_position_runtime_independent_validation_v1",
        "status": "B0_POSITION_V2_RUNTIME_INDEPENDENT_VALIDATION_PASS" if passed else "B0_POSITION_V2_RUNTIME_INDEPENDENT_VALIDATION_FAIL",
        "checks": checks,
        "passed": sum(checks.values()),
        "total": len(checks),
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
    }
    target = OUT / "B0_RUNTIME_INDEPENDENT_VALIDATION.json"
    temporary = target.with_suffix(".tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(target)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
