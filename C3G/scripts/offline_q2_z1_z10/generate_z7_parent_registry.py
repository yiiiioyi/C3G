#!/usr/bin/env python3
"""Generate the outcome-free 108-slot Z7 locked-cohort registry template."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


TASKS = ["Q2T0_BOWL_RAMEKIN_TO_PLATE", "Q2T1_SOUP_TO_BASKET", "Q2T2_BOTTLE_TO_RACK"]
FAMILIES = ["target_object_translation", "goal_receptacle_translation", "initial_eef_translation"]
SEVERITIES = ["mild", "medium", "severe"]
SIGNS = ["negative", "positive"]


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for ti, task in enumerate(TASKS):
        for fi, family in enumerate(FAMILIES):
            for vi, severity in enumerate(SEVERITIES):
                for si, sign in enumerate(SIGNS):
                    for slot in range(2):
                        row = {"planned_parent_id": f"Q2L-{ti}-{fi}-{vi}-{si}-{slot}", "task_id": task, "perturbation_family": family, "severity": severity, "sign": sign, "slot": slot, "cohort": "locked", "registration_status": "PLANNED_NOT_MATERIALIZED", "simulator_state_sha256": None, "geometry_fingerprint": None, "closure_sha256": None, "observation_sha256": None, "contact_sha256": None, "passive_stability_status": "NOT_RUN", "outcome_fields_present": False}
                        row["planning_row_sha256"] = hashlib.sha256(canonical(row).encode()).hexdigest()
                        rows.append(row)
    args.output.write_text("".join(canonical(row) + "\n" for row in rows))
    cells = {(r["task_id"], r["perturbation_family"], r["severity"], r["sign"]) for r in rows}
    print(json.dumps({"status": "Z7_REGISTRY_TEMPLATE_108_EXACT", "rows": len(rows), "cells": len(cells), "parents_per_cell": sorted({sum(1 for x in rows if (x['task_id'], x['perturbation_family'], x['severity'], x['sign']) == cell) for cell in cells}), "outcome_fields_present": sum(r["outcome_fields_present"] for r in rows)}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
