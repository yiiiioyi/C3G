#!/usr/bin/env python3
"""Collect the registered real Fresh Lineage smoke only after every gate passes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.data.real_fresh_lineage import collect_real_fresh_lineage
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    assert_cpu_only(config_device="cpu", source_paths=("c3g", "scripts"))
    result = collect_real_fresh_lineage(
        config_path=args.config, repo_root=Path.cwd()
    )
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] in {
        "REAL_FRESH_LINEAGE_PASS",
        "REAL_FRESH_LINEAGE_V3_PASS",
        "BLOCKED_SERVICE_REQUIRED",
    } else 1


if __name__ == "__main__":
    raise SystemExit(main())
