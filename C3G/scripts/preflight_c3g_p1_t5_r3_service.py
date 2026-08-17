#!/usr/bin/env python3
"""R3 frozen-service 20/20/5 stability and equivalence preflight."""

from __future__ import annotations

import hashlib
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen

from c3g.policy.service_preflight import (
    ExternalPolicyServiceClient,
    ExternalPolicyServiceConfig,
)
from c3g.utils.hashing import sha256_json


REPO = Path(__file__).resolve().parents[1]
P1 = REPO / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUTPUT = P1 / "P1_T5_R3_SERVICE_STABILITY_AND_EQUIVALENCE.json"


def canonical(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class CachedIdentityClient(ExternalPolicyServiceClient):
    """Use the already verified immutable identity without extra GETs."""

    def identity(self):  # type: ignore[override]
        if self.config.expected_identity is None:
            raise RuntimeError("missing frozen identity")
        return self.config.expected_identity


def get_json(url: str, timeout: float) -> tuple[bytes, dict, float]:
    started = time.monotonic()
    with urlopen(Request(url, method="GET"), timeout=timeout) as response:
        raw = response.read()
    elapsed = time.monotonic() - started
    parsed = json.loads(raw.decode("utf-8"))
    if not isinstance(parsed, dict):
        raise RuntimeError("service control response is not an object")
    return raw, parsed, elapsed


def main() -> None:
    config_path = REPO / "configs/external_policy_identity.json"
    config_raw = json.loads(config_path.read_text())
    if float(config_raw["timeout_seconds"]) != 120.0:
        raise SystemExit("R3_FROZEN_TIMEOUT_CHANGED")
    config = ExternalPolicyServiceConfig.from_mapping(config_raw)
    view = json.loads(
        (P1 / "p1_t5_r3_blind_view_v1/blind_view.json").read_text()
    )
    fixed = view["service_contract"]["fixed_probe"]
    observation_path = REPO / fixed["observation_file"]
    observation = observation_path.read_bytes()
    if hashlib.sha256(observation).hexdigest() != fixed["observation_sha256"]:
        raise SystemExit("R3_FIXED_OBSERVATION_DRIFT")

    health_rows = []
    identity_rows = []
    action_rows = []
    try:
        for index in range(20):
            raw, parsed, elapsed = get_json(
                config.base_url + config.health_path, config.timeout_seconds
            )
            exact = (
                parsed.get("status") in {"ok", "healthy"}
                and parsed.get("policy_loaded") is True
                and parsed.get("policy_protocol_version")
                == config_raw["expected_identity"]["policy_protocol_version"]
                and parsed.get("service_started_by_c3g") is False
            )
            health_rows.append(
                {
                    "index": index,
                    "elapsed_seconds": elapsed,
                    "response_bytes_sha256": hashlib.sha256(raw).hexdigest(),
                    "exact": exact,
                    "pid": parsed.get("pid"),
                }
            )
            if not exact:
                raise RuntimeError(f"health mismatch at {index}")

        for index in range(20):
            raw, parsed, elapsed = get_json(
                config.base_url + config.identity_path, config.timeout_seconds
            )
            identity_hash = sha256_json(parsed)
            exact = (
                parsed == config_raw["expected_identity"]
                and identity_hash == config_raw["identity_response_sha256"]
            )
            identity_rows.append(
                {
                    "index": index,
                    "elapsed_seconds": elapsed,
                    "response_bytes_sha256": hashlib.sha256(raw).hexdigest(),
                    "identity_sha256": identity_hash,
                    "exact": exact,
                }
            )
            if not exact:
                raise RuntimeError(f"identity mismatch at {index}")

        client = CachedIdentityClient(config)
        for index in range(5):
            started = time.monotonic()
            _, _, _, metadata = client.infer(
                observation_bytes=observation,
                instruction=fixed["instruction"],
                deterministic_seed=int(fixed["deterministic_seed"]),
                request_id=f"c3g-p1-t5-r3-fixed-probe-{index}",
            )
            row = {
                "index": index,
                "elapsed_seconds": time.monotonic() - started,
                "raw_action_hash": metadata["raw_action_hash"],
                "postprocessed_action_hash": metadata["postprocessed_action_hash"],
                "environment_action_hash": metadata["environment_action_hash"],
                "identity_sha256": metadata["identity_sha256"],
                "observation_hash": metadata["observation_hash"],
                "exact": (
                    metadata["raw_action_hash"] == fixed["raw_action_hash"]
                    and metadata["postprocessed_action_hash"]
                    == fixed["postprocessed_action_hash"]
                    and metadata["environment_action_hash"]
                    == fixed["environment_action_hash"]
                    and metadata["identity_sha256"]
                    == config_raw["identity_response_sha256"]
                    and metadata["observation_hash"] == fixed["observation_sha256"]
                ),
            }
            action_rows.append(row)
            if not row["exact"]:
                raise RuntimeError(f"fixed action mismatch at {index}")
        passed = (
            len(health_rows) == 20
            and len(identity_rows) == 20
            and len(action_rows) == 5
            and len({row["response_bytes_sha256"] for row in identity_rows}) == 1
            and all(row["exact"] for row in health_rows + identity_rows + action_rows)
        )
        error = None
    except Exception as exc:
        passed = False
        error = f"{type(exc).__name__}: {exc}"

    report = {
        "schema_version": "c3g_p1_t5_r3_service_stability_v1",
        "status": (
            "P1_T5_R3_SERVICE_STABILITY_PASS"
            if passed
            else "P1_T5_R3_SERVICE_STABILITY_NOT_READY"
        ),
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "timeout_seconds": config.timeout_seconds,
        "health_request_target": 20,
        "identity_request_target": 20,
        "fixed_action_probe_target": 5,
        "health_rows": health_rows,
        "identity_rows": identity_rows,
        "fixed_action_rows": action_rows,
        "health_pass_count": sum(row["exact"] for row in health_rows),
        "identity_pass_count": sum(row["exact"] for row in identity_rows),
        "fixed_action_pass_count": sum(row["exact"] for row in action_rows),
        "identity_bytes_exact": len(identity_rows) == 20
        and len({row["response_bytes_sha256"] for row in identity_rows}) == 1,
        "identity_hash_exact": len(identity_rows) == 20
        and len({row["identity_sha256"] for row in identity_rows}) == 1,
        "fixed_action_hashes_exact": len(action_rows) == 5
        and len(
            {
                (
                    row["raw_action_hash"],
                    row["postprocessed_action_hash"],
                    row["environment_action_hash"],
                )
                for row in action_rows
            }
        )
        == 1,
        "authority_registered_live_exact": passed,
        "local_policy_loaded": False,
        "service_started_by_c3g": False,
        "service_code_config_checkpoint_normalization_unchanged": passed,
        "formal_provider_inference_requests": 0,
        "preflight_fixed_action_requests": len(action_rows),
        "simulator_resets": 0,
        "env_steps": 0,
        "automatic_retry": False,
        "error": error,
        "source_sha256": {
            "config": hashlib.sha256(config_path.read_bytes()).hexdigest(),
            "blind_view": hashlib.sha256(
                (P1 / "p1_t5_r3_blind_view_v1/blind_view.json").read_bytes()
            ).hexdigest(),
            "fixed_probe_authority": fixed["authority_sha256"],
            "observation": fixed["observation_sha256"],
        },
    }
    report["report_sha256"] = canonical(report)
    OUTPUT.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if not passed:
        raise SystemExit("P1_T5_R3_SERVICE_STABILITY_NOT_READY")


if __name__ == "__main__":
    main()
