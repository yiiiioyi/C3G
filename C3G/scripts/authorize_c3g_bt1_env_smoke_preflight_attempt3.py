#!/usr/bin/env python3
"""Issue exactly one authorization for BT1-S1 smoke-preflight attempt 3."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_bt1_env_smoke_preflight"
PROTOCOL = OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT3_PROTOCOL.json"
STATIC = OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT3_STATIC_INDEPENDENT_VALIDATION.json"
AUTH = OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT3_AUTHORIZATION.json"
RESULT_ROOT = OUT / "attempt_3"
RUNNER = ROOT / "scripts/run_c3g_bt1_env_smoke_preflight_attempt3.py"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    if AUTH.exists() or RESULT_ROOT.exists():
        raise RuntimeError("BT1_ENV_SMOKE_ATTEMPT3_AUTH_NOT_FRESH")
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    static = json.loads(STATIC.read_text(encoding="utf-8"))
    if static.get("status") != "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT3_STATIC_PASS_EXECUTION_READY":
        raise RuntimeError("BT1_ENV_SMOKE_ATTEMPT3_STATIC_GATE_NOT_PASS")
    auth = {
        "schema_version": "c3g_bt1_env_smoke_preflight_attempt3_authorization_v1",
        "status": "BT1_ENV_SMOKE_PREFLIGHT_AUTHORIZED_ONCE",
        "authorized_at_utc": datetime.now(timezone.utc).isoformat(),
        "attempt": 3,
        "protocol": str(PROTOCOL.relative_to(ROOT)),
        "protocol_sha256": sha256_file(PROTOCOL),
        "static_validation": str(STATIC.relative_to(ROOT)),
        "static_validation_sha256": sha256_file(STATIC),
        "runner": str(RUNNER.relative_to(ROOT)),
        "runner_sha256": sha256_file(RUNNER),
        "output_root": str(RESULT_ROOT.relative_to(ROOT)),
        "fresh_root_required": True,
        "simulator_execution_authorized": True,
        "provider_probe_authorized": True,
        "candidate_execution_authorized": False,
        "target_outcome_read_authorized": False,
        "b3_formal_authorized": False,
        "oeta_formal_authorized": False,
        "new_selector_authorized": False,
        "dependency_installation_authorized": False,
        "protocol_modification_authorized": False,
        "automatic_retry": False,
        "infrastructure_failure_hard_stop": True,
        "execution_count": 1,
        "remaining_authority": 0,
        "user_authorization_scope": "BT1-S1 attempt 3 only; corrected explicit-root guard; canonical Python/LIBERO/Xvfb; one simulator reset and one provider health/identity/fixed probe; no outcome, Candidate, B3, OETA, Selector, dependency installation, protocol modification, or retry.",
    }
    payload = json.dumps(auth, sort_keys=True, separators=(",", ":"))
    auth["authorization_sha256"] = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    tmp = AUTH.with_name("." + AUTH.name + ".tmp")
    tmp.write_text(json.dumps(auth, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, AUTH)
    print(json.dumps({"status": auth["status"], "attempt": auth["attempt"], "output_root": auth["output_root"]}, sort_keys=True))


if __name__ == "__main__":
    main()
