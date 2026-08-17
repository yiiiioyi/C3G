#!/usr/bin/env python3
"""Independent static validator for the OETA decision lock.

This validator does not import an OETA builder and never starts the simulator.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "outputs/c3g_post_d1_staged_research_v1/oeta_observation_equivalent_twins_v1/OETA_STATIC_FEASIBILITY_AND_DECISION_LOCK.json"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    data = json.loads(REPORT.read_text(encoding="utf-8"))
    checks: list[tuple[str, bool]] = []

    checks.append(("status", data["status"] == "OETA_STATIC_FEASIBILITY_PASS_EXECUTION_NOT_AUTHORIZED"))
    checks.append(("authorization", data["authorization"] == "NOT_AUTHORIZED"))
    checks.append(("zero_execution", all(value == 0 for value in data["execution_counters"].values())))
    work = data["workload"]
    checks.append(("experimental_workload", work["experimental_branches"] == 18 * 2 * 8 * 3 == 864))
    checks.append(("control_workload", work["control_branches"] == 3 * 2 * 8 * 3 == 144))
    checks.append(("total_workload", work["total_formal_branches"] == 1008))

    for language in ("zh", "en"):
        card = ROOT / data["idea_card"][f"{language}_path"]
        checks.append((f"idea_{language}_hash", sha256(card) == data["idea_card"][f"{language}_sha256"]))

    for index, item in enumerate(data["asset_audit"]):
        asset = (ROOT / item["asset_path"]).resolve()
        root = ET.parse(asset).getroot()
        geoms = list(root.iter("geom"))
        collision = [g for g in geoms if not (g.get("contype") == "0" and g.get("conaffinity") == "0")]
        visual = [g for g in geoms if g.get("contype") == "0" and g.get("conaffinity") == "0"]
        frictions = {tuple(float(x) for x in g.get("friction", "").split()) for g in collision}
        checks.extend(
            [
                (f"asset_{index}_hash", sha256(asset) == item["asset_sha256"]),
                (f"asset_{index}_all_geoms", len(geoms) == item["all_geom_count"]),
                (f"asset_{index}_collision_geoms", len(collision) == item["collision_geom_count"]),
                (f"asset_{index}_visual_geoms", len(visual) == item["visual_only_geom_count"]),
                (f"asset_{index}_friction", frictions == {tuple(item["collision_friction_triplet"])}),
            ]
        )

    zero_mass_3 = ((18 - 3) / 18) ** 18
    zero_mass_4 = ((18 - 4) / 18) ** 18
    locked = data["statistics"]["bootstrap_zero_mass_check"]
    checks.append(("bootstrap_three", abs(zero_mass_3 - locked["three_positive_pairs"]) < 5e-9))
    checks.append(("bootstrap_four", abs(zero_mass_4 - locked["four_positive_pairs"]) < 5e-9))
    checks.append(("four_pair_threshold", zero_mass_3 > 0.025 and zero_mass_4 < 0.025))
    checks.append(("bootstrap_lock", data["statistics"]["bootstrap"] == {
        "kind": "pair-level nonparametric percentile bootstrap",
        "sidedness": "one-sided lower 95 percent bound",
        "resamples": 100000,
        "seed": 20260806,
        "missing_or_unstable_cells": "fail closed; no imputation",
    }))

    failed = [name for name, passed in checks if not passed]
    result = {
        "validator": "validate_c3g_post_d1_oeta_static_feasibility.py",
        "checks_total": len(checks),
        "checks_passed": len(checks) - len(failed),
        "failed": failed,
        "status": "PASS" if not failed else "FAIL",
        "simulator_reset": 0,
        "env_step": 0,
        "provider_request": 0,
        "candidate_execution": 0,
        "outcome_read": 0,
    }
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
