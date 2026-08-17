#!/usr/bin/env python3
"""P0-6 read-only trajectory-divergence input audit."""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
F5_ROWS = ROOT / "outputs/f5_task5_generator_family_evaluation/oc_geometry_only_branch_rows.jsonl"
F5_STEP_ROOT = ROOT / "outputs/f5_task5_generator_family_evaluation/branches"
B2_INV = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1/B2_FROZEN_PARENT_INVENTORY.jsonl"
OUT = ROOT / "outputs/c3g_phase0_followup_v1/P0_6_TRAJECTORY_DIVERGENCE_AVAILABILITY_AUDIT.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as h:
        json.dump(value, h, ensure_ascii=False, indent=2, sort_keys=True)
        h.write("\n")
        temp = Path(h.name)
    temp.replace(path)


def main() -> int:
    f5_rows = [json.loads(line) for line in F5_ROWS.read_text().splitlines() if line.strip()]
    b2_rows = [json.loads(line) for line in B2_INV.read_text().splitlines() if line.strip()]
    f5_success = sum(bool(row.get("terminal_success")) for row in f5_rows)
    f5_step_files = list(F5_STEP_ROOT.glob("**/step_rows.jsonl"))
    f5_step_keys = set()
    for path in f5_step_files[: min(len(f5_step_files), 8)]:
        for line in path.open():
            if line.strip():
                f5_step_keys.update(json.loads(line).keys())
    b2_passive = [item.get("passive_repeats", []) for item in b2_rows]
    b2_has_timeseries = any("trajectory" in key or "timeseries" in key for item in b2_rows for key in item)
    b2_hash_only_trajectory = all(all("trajectory_sha256" in repeat and "trajectory" not in repeat for repeat in repeats) for repeats in b2_passive)
    report = {
        "schema_version": "c3g_phase0_p06_trajectory_divergence_availability_v1",
        "status": "P0_6_TRAJECTORY_CONTRACT_INCOMPLETE_FAIL_CLOSED",
        "read_only": True,
        "outcome_blind": False,
        "simulator_started": False,
        "provider_requests": 0,
        "candidate_executions": 0,
        "new_target_rollouts": 0,
        "automatic_retry": False,
        "inputs": {
            "f5_rows": {"path": str(F5_ROWS.relative_to(ROOT)), "rows": len(f5_rows), "success_rows": f5_success, "step_files": len(f5_step_files), "sample_step_fields": sorted(f5_step_keys), "has_state_vector_timeseries": False, "has_post_step_hashes": "post_step_observation_hash" in f5_step_keys},
            "b2_inventory": {"path": str(B2_INV.relative_to(ROOT)), "parents": len(b2_rows), "passive_repeat_count": sum(len(x) for x in b2_passive), "has_state_vector_timeseries": b2_has_timeseries, "trajectory_hash_only": b2_hash_only_trajectory},
        },
        "analysis": {
            "handoff_to_source_success_min_distance": "NOT_RUN",
            "success_vs_failure_distribution_test": "NOT_RUN",
            "reason": "F5 stores per-step action/evidence and observation hashes but no comparable state vectors; B2 stores only trajectory_sha256 for passive repeats. A source-success trajectory coordinate contract and B2 timeseries export are missing.",
            "basin_escape_claim": "UNRESOLVED",
        },
        "decision": "Do not claim trajectory convergence or basin escape and do not use P0-6 to support the paper until a versioned trajectory schema is frozen.",
        "source_hashes": {"f5_rows": sha(F5_ROWS), "b2_inventory": sha(B2_INV)},
    }
    report["report_sha256"] = digest(report)
    atomic(OUT, report)
    print(json.dumps({"status": report["status"], "f5_rows": len(f5_rows), "b2_parents": len(b2_rows)}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
