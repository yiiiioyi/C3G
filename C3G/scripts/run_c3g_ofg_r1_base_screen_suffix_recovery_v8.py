#!/usr/bin/env python3
"""Run the V8 OFG-R1 suffix with explicit Xvfb display bootstrap."""

from __future__ import annotations

import importlib.util
import os
from pathlib import Path

from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"
OUT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_suffix_recovery_v8"
AUTHORIZATION = CONTROL / "OFG_BASE_SCREEN_SUFFIX_RECOVERY_V8_AUTHORIZATION.json"
V7_RUNNER = ROOT / "scripts/run_c3g_ofg_r1_base_screen_suffix_recovery_v7.py"
V7_RUNNER_SHA256 = "481e1496d7a3ac0e62a4f22c0808cd7db0765e3801c87a3b4c424eeb39eb5eea"


def load_v7_module():
    if sha256_file(V7_RUNNER) != V7_RUNNER_SHA256:
        raise SystemExit("OFG_SUFFIX_V8_V7_RUNNER_IDENTITY_MISMATCH")
    spec = importlib.util.spec_from_file_location("c3g_ofg_suffix_v7_frozen", V7_RUNNER)
    if spec is None or spec.loader is None:
        raise SystemExit("OFG_SUFFIX_V8_V7_IMPORT_SPEC_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    if not os.environ.get("DISPLAY"):
        raise SystemExit("OFG_SUFFIX_V8_DISPLAY_BOOTSTRAP_REQUIRED")
    module = load_v7_module()
    module.OUT = OUT
    module.AUTHORIZATION = AUTHORIZATION
    return int(module.main())


if __name__ == "__main__":
    raise SystemExit(main())
