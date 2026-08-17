#!/usr/bin/env python3
"""G3 Task3 recovery v5: canonical runtime, byte-compatible frozen authority."""
from __future__ import annotations
import importlib.util, json, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]; V1=ROOT/"scripts/run_c3g_g3_source_library_task3_base.py"; AUTH=ROOT/"outputs/c3g_g3_source_library_expansion/preregistration/G3_SOURCE_LIBRARY_TASK3_BASE_V5_AUTHORIZATION.json"; OUT=ROOT/"outputs/c3g_g3_source_library_expansion/task3_base_collection_v5"; sys.path.insert(0,str(ROOT))
def main():
 a=json.loads(AUTH.read_text());
 if a.get("recovery_status")!="G3_SOURCE_LIBRARY_TASK3_BASE_V5_CANONICAL_RUNTIME_AUTHORIZED_ONCE": raise SystemExit("G3_TASK3_V5_AUTH_STATUS_INVALID")
 if OUT.exists(): raise SystemExit("G3_TASK3_V5_OUTPUT_NOT_FRESH")
 spec=importlib.util.spec_from_file_location("c3g_g3_task3_v1_frozen_v5",V1)
 if spec is None or spec.loader is None: raise SystemExit("G3_TASK3_V5_IMPORT_SPEC_FAILURE")
 m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); m.AUTHORIZATION=AUTH; m.OUT=OUT; m.T0=OUT/"G3_TASK3_BASE_COLLECTION_T0.json"; m.PROGRESS=OUT/"progress.json"; m.COMPLETION=OUT/"G3_TASK3_BASE_COLLECTION_COMPLETION.json"; m.FAILURE=OUT/"G3_TASK3_BASE_COLLECTION_FAILURE.json"; m.PARENTS=OUT/"screened_parents"; return int(m.main())
if __name__=="__main__": raise SystemExit(main())
