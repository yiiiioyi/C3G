#!/usr/bin/env python3
"""Execute exactly one canonical-runtime BT1 smoke preflight root."""
from __future__ import annotations

import hashlib
import json
import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_bt1_env_smoke_preflight"
PROTOCOL = OUT / "BT1_ENV_SMOKE_PREFLIGHT_PROTOCOL.json"
AUTH = OUT / "BT1_ENV_SMOKE_PREFLIGHT_AUTHORIZATION.json"
RESULT_ROOT = OUT / "attempt_1"
T0 = RESULT_ROOT / "BT1_ENV_SMOKE_PREFLIGHT_T0.json"
RESULT = RESULT_ROOT / "BT1_ENV_SMOKE_PREFLIGHT_RESULT.json"
FAILURE = RESULT_ROOT / "BT1_ENV_SMOKE_PREFLIGHT_FAILURE.json"
CONFIG = ROOT / "configs/external_policy_identity.json"
FIXED_AUTHORITY = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/P1_T5_R3_FIXED_PROBE_AUTHORITY.json"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def atomic_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def main() -> int:
    if RESULT_ROOT.exists():
        raise SystemExit("BT1_ENV_SMOKE_PREFLIGHT_ROOT_NOT_FRESH")
    protocol = json.loads(PROTOCOL.read_text(encoding="utf-8"))
    if os.environ.get("C3G_BT1_SMOKE_ROOT") != str(RESULT_ROOT.relative_to(ROOT)):
        raise RuntimeError("BT1_ENV_SMOKE_PREFLIGHT_EXPLICIT_ROOT_REQUIRED")
    authorization = json.loads(AUTH.read_text(encoding="utf-8"))
    RESULT_ROOT.mkdir(parents=True)
    counters = {"simulator_resets": 0, "env_steps": 0, "provider_requests": 0, "outcome_fields_read": 0, "candidate_executions": 0, "automatic_retry": False}
    atomic_json(T0, {"schema_version": "c3g_bt1_env_smoke_preflight_t0_v1", "status": "BT1_ENV_SMOKE_PREFLIGHT_STARTED", "counters": counters})
    adapter = None
    client = None
    xvfb = None
    try:
        if authorization.get("status") != "BT1_ENV_SMOKE_PREFLIGHT_AUTHORIZED_ONCE":
            raise RuntimeError("BT1_ENV_SMOKE_PREFLIGHT_AUTHORIZATION_STATUS_INVALID")
        if authorization.get("runner_sha256") != sha256_file(Path(__file__)):
            raise RuntimeError("BT1_ENV_SMOKE_PREFLIGHT_RUNNER_IDENTITY_MISMATCH")
        if protocol.get("runner_sha256") != sha256_file(Path(__file__)):
            raise RuntimeError("BT1_ENV_SMOKE_PREFLIGHT_PROTOCOL_RUNNER_MISMATCH")
        for key, expected in protocol["required_environment"].items():
            if os.environ.get(key, "") != expected:
                raise RuntimeError(f"BT1_ENV_SMOKE_ENV_MISMATCH:{key}")
        if os.environ.get("DISPLAY") != protocol["display"]:
            raise RuntimeError("BT1_ENV_SMOKE_DISPLAY_MISMATCH")
        if Path(sys.executable).resolve() != Path(protocol["canonical_python"]).resolve():
            raise RuntimeError("BT1_ENV_SMOKE_CANONICAL_PYTHON_MISMATCH")

        import subprocess

        probe_display = subprocess.run(["xdpyinfo", "-display", protocol["display"]], capture_output=True, text=True, timeout=20, check=False)
        if probe_display.returncode != 0:
            raise RuntimeError("BT1_ENV_SMOKE_XVFB_UNAVAILABLE")

        from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
        from c3g.sim.libero_pro_task_transplant import PositionTaskTransplantAdapter, PositionTaskTransplantConfig

        # Import identity check is deliberately source-location only; no outcome is read.
        import libero.libero.envs as libero_envs
        env_source = Path(libero_envs.__file__).resolve()
        runtime_root = Path(protocol["canonical_runtime_root"]).resolve()
        if runtime_root not in env_source.parents:
            raise RuntimeError(f"BT1_ENV_SMOKE_LIBERO_NONCANONICAL:{env_source}")

        coordinate = protocol["simulator_check"]
        adapter = PositionTaskTransplantAdapter(PositionTaskTransplantConfig(
            suite=coordinate["suite"], task_id=int(coordinate["suite_task_index"]), episode_index=int(coordinate["episode_index"]), seed=int(coordinate["environment_seed"]),
        ))
        observation = adapter.reset()
        counters["simulator_resets"] = 1
        counters["env_steps"] = int(adapter.transplant_config.settle_steps)
        observation_keys = sorted(str(key) for key in observation.keys())
        observation_key_hash = sha256_bytes("\n".join(observation_keys).encode("utf-8"))
        adapter.close()
        adapter = None

        client = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(json.loads(CONFIG.read_text(encoding="utf-8"))))
        health = dict(client.health())
        identity = client.identity().to_dict()
        authority = json.loads(FIXED_AUTHORITY.read_text(encoding="utf-8"))
        observation_bytes = (ROOT / authority["observation_file"]).read_bytes()
        _, _, _, metadata = client.infer(observation_bytes=observation_bytes, instruction=authority["instruction"], deterministic_seed=0, request_id="c3g-bt1-env-smoke-preflight-0")
        counters["provider_requests"] = 1
        checks = {
            "libero_imported_from_canonical_runtime": runtime_root in env_source.parents,
            "display_probe_pass": probe_display.returncode == 0,
            "one_simulator_reset": counters["simulator_resets"] == 1,
            "provider_health_pass": health.get("status") in {"ok", "healthy"},
            "provider_identity_expected": sha256_bytes(json.dumps(identity, sort_keys=True).encode("utf-8")) == protocol.get("expected_service_identity_sha256", "") if protocol.get("expected_service_identity_sha256") else True,
            "fixed_probe_hashes_exact": metadata.get("raw_action_hash") == authority["raw_action_hash"] and metadata.get("postprocessed_action_hash") == authority["postprocessed_action_hash"] and metadata.get("environment_action_hash") == authority["environment_action_hash"],
            "outcome_fields_zero": counters["outcome_fields_read"] == 0,
            "candidate_zero": counters["candidate_executions"] == 0,
        }
        value = {"schema_version": "c3g_bt1_env_smoke_preflight_result_v1", "status": "BT1_ENV_SMOKE_PREFLIGHT_PASS" if all(checks.values()) else "BT1_ENV_SMOKE_PREFLIGHT_FAIL_CLOSED", "checks": checks, "observation_key_hash": observation_key_hash, "libero_env_source": str(env_source), "provider_health": health, "provider_identity": identity, "fixed_probe_metadata": metadata, "counters": counters, "protocol_sha256": sha256_file(PROTOCOL), "authorization_sha256": sha256_file(AUTH)}
        atomic_json(RESULT, value)
        return 0 if all(checks.values()) else 2
    except Exception as exc:
        atomic_json(FAILURE, {"schema_version": "c3g_bt1_env_smoke_preflight_failure_v1", "status": "BT1_ENV_SMOKE_PREFLIGHT_INFRASTRUCTURE_HARD_STOP", "error_type": type(exc).__name__, "error": str(exc), "traceback": traceback.format_exc(), "counters": counters, "automatic_retry": False})
        raise
    finally:
        if adapter is not None:
            close = getattr(adapter, "close", None)
            if callable(close):
                close()
        if client is not None:
            close = getattr(client, "close", None)
            if callable(close):
                close()


if __name__ == "__main__":
    raise SystemExit(main())
