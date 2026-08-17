#!/usr/bin/env python3
"""Finalize the F0-R2 scientific route without running Opportunity or Critic."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.experiments.f0_r2_route import finalize_route, validate_output
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--screen-dir", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--validate-only", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    result = (
        validate_output(args.validate_only)
        if args.validate_only is not None
        else finalize_route(
            screen_dir=args.screen_dir,
            config_path=args.config,
            output_dir=args.output_dir,
            repo_root=root,
        )
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
