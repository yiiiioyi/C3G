#!/usr/bin/env python3
"""Independent static validation for BT1-S1 attempt 4 before authorization."""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_bt1_env_smoke_preflight"
PROTOCOL = OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT4_PROTOCOL.json"
RUNNER = ROOT / "scripts/run_c3g_bt1_env_smoke_preflight_attempt4.py"
TARGET = OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT4_STATIC_INDEPENDENT_VALIDATION.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    if TARGET.exists():
        raise SystemExit("BT1_ENV_SMOKE_ATTEMPT4_STATIC_NOT_FRESH")
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    source = RUNNER.read_text(encoding="utf-8")
    ast.parse(source, filename=str(RUNNER))
    spec = importlib.util.spec_from_file_location("bt1_attempt4_wrapper", RUNNER)
    module = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(module)
    transformed = module.transformed_source()
    ast.parse(transformed, filename="bt1_attempt4_transformed_runner.py")
    env = os.environ.copy(); env.pop("C3G_BT1_SMOKE_ROOT", None)
    guard = subprocess.run([protocol["canonical_python"], str(RUNNER)], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60, check=False)
    checks = {
        "protocol_ready": protocol.get("status") == "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT4_PROTOCOL_READY",
        "runner_hash_exact": protocol.get("runner_sha256") == sha256_file(RUNNER),
        "canonical_python_exists": Path(protocol["canonical_python"]).is_file(),
        "canonical_runtime_root_exists": Path(protocol["canonical_runtime_root"]).is_dir(),
        "xvfb_binary_exists": Path(protocol["xvfb"]["binary"]).is_file(),
        "xset_probe_exists_and_exact": protocol.get("display_probe") == {"binary": "/usr/bin/xset", "argv": ["-display", ":99", "q"]} and Path("/usr/bin/xset").is_file(),
        "required_env_exact": protocol.get("required_environment") == {"MUJOCO_GL": "glx", "PYOPENGL_PLATFORM": "glx", "LIBGL_ALWAYS_SOFTWARE": "1", "C3G_DEVICE": "cpu", "CUDA_VISIBLE_DEVICES": ""},
        "one_reset_scope": protocol.get("simulator_check", {}).get("exactly_one_reset") is True and protocol.get("simulator_check", {}).get("outcome_fields_read") is False,
        "one_provider_probe_scope": protocol.get("provider_check") == {"health_calls": 1, "identity_calls": 1, "fixed_probe_calls": 1, "outcome_fields_read": False},
        "forbidden_scope_exact": all(protocol.get("forbidden", {}).values()),
        "transformed_attempt4_paths": all(token in transformed for token in ("BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT4_PROTOCOL.json", "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT4_AUTHORIZATION.json", 'OUT / "attempt_4"')),
        "absolute_xset_used": '"/usr/bin/xset"' in transformed and '"xdpyinfo"' not in transformed,
        "no_candidate_or_formal_tokens": all(token not in transformed for token in ("c3g.candidates", "B3", "OETA", "Selector", "get_terminal_success")),
        "no_retry_literal": '"automatic_retry": False' in transformed,
        "explicit_root_guard": "BT1_ENV_SMOKE_PREFLIGHT_EXPLICIT_ROOT_REQUIRED" in transformed,
        "guard_fails_before_runtime": guard.returncode != 0 and "BT1_ENV_SMOKE_PREFLIGHT_EXPLICIT_ROOT_REQUIRED" in guard.stderr + guard.stdout,
        "fresh_result_root": not (ROOT / protocol["output_root"]).exists(),
        "all_previous_failures_preserved": all(protocol.get(key) is True for key in ("attempt1_failure_preserved", "attempt2_failure_preserved", "attempt3_failure_preserved")),
        "authorization_not_issued": protocol.get("authorization_issued") is False,
    }
    result = {"schema_version": "c3g_bt1_env_smoke_preflight_attempt4_static_validation_v1", "status": "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT4_STATIC_PASS_EXECUTION_READY" if all(checks.values()) else "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT4_STATIC_FAIL_CLOSED", "checks": checks, "checks_passed": sum(checks.values()), "checks_total": len(checks), "guard_returncode": guard.returncode, "guard_stdout": guard.stdout, "guard_stderr": guard.stderr, "simulator_resets": 0, "env_steps": 0, "provider_requests": 0, "outcome_fields_read": 0, "candidate_executions": 0, "automatic_retry": False}
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": result["status"], "checks": f"{result['checks_passed']}/{result['checks_total']}"}, sort_keys=True))
    return 0 if result["status"].endswith("EXECUTION_READY") else 1


if __name__ == "__main__":
    raise SystemExit(main())
