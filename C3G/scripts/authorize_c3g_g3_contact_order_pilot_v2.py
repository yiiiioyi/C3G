#!/usr/bin/env python3
"""Issue the bounded G3-D authorization for the repaired V2 preflight."""

from __future__ import annotations

import hashlib
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_g3_contact_order_pilot/v2"
PROTOCOL = OUT / "G3_CONTACT_ORDER_PILOT_PROTOCOL_V1.json"
PREFLIGHT = OUT / "G3_CONTACT_ORDER_PILOT_PREFLIGHT_V2.json"
VALIDATION = OUT / "G3_CONTACT_ORDER_PILOT_PREFLIGHT_V2_INDEPENDENT_VALIDATION.json"
AUTH = OUT / "G3_CONTACT_ORDER_PILOT_AUTHORIZATION_V2.json"


def jhash(value: object) -> str:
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
        raise SystemExit("G3D_V2_AUTHORIZATION_ALREADY_EXISTS")
    protocol, preflight, validation = (json.loads(path.read_text()) for path in (PROTOCOL, PREFLIGHT, VALIDATION))
    checks = {
        "protocol_hash_exact": protocol.get("protocol_sha256") == jhash({key: value for key, value in protocol.items() if key != "protocol_sha256"}),
        "preflight_pass": preflight.get("status") == "G3D_V2_OUTCOME_BLIND_PILOT_PREFLIGHT_PASS_AUTHORIZATION_PENDING",
        "independent_validation_pass": validation.get("status") == "PASS",
        "all_parent_gate_pass": preflight.get("checks", {}).get("all_parent_gate_pass") is True,
        "zero_provider_candidate_outcome": preflight.get("provider_requests") == preflight.get("candidate_executions") == preflight.get("target_outcome_fields_read") == 0,
        "automatic_retry_false": preflight.get("automatic_retry") is False,
        "oracle_analysis_only": protocol["registered_workload"]["analysis_only_oracle_coordinates"] == 18,
    }
    value = {"schema_version": "c3g_g3_contact_order_pilot_authorization_v2", "status": "G3D_V2_OUTCOME_BLIND_PILOT_AUTHORIZED_ONCE" if all(checks.values()) else "G3D_V2_AUTHORIZATION_BLOCKED", "protocol": str(PROTOCOL.relative_to(ROOT)), "protocol_sha256": protocol["protocol_sha256"], "preflight": str(PREFLIGHT.relative_to(ROOT)), "preflight_sha256": preflight.get("preflight_sha256"), "independent_validation": str(VALIDATION.relative_to(ROOT)), "checks": checks, "bounded": {"registered_coordinates": 144, "physical_rollout_coordinates": 126, "analysis_only_oracle_coordinates": 18, "target_outcome_read_phases": 1, "automatic_retry": False}, "authorized_at_utc": datetime.now(timezone.utc).isoformat()}
    value["authorization_sha256"] = jhash(value)
    atomic_json(AUTH, value)
    print(json.dumps({"status": value["status"], "all_checks_pass": all(checks.values()), "artifact": str(AUTH.relative_to(ROOT))}, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
