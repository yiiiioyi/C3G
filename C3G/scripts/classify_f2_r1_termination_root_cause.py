#!/usr/bin/env python3
"""Emit the unique F2-R1 termination root-cause report."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.experiments.episode_termination_recovery import write_root_cause_report
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--protocol", default="F2_R1_ROOT_CAUSE_PROTOCOL.json", type=Path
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
    report = write_root_cause_report(repo_root=root, protocol_path=args.protocol)
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
