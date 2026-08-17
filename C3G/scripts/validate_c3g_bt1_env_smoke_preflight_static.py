#!/usr/bin/env python3
"""Independently validate BT1 smoke preflight scope before authorization."""
from __future__ import annotations

import ast
import hashlib
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_bt1_env_smoke_preflight"
PROTOCOL = OUT / "BT1_ENV_SMOKE_PREFLIGHT_PROTOCOL.json"
RUNNER = ROOT / "scripts/run_c3g_bt1_env_smoke_preflight.py"
TARGET = OUT / "BT1_ENV_SMOKE_PREFLIGHT_STATIC_INDEPENDENT_VALIDATION.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if TARGET.exists():
        raise SystemExit("BT1_ENV_SMOKE_PREFLIGHT_STATIC_NOT_FRESH")
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    source = RUNNER.read_text(encoding="utf-8")
    ast.parse(source, filename=str(RUNNER))
    env = os.environ.copy()
    env.pop("C3G_BT1_SMOKE_ROOT", None)
    guard = subprocess.run([protocol["canonical_python"], str(RUNNER)], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60, check=False)
    checks = {
        "protocol_ready": protocol.get("status") == "BT1_ENV_SMOKE_PREFLIGHT_PROTOCOL_READY",
        "runner_hash_exact": protocol.get("runner_sha256") == sha256_file(RUNNER),
        "canonical_python_exists": Path(protocol["canonical_python"]).is_file(),
        "canonical_runtime_root_exists": Path(protocol["canonical_runtime_root"]).is_dir(),
        "xvfb_binary_exists": Path(protocol["xvfb"]["binary"]).is_file(),
        "required_env_exact": protocol.get("required_environment") == {"MUJOCO_GL": "glx", "PYOPENGL_PLATFORM": "glx", "LIBGL_ALWAYS_SOFTWARE": "1", "C3G_DEVICE": "cpu", "CUDA_VISIBLE_DEVICES": ""},
        "one_reset_scope": protocol.get("simulator_check", {}).get("exactly_one_reset") is True and protocol.get("simulator_check", {}).get("outcome_fields_read") is False,
        "one_provider_probe_scope": protocol.get("provider_check") == {"health_calls": 1, "identity_calls": 1, "fixed_probe_calls": 1, "outcome_fields_read": False},
        "forbidden_scope_exact": all(protocol.get("forbidden", {}).values()),
        "no_candidate_or_formal_tokens": all(token not in source for token in ("c3g.candidates", "B3", "OETA", "Selector", "get_terminal_success")),
        "no_retry_literal": '"automatic_retry": False' in source,
        "explicit_root_guard": "BT1_ENV_SMOKE_PREFLIGHT_EXPLICIT_ROOT_REQUIRED" in source,
        "guard_fails_before_runtime": guard.returncode != 0 and "BT1_ENV_SMOKE_PREFLIGHT_EXPLICIT_ROOT_REQUIRED" in guard.stderr + guard.stdout,
        "fresh_result_root": not (ROOT / protocol["output_root"]).exists(),
        "authorization_not_issued": protocol.get("authorization_issued") is False,
    }
    result = {"schema_version": "c3g_bt1_env_smoke_preflight_static_validation_v1", "status": "BT1_ENV_SMOKE_PREFLIGHT_STATIC_PASS_EXECUTION_READY" if all(checks.values()) else "BT1_ENV_SMOKE_PREFLIGHT_STATIC_FAIL_CLOSED", "checks": checks, "checks_passed": sum(checks.values()), "checks_total": len(checks), "guard_returncode": guard.returncode, "guard_stdout": guard.stdout, "guard_stderr": guard.stderr, "simulator_resets": 0, "env_steps": 0, "provider_requests": 0, "outcome_fields_read": 0, "candidate_executions": 0, "automatic_retry": False}
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": result["status"], "checks": f"{result['checks_passed']}/{result['checks_total']}"}, sort_keys=True))
    return 0 if result["status"].endswith("EXECUTION_READY") else 1


if __name__ == "__main__":
    raise SystemExit(main())
