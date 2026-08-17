#!/usr/bin/env python3
"""Run the single authorized F2-R1 termination-boundary diagnostic replay."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.experiments.episode_termination_recovery import run_exact_termination_replay
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config", default="configs/f2_r1_termination_recovery.json", type=Path
    )
    parser.add_argument(
        "--protocol", default="F2_R1_EXACT_TERMINATION_REPLAY_PROTOCOL.json", type=Path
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
    report = run_exact_termination_replay(
        repo_root=root, config_path=args.config, protocol_path=args.protocol
    )
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"].endswith("REPRODUCED") else 2


if __name__ == "__main__":
    raise SystemExit(main())
