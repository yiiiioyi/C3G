#!/usr/bin/env python3
"""Run the V6 OFG-R1 Base-only suffix with the V5 task-local order fix."""

from __future__ import annotations

import importlib.util
from pathlib import Path

from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
CONTROL = ROOT / "outputs/c3g_ofg_r1_v1/t1_task_preregistration"
OUT = ROOT / "outputs/c3g_ofg_r1_v1/t1_base_screen_suffix_recovery_v6"
AUTHORIZATION = CONTROL / "OFG_BASE_SCREEN_SUFFIX_RECOVERY_V6_AUTHORIZATION.json"
V5_RUNNER = ROOT / "scripts/run_c3g_ofg_r1_base_screen_suffix_recovery_v5.py"
V5_RUNNER_SHA256 = "8b1288d2c6c38f1030a235596c765ea36f09e9816f3de43b58f3492d9b30d3a8"


def load_v5_module():
    if sha256_file(V5_RUNNER) != V5_RUNNER_SHA256:
        raise SystemExit("OFG_SUFFIX_V6_V5_RUNNER_IDENTITY_MISMATCH")
    spec = importlib.util.spec_from_file_location("c3g_ofg_suffix_v5_frozen", V5_RUNNER)
    if spec is None or spec.loader is None:
        raise SystemExit("OFG_SUFFIX_V6_V5_IMPORT_SPEC_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    module = load_v5_module()
    module.OUT = OUT
    module.AUTHORIZATION = AUTHORIZATION
    return int(module.main())


if __name__ == "__main__":
    raise SystemExit(main())
