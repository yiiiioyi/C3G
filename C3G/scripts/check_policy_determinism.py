#!/usr/bin/env python3
"""Require three byte-identical deterministic actions from the external service."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
    ExternalPolicyServiceError,
    ExternalPolicyServiceUnavailable,
    run_service_preflight,
)
from c3g.utils.cpu_guard import assert_cpu_only


PROBE_BYTES = b"C3G external policy deterministic preflight observation v1"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    config = ExternalPolicyServiceConfig.from_mapping(
        json.loads(args.config.read_text(encoding="utf-8"))
    )
    client = ExternalPolicyServiceClient(config)
    try:
        result = run_service_preflight(
            client,
            observation_bytes=PROBE_BYTES,
            instruction="C3G deterministic preflight only",
            deterministic_seed=args.seed,
            repeats=args.repeats,
        )
    except ExternalPolicyServiceUnavailable as exc:
        result = {
            "status": "EXTERNAL_POLICY_SERVICE_REQUIRED",
            "reason": str(exc),
            "service_available": False,
            "collection_authorized": False,
            "service_started_by_client": False,
            "local_policy_loaded": False,
        }
    except ExternalPolicyServiceError as exc:
        result = {
            "status": "EXTERNAL_POLICY_DETERMINISM_FAIL",
            "reason": str(exc),
            "service_available": True,
            "collection_authorized": False,
            "service_started_by_client": False,
            "local_policy_loaded": False,
        }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] in {
        "EXTERNAL_POLICY_SERVICE_PASS",
        "EXTERNAL_POLICY_SERVICE_REQUIRED",
    } else 2


if __name__ == "__main__":
    raise SystemExit(main())
