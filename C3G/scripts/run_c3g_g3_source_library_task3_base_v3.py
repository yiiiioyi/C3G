#!/usr/bin/env python3
"""Canonical-runtime recovery wrapper for frozen G3 Task3 Base collection."""
from __future__ import annotations
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
V1 = ROOT / "scripts/run_c3g_g3_source_library_task3_base.py"
AUTH = ROOT / "outputs/c3g_g3_source_library_expansion/preregistration/G3_SOURCE_LIBRARY_TASK3_BASE_V3_AUTHORIZATION.json"
OUT = ROOT / "outputs/c3g_g3_source_library_expansion/task3_base_collection_v3"
sys.path.insert(0, str(ROOT))

def main() -> int:
    auth = __import__("json").loads(AUTH.read_text())
    if auth.get("status") != "G3_SOURCE_LIBRARY_TASK3_BASE_V3_CANONICAL_RUNTIME_AUTHORIZED_ONCE": raise SystemExit("G3_TASK3_V3_AUTH_STATUS_INVALID")
    if OUT.exists(): raise SystemExit("G3_TASK3_V3_OUTPUT_NOT_FRESH")
    spec = importlib.util.spec_from_file_location("c3g_g3_task3_v1_frozen", V1)
    if spec is None or spec.loader is None: raise SystemExit("G3_TASK3_V3_IMPORT_SPEC_FAILURE")
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    module.AUTHORIZATION = AUTH
    module.OUT = OUT; module.T0 = OUT / "G3_TASK3_BASE_COLLECTION_T0.json"; module.PROGRESS = OUT / "progress.json"; module.COMPLETION = OUT / "G3_TASK3_BASE_COLLECTION_COMPLETION.json"; module.FAILURE = OUT / "G3_TASK3_BASE_COLLECTION_FAILURE.json"; module.PARENTS = OUT / "screened_parents"
    return int(module.main())

if __name__ == "__main__": raise SystemExit(main())
