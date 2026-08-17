#!/usr/bin/env python3
"""Recheck all real Fresh Lineage gates without starting simulation or policy."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.data.real_fresh_lineage import assess_real_collection_readiness
from c3g.utils.cpu_guard import assert_cpu_only
from c3g.utils.logging import atomic_write_json


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    assert_cpu_only(config_device="cpu", source_paths=("c3g", "scripts"))
    report = assess_real_collection_readiness(
        config_path=args.config, repo_root=Path.cwd()
    )
    atomic_write_json(args.output, report)
    print(json.dumps(report, sort_keys=True))
    return 0 if report["status"] in {"REAL_COLLECTION_READY", "BLOCKED_SERVICE_REQUIRED"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
