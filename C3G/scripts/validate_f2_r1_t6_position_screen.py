#!/usr/bin/env python3
"""Independently validate and route the completed F2-R1-T6 screen."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.experiments.t6_position_screen_restart import (
    independently_validate_screen,
    write_validation_artifacts,
)
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("configs/f2_r1_t6_position_base_screen_restart_v1.json"),
    )
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    config_path = args.config if args.config.is_absolute() else root / args.config
    config = json.loads(config_path.read_text(encoding="utf-8"))
    assert_cpu_only(
        config_device="cpu",
        source_paths=(
            root / "c3g/experiments/position_base_screen.py",
            root / "c3g/experiments/t6_position_screen_restart.py",
            Path(__file__),
        ),
    )
    formal, rows, route = independently_validate_screen(root, config)
    manifest = write_validation_artifacts(root, config, formal, rows, route)
    print(json.dumps({"formal": formal, "route": route, "manifest": manifest}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
