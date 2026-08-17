#!/usr/bin/env python3
"""Check a user-managed service without starting or modifying it."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
    ExternalPolicyServiceError,
    ExternalPolicyServiceUnavailable,
)
from c3g.utils.cpu_guard import assert_cpu_only


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    raw = json.loads(args.config.read_text(encoding="utf-8"))
    config = ExternalPolicyServiceConfig.from_mapping(raw)
    client = ExternalPolicyServiceClient(config)
    try:
        health = dict(client.health())
        identity = client.identity().to_dict()
        result = {
            "status": "EXTERNAL_POLICY_IDENTITY_PASS",
            "health": health,
            "identity": identity,
            "service_available": True,
            "determinism_checked": False,
            "collection_authorized": False,
            "service_started_by_client": False,
            "local_policy_loaded": False,
        }
    except ExternalPolicyServiceUnavailable as exc:
        result = {
            "status": "EXTERNAL_POLICY_SERVICE_REQUIRED",
            "reason": str(exc),
            "service_available": False,
            "determinism_checked": False,
            "collection_authorized": False,
            "service_started_by_client": False,
            "local_policy_loaded": False,
        }
    except ExternalPolicyServiceError as exc:
        result = {
            "status": "EXTERNAL_POLICY_IDENTITY_FAIL",
            "reason": str(exc),
            "service_available": True,
            "determinism_checked": False,
            "collection_authorized": False,
            "service_started_by_client": False,
            "local_policy_loaded": False,
        }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] != "EXTERNAL_POLICY_IDENTITY_FAIL" else 2


if __name__ == "__main__":
    raise SystemExit(main())
