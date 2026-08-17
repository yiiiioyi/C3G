#!/usr/bin/env python3
"""Versioned recovery wrapper for the G3-A V5 completion validator."""

from __future__ import annotations

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "scripts/validate_c3g_g3_source_library_task3_base_v5_completion.py"
RESULT = ROOT / "outputs/c3g_g3_source_library_expansion/task3_base_collection_v5/G3_TASK3_BASE_COLLECTION_INDEPENDENT_VALIDATION_V2.json"


def main() -> int:
    spec = importlib.util.spec_from_file_location("g3_task3_v5_completion_validator_v1", SOURCE)
    if spec is None or spec.loader is None:
        raise SystemExit("G3_TASK3_V5_COMPLETION_VALIDATOR_V2_IMPORT_FAILURE")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.RESULT = RESULT
    return int(module.main())


if __name__ == "__main__":
    raise SystemExit(main())
