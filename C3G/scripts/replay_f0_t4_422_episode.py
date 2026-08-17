#!/usr/bin/env python3
"""Replay only the frozen F0-T4 task-0/episode-0 diagnostic."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.experiments.f0_r1_diagnostic import run_replay
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    result = run_replay(config_path=args.config, repo_root=root)
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
