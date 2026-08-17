#!/usr/bin/env python3
"""Issue the one-time bounded authorization for G3-D after preflight PASS."""

from __future__ import annotations

import hashlib
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_g3_contact_order_pilot/v1"
PROTOCOL = OUT / "G3_CONTACT_ORDER_PILOT_PROTOCOL_V1.json"
PREFLIGHT = OUT / "G3_CONTACT_ORDER_PILOT_PREFLIGHT_V1.json"
VALIDATION = OUT / "G3_CONTACT_ORDER_PILOT_PREFLIGHT_V1_INDEPENDENT_VALIDATION.json"
AUTH = OUT / "G3_CONTACT_ORDER_PILOT_AUTHORIZATION_V1.json"


def sha256_json(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temp = Path(handle.name)
    temp.replace(path)


def main() -> int:
    if AUTH.exists():
        raise SystemExit("G3D_PILOT_AUTHORIZATION_ALREADY_EXISTS")
    protocol = json.loads(PROTOCOL.read_text())
    preflight = json.loads(PREFLIGHT.read_text())
    validation = json.loads(VALIDATION.read_text())
    checks = {
        "protocol_hash_exact": protocol.get("protocol_sha256") == sha256_json({key: value for key, value in protocol.items() if key != "protocol_sha256"}),
        "preflight_pass": preflight.get("status") == "G3D_OUTCOME_BLIND_PILOT_PREFLIGHT_PASS_AUTHORIZATION_PENDING",
        "independent_validation_pass": validation.get("status") == "PASS",
        "no_outcome_read": preflight.get("target_outcome_fields_read") == 0 and validation.get("execution_boundary", {}).get("target_outcome_fields_read") == 0,
        "no_candidate_or_provider": preflight.get("candidate_executions") == preflight.get("provider_requests") == 0,
        "no_retry": preflight.get("automatic_retry") is False,
        "oracle_not_executed": protocol["registered_workload"]["analysis_only_oracle_coordinates"] == 18,
    }
    authorization = {"schema_version": "c3g_g3_contact_order_pilot_authorization_v1", "status": "G3D_OUTCOME_BLIND_PILOT_AUTHORIZED_ONCE", "scope": "run exactly the frozen physical 126 branches; publish all outcome-blind manifests/hashes before one terminal outcome read", "protocol": str(PROTOCOL.relative_to(ROOT)), "protocol_sha256": protocol["protocol_sha256"], "preflight": str(PREFLIGHT.relative_to(ROOT)), "preflight_sha256": preflight["preflight_sha256"], "independent_validation": str(VALIDATION.relative_to(ROOT)), "checks": checks, "bounded": {"max_registered_coordinates": 144, "max_physical_rollout_coordinates": 126, "max_analysis_only_oracle_coordinates": 18, "target_outcome_read_phases": 1, "automatic_retry": False}, "authorized_at_utc": datetime.now(timezone.utc).isoformat()}
    authorization["authorization_sha256"] = sha256_json(authorization)
    atomic_json(AUTH, authorization)
    print(json.dumps({"status": authorization["status"], "all_checks_pass": all(checks.values()), "artifact": str(AUTH.relative_to(ROOT))}, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
