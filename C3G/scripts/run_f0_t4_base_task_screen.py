#!/usr/bin/env python3
"""Run or validate the frozen F0-T4 base-only task screen."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.experiments.base_task_screen import PASS_STATUS, run_base_task_screen, validate_output
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--validate-only", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    result = (
        validate_output(args.validate_only)
        if args.validate_only is not None
        else run_base_task_screen(config_path=args.config, repo_root=root)
    )
    print(json.dumps(result, sort_keys=True))
    return 0 if result.get("status") == PASS_STATUS else 2


if __name__ == "__main__":
    raise SystemExit(main())
