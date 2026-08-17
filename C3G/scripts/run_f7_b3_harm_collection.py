#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.experiments.f7_b3_harm_collection import ORDER, prepare, run_family


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("prepare", "run-family"))
    parser.add_argument("--family", choices=ORDER)
    parser.add_argument("--recovery-attempt-2", action="store_true")
    args = parser.parse_args()
    if args.operation == "prepare":
        if args.family:
            parser.error("--family is not valid for prepare")
        result = prepare(ROOT)
    else:
        if not args.family:
            parser.error("--family is required for run-family")
        result = run_family(ROOT, args.family, recovery_attempt_2=args.recovery_attempt_2)
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
