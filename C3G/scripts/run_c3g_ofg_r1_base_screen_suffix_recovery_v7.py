#!/usr/bin/env python3
"""Run the V7 OFG-R1 suffix with frozen GLX and guarded client cleanup."""

from __future__ import annotations

import importlib.util
import os
import types
from pathlib import Path

from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"
OUT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_suffix_recovery_v7"
AUTHORIZATION = CONTROL / "OFG_BASE_SCREEN_SUFFIX_RECOVERY_V7_AUTHORIZATION.json"
V4_RUNNER = ROOT / "scripts/run_c3g_ofg_r1_base_screen_suffix_recovery_v4.py"
V4_RUNNER_SHA256 = "36d5da8ab2ff236ba2ad7922294ef636e1a02c4b0da581d307f4652898fe6005"
V5_RUNNER = ROOT / "scripts/run_c3g_ofg_r1_base_screen_suffix_recovery_v5.py"
V5_RUNNER_SHA256 = "8b1288d2c6c38f1030a235596c765ea36f09e9816f3de43b58f3492d9b30d3a8"
CLIENT_CLOSE_LITERAL = "            client.close()"
CLIENT_CLOSE_GUARDED = (
    "            close_client = getattr(client, \"close\", None)\n"
    "            if callable(close_client):\n"
    "                close_client()"
)
REQUIRED_ENVIRONMENT = {
    "MUJOCO_GL": "glx",
    "PYOPENGL_PLATFORM": "glx",
    "LIBGL_ALWAYS_SOFTWARE": "1",
    "C3G_DEVICE": "cpu",
    "CUDA_VISIBLE_DEVICES": "",
}


def load_v5_module():
    if sha256_file(V5_RUNNER) != V5_RUNNER_SHA256:
        raise SystemExit("OFG_SUFFIX_V7_V5_RUNNER_IDENTITY_MISMATCH")
    spec = importlib.util.spec_from_file_location("c3g_ofg_suffix_v5_frozen", V5_RUNNER)
    if spec is None or spec.loader is None:
        raise SystemExit("OFG_SUFFIX_V7_V5_IMPORT_SPEC_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_v4_with_guarded_cleanup():
    if sha256_file(V4_RUNNER) != V4_RUNNER_SHA256:
        raise SystemExit("OFG_SUFFIX_V7_V4_RUNNER_IDENTITY_MISMATCH")
    source = V4_RUNNER.read_text()
    if source.count(CLIENT_CLOSE_LITERAL) != 1:
        raise SystemExit("OFG_SUFFIX_V7_CLIENT_CLOSE_TARGET_NOT_UNIQUE")
    source = source.replace(CLIENT_CLOSE_LITERAL, CLIENT_CLOSE_GUARDED)
    module = types.ModuleType("c3g_ofg_suffix_v4_guarded_cleanup")
    module.__dict__.update(
        {
            "__file__": str(V4_RUNNER),
            "__name__": "c3g_ofg_suffix_v4_guarded_cleanup",
            "__package__": None,
        }
    )
    exec(compile(source, str(V4_RUNNER), "exec"), module.__dict__)
    return module


def main() -> int:
    mismatches = {
        key: {"expected": value, "actual": os.environ.get(key)}
        for key, value in REQUIRED_ENVIRONMENT.items()
        if os.environ.get(key) != value
    }
    if mismatches:
        raise SystemExit(f"OFG_SUFFIX_V7_FROZEN_RENDER_ENVIRONMENT_MISMATCH:{mismatches}")
    module = load_v5_module()
    module.OUT = OUT
    module.AUTHORIZATION = AUTHORIZATION
    module.load_v4_module = load_v4_with_guarded_cleanup
    return int(module.main())


if __name__ == "__main__":
    raise SystemExit(main())
