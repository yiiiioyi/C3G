#!/usr/bin/env python3
"""Run only the registered F0-T3 real CCD and base closed-loop gate."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.data.real_ccd import is_f0_t3_pass_status, run_f0_t3, validate_f0_t3_output
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--validate-only", type=Path)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    result = (
        validate_f0_t3_output(args.validate_only)
        if args.validate_only is not None
        else run_f0_t3(config_path=args.config, repo_root=root)
    )
    print(json.dumps(result, sort_keys=True))
    return 0 if is_f0_t3_pass_status(result.get("status")) else 2


if __name__ == "__main__":
    raise SystemExit(main())
