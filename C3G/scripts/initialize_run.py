#!/usr/bin/env python3
"""Prepare a traceable CPU-only C3G run directory without running an experiment."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.runtime import prepare_run


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--output-dir", type=Path)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    prepared = prepare_run(args.config, output_dir=args.output_dir)
    print(
        json.dumps(
            {
                "experiment_id": prepared.experiment_id,
                "git_commit": prepared.git_commit,
                "output_dir": str(prepared.output_dir),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
