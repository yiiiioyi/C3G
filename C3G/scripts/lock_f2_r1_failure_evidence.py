#!/usr/bin/env python3
"""Lock the failed F2-T4 run as immutable diagnostic evidence."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.experiments.episode_termination_recovery import lock_failure_evidence
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config", default="configs/f2_r1_termination_recovery.json", type=Path
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(
        config_device="cpu",
        source_paths=(
            root / "c3g/experiments/episode_termination_recovery.py",
            Path(__file__),
        ),
    )
    report = lock_failure_evidence(repo_root=root, config_path=args.config)
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
