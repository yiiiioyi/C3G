#!/usr/bin/env python3
"""Versioned recovery wrapper for post-execution source identity validation V3."""

from __future__ import annotations

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/validate_c3g_g3_source_library_expansion_postexecution_v2.py"
RESULT = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration/G3_SOURCE_LIBRARY_EXPANSION_POSTEXECUTION_IDENTITY_VALIDATION_V3.json"


def main() -> int:
    spec = importlib.util.spec_from_file_location("g3_source_postexecution_validator_v3", SOURCE)
    if spec is None or spec.loader is None:
        raise SystemExit("G3_SOURCE_POSTEXECUTION_V3_IMPORT_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.OUT = RESULT
    return int(module.main())


if __name__ == "__main__":
    raise SystemExit(main())
