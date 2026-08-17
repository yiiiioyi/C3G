#!/usr/bin/env python3
"""Run one strict bounded salvage audit over known legacy lineages."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.data.lineage_salvage import audit_bounded_lineage_salvage
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--legacy-root", required=True, type=Path)
    parser.add_argument("--results-root", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--strict", action="store_true", required=True)
    args = parser.parse_args()
    assert_cpu_only(config_device="cpu")
    result = audit_bounded_lineage_salvage(
        legacy_root=args.legacy_root,
        results_root=args.results_root,
        output_dir=args.output_dir,
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
