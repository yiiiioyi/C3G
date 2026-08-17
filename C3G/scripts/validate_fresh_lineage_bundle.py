#!/usr/bin/env python3
"""Strictly validate a fresh lineage collection."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.data.fresh_lineage_validator import validate_collection
from c3g.data.real_fresh_lineage import validate_real_collection
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--strict", action="store_true", required=True)
    parser.add_argument(
        "--real",
        action="store_true",
        help="Apply the additional v2 real-bundle identity and candidate-lineage checks.",
    )
    parser.add_argument("--required-policy-protocol-version")
    parser.add_argument("--forbidden-lineage-id", action="append", default=[])
    args = parser.parse_args()
    assert_cpu_only(config_device="cpu")
    report = (
        validate_real_collection(
            args.bundle,
            required_policy_protocol_version=args.required_policy_protocol_version,
            forbidden_lineage_ids=tuple(args.forbidden_lineage_id),
        )
        if args.real
        else validate_collection(args.bundle, strict=True)
    )
    print(json.dumps(report, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
