#!/usr/bin/env python3
"""Build a read-only canonical manifest for legacy candidate caches."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.data.cache_manifest import build_canonical_cache_manifest
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--candidate-csv", required=True, type=Path)
    parser.add_argument("--snapshot-selection-csv", type=Path)
    parser.add_argument("--repaired-snapshot-index", type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    assert_cpu_only(config_device="cpu")
    summary = build_canonical_cache_manifest(
        candidate_csv=args.candidate_csv,
        output_dir=args.output_dir,
        snapshot_selection_csv=args.snapshot_selection_csv,
        repaired_snapshot_index=args.repaired_snapshot_index,
    )
    print(json.dumps(summary, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
