#!/usr/bin/env python3
"""Re-run Phase-0 diagnostics after fixing the G2 registry key contract."""

from __future__ import annotations

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "scripts/run_c3g_phase0_diagnostics_v1.py"
OUT = ROOT / "outputs/c3g_phase0_diagnostics_v2"


def main() -> int:
    spec = importlib.util.spec_from_file_location("phase0_v1", V1)
    if spec is None or spec.loader is None:
        raise RuntimeError("PHASE0_V2_IMPORT_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.OUT = OUT
    return module.main()


if __name__ == "__main__":
    raise SystemExit(main())
