#!/usr/bin/env python3
"""Run the single authorized R0-T1 inventory-only re-execution."""

from __future__ import annotations

import importlib.util
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from c3g.utils.hashing import sha256_file


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
R1 = P1 / "p1_s3_s6_r0_r1_serialization_recovery_v1"
OUT = P1 / "p1_s3_s6_r0_r1_t1_reexecution_v1"
T0 = R1 / "P1_S3_S6_R0_R1_T0_EVIDENCE_LOCK.json"
DIAGNOSTIC = ROOT / "scripts/diagnose_c3g_p1_s3_s6_r0_closure.py"


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def main() -> int:
    t0 = json.loads(T0.read_text())
    if t0["status"] != "P1_S3_S6_R0_R1_T0_EVIDENCE_LOCK_PASS":
        raise SystemExit("P1_S3_S6_R0_R1_T0_NOT_PASS")
    if OUT.exists():
        raise SystemExit("P1_S3_S6_R0_R1_OUTPUT_NOT_FRESH")
    if (
        sha256_file(ROOT / "c3g/sim/libero_state.py")
        != t0["source_sha256"]["restore_implementation"]
        or sha256_file(ROOT / "c3g/sim/libero.py")
        != t0["source_sha256"]["exact_gate_implementation"]
        or sha256_file(ROOT / "c3g/experiments/c3g_p1_s3_parent.py")
        != t0["source_sha256"]["parent_adapter"]
    ):
        raise SystemExit("P1_S3_S6_R0_R1_PHYSICAL_OR_RESTORE_DRIFT")
    OUT.mkdir(parents=True)
    atomic_json(
        OUT / "P1_S3_S6_R0_R1_T1_EXECUTION_LOCK.json",
        {
            "schema_version": "c3g_p1_s3_s6_r0_r1_t1_execution_lock_v1",
            "status": "P1_S3_S6_R0_R1_T1_SINGLE_EXECUTION_STARTED",
            "started_at_utc": datetime.now(timezone.utc).isoformat(),
            "authorized_execution_count": 1,
            "root_cause_classification_authorized": False,
            "restore_repair_authorized": False,
            "formal_s4_authorized": False,
            "automatic_retry": False,
            "source_sha256": {
                "r1_t0": sha256_file(T0),
                "diagnostic": sha256_file(DIAGNOSTIC),
                "restore_implementation": sha256_file(
                    ROOT / "c3g/sim/libero_state.py"
                ),
                "exact_gate_implementation": sha256_file(
                    ROOT / "c3g/sim/libero.py"
                ),
                "parent_adapter": sha256_file(
                    ROOT / "c3g/experiments/c3g_p1_s3_parent.py"
                ),
            },
        },
    )
    spec = importlib.util.spec_from_file_location("r0_diagnostic", DIAGNOSTIC)
    if spec is None or spec.loader is None:
        raise SystemExit("P1_S3_S6_R0_R1_DIAGNOSTIC_IMPORT_FAIL")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.OUT = OUT
    module.ROWS = OUT / "P1_S3_S6_R0_R1_CLOSURE_FIELD_INVENTORY.jsonl"
    module.REPORT = OUT / "P1_S3_S6_R0_R1_FIELD_INVENTORY_REPORT.json"
    module.STAGES = OUT / "closure_stages"
    module.ROOT_CAUSE_CLASSIFICATION_AUTHORIZED = False
    return int(module.main())


if __name__ == "__main__":
    raise SystemExit(main())
