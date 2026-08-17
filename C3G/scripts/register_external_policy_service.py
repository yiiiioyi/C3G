#!/usr/bin/env python3
"""Register a frozen user-managed policy service from saved raw responses."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from c3g.policy.registration import (
    REGISTRATION_FIELD_MAP,
    RegistrationError,
    atomic_write_json,
    sha256_bytes,
    validate_authority,
    validate_configured_identity_transition,
    validate_reachability_responses,
)
from c3g.utils.cpu_guard import assert_cpu_only


def _markdown_table(rows: list[dict[str, object]]) -> str:
    lines = [
        "| registration field | contract field | frozen | live | exact |",
        "|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            "| {registration_field} | {contract_field} | `{frozen}` | `{live}` | {exact} |".format(
                **row
            )
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--authority", type=Path, required=True)
    parser.add_argument("--expected-authority-sha256", required=True)
    parser.add_argument("--health-response", type=Path, required=True)
    parser.add_argument("--identity-response", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--probe-time", required=True)
    parser.add_argument("--health-http-status", type=int, required=True)
    parser.add_argument("--identity-http-status", type=int, required=True)
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    assert_cpu_only(config_device="cpu", source_paths=(root / "c3g", root / "scripts"))
    if args.health_http_status != 200 or args.identity_http_status != 200:
        raise RegistrationError("reachability requires HTTP 200 for health and identity")

    health_bytes = args.health_response.read_bytes()
    identity_bytes = args.identity_response.read_bytes()
    health, live = validate_reachability_responses(health_bytes, identity_bytes)
    reachability = {
        "attempt_count": 1,
        "attempts": [
            {
                "attempt": 1,
                "health_http_status": args.health_http_status,
                "identity_http_status": args.identity_http_status,
                "probe_time": args.probe_time,
                "result": "PASS",
            }
        ],
        "endpoint": "http://127.0.0.1:8765",
        "health": health,
        "health_response_path": str(args.health_response),
        "health_response_sha256": sha256_bytes(health_bytes),
        "identity_response_path": str(args.identity_response),
        "identity_response_sha256": sha256_bytes(identity_bytes),
        "local_policy_loaded": False,
        "service_started_by_c3g": False,
        "status": "S1_D1_REACHABILITY_PASS",
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    atomic_write_json(args.output_dir / "reachability.json", reachability)

    config_raw = json.loads(args.config.read_text(encoding="utf-8"))
    if config_raw.get("base_url") != reachability["endpoint"]:
        raise RegistrationError("configured endpoint differs from deployment endpoint")

    authority_bytes = args.authority.read_bytes()
    authority, contract = validate_authority(
        authority_bytes,
        live,
        expected_authority_sha256=args.expected_authority_sha256,
    )
    transition = validate_configured_identity_transition(config_raw, live)
    protocol = str(contract["policy_protocol_version"])
    registration_status = (
        "S1_D2_V3_IDENTITY_REGISTERED"
        if protocol == "c3g_frozen_policy_v3"
        else "S1_D2_IDENTITY_REGISTERED"
    )
    comparison_rows = []
    for registration_field, contract_field in REGISTRATION_FIELD_MAP.items():
        comparison_rows.append(
            {
                "contract_field": contract_field,
                "exact": contract[contract_field] == live[contract_field],
                "frozen": contract[contract_field],
                "live": live[contract_field],
                "registration_field": registration_field,
            }
        )
    if not all(row["exact"] for row in comparison_rows):
        raise RegistrationError("POLICY_IDENTITY_MISMATCH")

    registered_at = datetime.now().astimezone().isoformat(timespec="seconds")
    registered_config = dict(config_raw)
    registered_config.update(
        {
            "authority_identity_path": str(args.authority),
            "authority_identity_sha256": sha256_bytes(authority_bytes),
            "expected_identity": contract,
            "identity_response_sha256": sha256_bytes(identity_bytes),
            "registration_status": registration_status,
            "registered_at": registered_at,
            "replaced_registration_protocol": transition["replaced_protocol"],
            "registration_transition": transition["mode"],
        }
    )
    atomic_write_json(args.config, registered_config)
    config_bytes = args.config.read_bytes()
    registered_identity = {
        "action_dimension": authority["action_dimension"],
        "authority_identity_path": str(args.authority),
        "authority_identity_sha256": sha256_bytes(authority_bytes),
        "comparison": comparison_rows,
        "config_path": str(args.config),
        "config_sha256": sha256_bytes(config_bytes),
        "contract_identity": contract,
        "identity_response_sha256": sha256_bytes(identity_bytes),
        "mandatory_evidence_all_proven": True,
        "observation_schema_version": authority["observation_schema_version"],
        "registered_at": registered_at,
        "response_schema_version": authority["response_schema_version"],
        "replaced_registration_protocol": transition["replaced_protocol"],
        "registration_transition": transition["mode"],
        "status": registration_status,
    }
    atomic_write_json(args.output_dir / "registered_identity.json", registered_identity)

    reachability_report = f"""# Policy Service Reachability Report

Status: `S1_D1_REACHABILITY_PASS`

- Probe time: `{args.probe_time}`
- Endpoint: `http://127.0.0.1:8765`
- Health HTTP: `{args.health_http_status}`
- Identity HTTP: `{args.identity_http_status}`
- Service PID (runtime evidence only): `{health['pid']}`
- Health raw SHA256: `{reachability['health_response_sha256']}`
- Identity raw SHA256: `{reachability['identity_response_sha256']}`
- Local policy loaded by C3G: `false`
- Service started by C3G: `false`
- Attempts: `1`
"""
    reachability_report_name = (
        "POLICY_SERVICE_REACHABILITY_REPORT_V3_REGISTRATION.md"
        if protocol == "c3g_frozen_policy_v3"
        else "POLICY_SERVICE_REACHABILITY_REPORT.md"
    )
    (root / reachability_report_name).write_text(
        reachability_report, encoding="utf-8"
    )
    registration_report = f"""# Policy Service Registration Report

Status: `{registration_status}`

- Registered at: `{registered_at}`
- Frozen identity SHA256: `{registered_identity['authority_identity_sha256']}`
- Live identity response SHA256: `{registered_identity['identity_response_sha256']}`
- Registered config SHA256: `{registered_identity['config_sha256']}`
- Mandatory authority evidence: `PROVEN`
- Online identity used to rewrite frozen authority: `false`
- Config write: `atomic`
- Local policy loaded by C3G: `false`
- Service started by C3G: `false`

{_markdown_table(comparison_rows)}
"""
    registration_report_name = (
        "POLICY_SERVICE_REGISTRATION_REPORT_V3.md"
        if protocol == "c3g_frozen_policy_v3"
        else "POLICY_SERVICE_REGISTRATION_REPORT.md"
    )
    (root / registration_report_name).write_text(
        registration_report, encoding="utf-8"
    )
    print(json.dumps({"reachability": reachability["status"], "registration": registered_identity["status"]}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
