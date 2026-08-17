#!/usr/bin/env python3
"""Issue one bounded, outcome-blind authorization for G3-C only."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v1/G3_CONTACT_ORDER_GENERATOR_AUDIT_PROTOCOL_V1.json"
VALIDATION = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v1/G3_CONTACT_ORDER_GENERATOR_AUDIT_PROTOCOL_V1_INDEPENDENT_VALIDATION.json"
OUT = ROOT / "outputs/c3g_g3_contact_order_generator_audit/v1/G3_CONTACT_ORDER_GENERATOR_AUDIT_AUTHORIZATION_V1.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_json(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def atomic_json(path: Path, value: object) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)


def main() -> int:
    if OUT.exists():
        raise SystemExit("G3C_AUTHORIZATION_OUTPUT_NOT_FRESH")
    protocol = json.loads(PROTOCOL.read_text())
    validation = json.loads(VALIDATION.read_text())
    if validation.get("status") != "PASS":
        raise SystemExit("G3C_STATIC_VALIDATION_NOT_PASS")
    value = {
        "schema_version": "c3g_g3_contact_order_generator_audit_authorization_v1",
        "status": "G3C_OUTCOME_BLIND_GENERATOR_AUDIT_AUTHORIZED_ONCE",
        "authorized_at_utc": datetime.now(timezone.utc).isoformat(),
        "execution_count": 1,
        "remaining_authority": 0,
        "fresh_output_root_required": True,
        "protocol": str(PROTOCOL.relative_to(ROOT)),
        "protocol_sha256": sha256_file(PROTOCOL),
        "static_validation": str(VALIDATION.relative_to(ROOT)),
        "static_validation_sha256": sha256_file(VALIDATION),
        "runner": protocol["runner"],
        "runner_sha256": sha256_file(ROOT / protocol["runner"]),
        "simulator_execution_authorized": True,
        "candidate_execution_authorized": False,
        "provider_requests_authorized": False,
        "target_outcome_read_authorized": False,
        "protocol_modification_authorized": False,
        "automatic_retry": False,
        "scope": "G3-C only: compile source/held-out CONTACT_ORDER declarations, invoke frozen controller consumer for pre-step action witness, record state/contact hashes; no env.step candidate rollout, provider request, Candidate arm, terminal outcome, B3, OETA, or Selector.",
    }
    value["authorization_sha256"] = sha256_json(value)
    atomic_json(OUT, value)
    print(json.dumps({"status": value["status"], "artifact": str(OUT)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
