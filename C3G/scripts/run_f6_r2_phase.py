#!/usr/bin/env python3
"""Run one explicitly frozen F6-R2 phase or aggregate a completed stage."""

from __future__ import annotations

import argparse
from pathlib import Path

from c3g.experiments.f6_r2_execution import aggregate_phase, run_phase


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("c1_oc", "c1_oc_recovery", "c1_blind", "c2_world", "c2_world_recovery", "c2_residual", "d_calibration", "aggregate_c1", "aggregate_discovery", "aggregate_calibration"))
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.operation.startswith("aggregate_"):
        result = aggregate_phase(root, args.operation.removeprefix("aggregate_"))
    else:
        recovery = args.operation in {"c1_oc_recovery", "c2_world_recovery"}
        phase = {"c1_oc_recovery": "c1_oc", "c2_world_recovery": "c2_world"}.get(args.operation, args.operation)
        result = run_phase(root, phase, resume_exact_prefix=recovery)
    print(result.get("status", result.get("gate", {}).get("status", "COMPLETE")))


if __name__ == "__main__":
    main()
