"""Minimal C3G command-line entry point with mandatory CPU validation."""

from __future__ import annotations

import argparse
import json
from typing import Optional, Sequence

from c3g.utils.cpu_guard import assert_cpu_only


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="c3g")
    parser.add_argument("--device", default="cpu", choices=("cpu",))
    parser.add_argument("--check-cpu-only", action="store_true")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    report = assert_cpu_only(config_device=args.device)
    if args.check_cpu_only:
        print(json.dumps(report.to_dict(), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
