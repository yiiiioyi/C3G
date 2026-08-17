#!/usr/bin/env python3
"""Lock the R1-T5 pre-execution failure before path recovery."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.experiments.r5_locked_input_recovery import lock_failed_run
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config", default="configs/f2_r1_r5_failure_evidence_lock.json", type=Path
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(
        config_device="cpu",
        source_paths=(
            root / "c3g/experiments/r5_locked_input_recovery.py",
            Path(__file__),
        ),
    )
    print(json.dumps(lock_failed_run(repo_root=root, config_path=args.config), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
