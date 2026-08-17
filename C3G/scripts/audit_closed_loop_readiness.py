#!/usr/bin/env python3
"""Write the P1-T5 rollout-mode decision without contacting a provider."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.data.rollout_readiness import write_closed_loop_readiness_report
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-summary", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--external-policy-service-available", action="store_true")
    parser.add_argument("--arbitrary-branch-continuation-available", action="store_true")
    args = parser.parse_args()
    assert_cpu_only(config_device="cpu")
    decision = write_closed_loop_readiness_report(
        cache_summary_path=args.cache_summary,
        output_dir=args.output_dir,
        external_policy_service_available=args.external_policy_service_available,
        arbitrary_branch_continuation_available=(
            args.arbitrary_branch_continuation_available
        ),
    )
    print(json.dumps(decision, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
