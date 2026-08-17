#!/usr/bin/env python3
"""Independently validate the six R5 recovery bundles and stop before R1-T6."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.experiments.r5_locked_input_recovery import (
    independently_validate_recovery,
    write_independent_validation_artifacts,
)
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        default="configs/f2_r1_t5_deterministic_revalidation_recovery_v1.json",
        type=Path,
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(
        config_device="cpu",
        source_paths=(
            root / "c3g/experiments/r5_locked_input_recovery.py",
            root / "c3g/experiments/termination_revalidation.py",
            Path(__file__),
        ),
    )
    config_path = args.config if args.config.is_absolute() else root / args.config
    config = json.loads(config_path.read_text(encoding="utf-8"))
    report = independently_validate_recovery(root, config)
    manifest = write_independent_validation_artifacts(root, config, report)
    print(json.dumps({"report": report, "manifest": manifest}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
