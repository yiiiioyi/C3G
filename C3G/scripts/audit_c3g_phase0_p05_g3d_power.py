#!/usr/bin/env python3
"""Zero-execution P0-5 exact-power/reachability audit for the old G3-D pilot."""

from __future__ import annotations

import hashlib
import json
import math
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_phase0_followup_v1/P0_5_G3D_POWER_AUDIT.json"


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def one_sided_mcnemar_p(beneficial: int, harmful: int) -> float:
    """Exact binomial p for a beneficial direction conditional on discordance."""
    n = beneficial + harmful
    return sum(math.comb(n, k) for k in range(beneficial, n + 1)) / (2 ** n) if n else 1.0


def atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as h:
        json.dump(value, h, ensure_ascii=False, indent=2, sort_keys=True)
        h.write("\n")
        temporary = Path(h.name)
    temporary.replace(path)


def main() -> int:
    task_level = {"parents": 2, "all_beneficial_discordant": 2, "minimum_one_sided_p": one_sided_mcnemar_p(2, 0)}
    pooled = {"parents": 6, "all_beneficial_discordant": 6, "minimum_one_sided_p": one_sided_mcnemar_p(6, 0)}
    report = {
        "schema_version": "c3g_phase0_p05_g3d_power_v1",
        "status": "P0_5_G3D_UNDERPOWERED_FOR_TASK_LEVEL_INFERENCE_INSTRUMENTATION_ONLY",
        "read_only": True,
        "outcome_blind": True,
        "simulator_started": False,
        "provider_requests": 0,
        "candidate_executions": 0,
        "target_outcome_reads": 0,
        "automatic_retry": False,
        "original_design": {"tasks": 3, "parents_per_task": 2, "arms": 8, "repeats": 3, "coordinates": 144, "independent_unit": "parent", "repeats_are_independent_units": False},
        "exact_mcnemar_reachability": {"task_level": task_level, "pooled_three_tasks": pooled, "alpha_family": 0.05, "holm_family": ["H-A", "H-B", "S-4"]},
        "frozen_detection_threshold": {"net_discordant_parents": 6, "basis": "task package statistical convention"},
        "decision": {
            "task_level_significance_possible": False,
            "reason": "With only two independent parents per task, even two beneficial discordant parents yield one-sided exact p=0.25.",
            "pooled_significance_requires": "all six pooled parents beneficial-discordant (one-sided exact p=1/64) before multiplicity adjustment",
            "g3d_role": "INSTRUMENTATION_ONLY_NOT_A_SCIENCE_GO_NO_GO",
            "new_science_execution_authorized": False,
        },
    }
    report["report_sha256"] = digest(report)
    atomic(OUT, report)
    print(json.dumps({"status": report["status"], "task_min_p": task_level["minimum_one_sided_p"], "pooled_min_p": pooled["minimum_one_sided_p"]}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
