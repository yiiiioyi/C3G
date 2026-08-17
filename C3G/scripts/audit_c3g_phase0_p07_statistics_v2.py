#!/usr/bin/env python3
"""Versioned repair of the P0-7 audit output contract.

The original P0-7 artifact and its failed validator are preserved.  This
wrapper reuses the already outcome-blind computation with a new output path so
that corrected K_eff and exploratory-isolation fields are published without
overwriting the failed record.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/audit_c3g_phase0_p07_statistics.py"
OUTPUT = ROOT / "outputs/c3g_phase0_followup_v1/P0_7_STATISTICAL_RESTATEMENT_V2.json"


def main() -> int:
    if OUTPUT.exists():
        raise SystemExit("P0_7_V2_OUTPUT_NOT_FRESH")
    spec = importlib.util.spec_from_file_location("p0_7_audit_v2_impl", SOURCE)
    if spec is None or spec.loader is None:
        raise SystemExit("P0_7_V2_SOURCE_LOAD_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.OUT = OUTPUT
    return int(module.main())


if __name__ == "__main__":
    raise SystemExit(main())
