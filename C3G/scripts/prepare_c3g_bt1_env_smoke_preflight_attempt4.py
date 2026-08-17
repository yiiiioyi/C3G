#!/usr/bin/env python3
"""Prepare the new bounded BT1-S1 display-probe repair attempt."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_bt1_env_smoke_preflight"
PROTOCOL = OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT4_PROTOCOL.json"
AUTH = OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT4_AUTHORIZATION.json"
RESULT_ROOT = OUT / "attempt_4"
RUNNER = ROOT / "scripts/run_c3g_bt1_env_smoke_preflight_attempt4.py"
GATE = ROOT / "outputs/c3g_bt0_evidence_lock/BT0_GATE_CLAIM_DOWNGRADE.json"
TASK_PROTOCOL = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration/G3_SOURCE_LIBRARY_EXPANSION_PROTOCOL.json"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    if PROTOCOL.exists() or AUTH.exists() or RESULT_ROOT.exists():
        raise RuntimeError("BT1_ENV_SMOKE_ATTEMPT4_NOT_FRESH")
    gate = json.loads(GATE.read_text(encoding="utf-8"))
    task_protocol = json.loads(TASK_PROTOCOL.read_text(encoding="utf-8"))
    coordinate = task_protocol["source_support"]["task3"]["fixed_order"][0]
    protocol = {
        "schema_version": "c3g_bt1_env_smoke_preflight_attempt4_protocol_v1",
        "status": "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT4_PROTOCOL_READY",
        "repair_reason": "attempt3_xdpyinfo_binary_absent; use installed absolute /usr/bin/xset display query",
        "runner": str(RUNNER.relative_to(ROOT)), "runner_sha256": sha256_file(RUNNER),
        "output_root": str(RESULT_ROOT.relative_to(ROOT)),
        "canonical_python": "/home/yixiuhong/.conda/envs/pi0lerobot/bin/python",
        "canonical_runtime_root": "/home/yixiuhong/.conda/envs/pi0lerobot",
        "display": ":99", "display_probe": {"binary": "/usr/bin/xset", "argv": ["-display", ":99", "q"]},
        "required_environment": {"MUJOCO_GL": "glx", "PYOPENGL_PLATFORM": "glx", "LIBGL_ALWAYS_SOFTWARE": "1", "C3G_DEVICE": "cpu", "CUDA_VISIBLE_DEVICES": ""},
        "xvfb": {"binary": "/usr/bin/Xvfb", "screen": "1024x768x24", "nolisten_tcp": True},
        "simulator_check": {"suite": coordinate["suite"], "suite_task_index": coordinate["suite_task_index"], "episode_index": coordinate["episode_index"], "environment_seed": coordinate["environment_seed"], "exactly_one_reset": True, "outcome_fields_read": False},
        "provider_check": {"health_calls": 1, "identity_calls": 1, "fixed_probe_calls": 1, "outcome_fields_read": False},
        "forbidden": {"dependency_installation": True, "protocol_modification": True, "candidate_execution": True, "target_outcome_read": True, "automatic_retry": True, "task3_collection": True, "b3_formal": True, "oeta_formal": True, "new_selector": True},
        "upstream_gate_sha256": sha256_file(GATE), "upstream_gate_status": gate.get("status"), "task_protocol_sha256": sha256_file(TASK_PROTOCOL),
        "attempt1_failure_preserved": (OUT / "BT1_ENV_SMOKE_PREFLIGHT_STATIC_INDEPENDENT_VALIDATION.json").is_file(),
        "attempt2_failure_preserved": (OUT / "BT1_ENV_SMOKE_PREFLIGHT_ATTEMPT2_PREPARATION_FAILURE.json").is_file(),
        "attempt3_failure_preserved": (OUT / "attempt_3/BT1_ENV_SMOKE_PREFLIGHT_FAILURE.json").is_file(),
        "authorization_issued": False,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    tmp = PROTOCOL.with_name("." + PROTOCOL.name + ".tmp")
    tmp.write_text(json.dumps(protocol, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, PROTOCOL)
    print(json.dumps({"status": protocol["status"], "runner_sha256": protocol["runner_sha256"], "authorization_issued": False}, sort_keys=True))


if __name__ == "__main__":
    main()
