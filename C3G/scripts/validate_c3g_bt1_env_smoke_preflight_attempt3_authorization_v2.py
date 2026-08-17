#!/usr/bin/env python3
"""Corrected independent revalidation of the already-issued attempt-3 auth."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_bt1_env_smoke_preflight"
PROTOCOL = OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT3_PROTOCOL.json"
STATIC = OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT3_STATIC_INDEPENDENT_VALIDATION.json"
AUTH = OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT3_AUTHORIZATION.json"
RUNNER = ROOT / "scripts/run_c3g_bt1_env_smoke_preflight_attempt3.py"
TARGET = OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT3_AUTHORIZATION_REVALIDATION.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if TARGET.exists():
        raise RuntimeError("BT1_ENV_SMOKE_ATTEMPT3_AUTH_REVALIDATION_NOT_FRESH")
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    static = json.loads(STATIC.read_text(encoding="utf-8"))
    auth = json.loads(AUTH.read_text(encoding="utf-8"))
    checks = {
        "auth_status_exact": auth.get("status") == "BT1_ENV_SMOKE_PREFLIGHT_AUTHORIZED_ONCE" and auth.get("attempt") == 3,
        "auth_self_hash": hashlib.sha256(json.dumps({k: v for k, v in auth.items() if k != "authorization_sha256"}, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest() == auth.get("authorization_sha256"),
        "protocol_hash_exact": auth.get("protocol_sha256") == sha256_file(PROTOCOL),
        "static_validation_hash_exact": auth.get("static_validation_sha256") == sha256_file(STATIC),
        "runner_hash_exact": auth.get("runner_sha256") == sha256_file(RUNNER),
        "static_pass": static.get("status") == "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT3_STATIC_PASS_EXECUTION_READY",
        "fresh_root": auth.get("fresh_root_required") is True and not (ROOT / auth.get("output_root", "")).exists(),
        "single_execution": auth.get("execution_count") == 1 and auth.get("remaining_authority") == 0,
        "downstream_closed": all(auth.get(key) is False for key in ("candidate_execution_authorized", "target_outcome_read_authorized", "b3_formal_authorized", "oeta_formal_authorized", "new_selector_authorized")),
        "no_install_or_protocol_change": auth.get("dependency_installation_authorized") is False and auth.get("protocol_modification_authorized") is False,
        "no_retry_hard_stop": auth.get("automatic_retry") is False and auth.get("infrastructure_failure_hard_stop") is True,
        "scope_matches_protocol": auth.get("output_root") == protocol.get("output_root") and auth.get("runner") == protocol.get("runner"),
    }
    result = {"schema_version": "c3g_bt1_env_smoke_preflight_attempt3_authorization_revalidation_v1", "status": "PASS" if all(checks.values()) else "FAIL", "checks": checks, "checks_passed": sum(checks.values()), "checks_total": len(checks), "authorization_sha256": sha256_file(AUTH), "simulator_started": 0, "provider_requests": 0, "outcome_fields_read": 0, "candidate_executions": 0, "automatic_retry": False}
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": result["status"], "checks": f"{result['checks_passed']}/{result['checks_total']}"}, sort_keys=True))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
