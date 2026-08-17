#!/usr/bin/env python3
"""Run R1-T5 success and recovered-failure deterministic repeats."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.experiments.termination_revalidation import run_revalidation, validate_output
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config", default="configs/f2_r1_deterministic_revalidation.json", type=Path
    )
    parser.add_argument(
        "--protocol", default="F2_R1_DETERMINISTIC_REVALIDATION_PROTOCOL.json", type=Path
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(
        config_device="cpu",
        source_paths=(
            root / "c3g/experiments/termination_revalidation.py",
            root / "c3g/experiments/position_base_screen.py",
            root / "c3g/sim/libero.py",
            Path(__file__),
        ),
    )
    report = run_revalidation(
        repo_root=root, config_path=args.config, protocol_path=args.protocol
    )
    if report["status"].endswith("PASS"):
        report = validate_output(root / json.loads(args.config.read_text())["output_dir"])
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"].endswith("PASS") else 2


if __name__ == "__main__":
    raise SystemExit(main())
