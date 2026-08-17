#!/usr/bin/env python3
"""Outcome-aware but zero-execution P0-4 input-contract audit.

The task asks for a common recovery-set table and S-1/S-2 screening.  This
script checks whether the frozen historical artifacts actually contain the
required fields before attempting any fit; it fail-closes on missing fields.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_phase0_followup_v1/P0_4_RECOVERY_SET_AVAILABILITY_AUDIT.json"
SOURCES = {
    "R6_432": ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_t5_r6_full_432_execution_v1/P1_T5_V3_FORMAL_BRANCH_ROWS.jsonl",
    "S4_1296": ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1/p1_r6r2_s4_s6_formal_execution_v1/s4_formal_execution/P1_S4_FORMAL_BRANCH_ROWS.jsonl",
    "F5_300_plus_96": ROOT / "outputs/f5_task5_generator_family_evaluation/oc_geometry_only_branch_rows.jsonl",
    "F4_60": ROOT / "outputs/f4_task5_generator_go_no_go/F4_TASK5_BRANCH_ROWS.jsonl",
}

REQUIRED = {
    "parent_id": ("s3_parent_id", "source_parent_id", "parent_id", "parent_row"),
    "perturbation_type": ("perturbation_type",),
    "direction_sign": ("direction_sign",),
    "magnitude_m": ("magnitude_m", "intervention_duration"),
    "parent_geometry": ("geometry_fingerprint", "mapping_fingerprint", "treatment_fingerprint"),
    "contact_feature": ("contact_feature", "contact_events", "maximum_reached_stage", "failure_type"),
    "outcome": ("terminal_success",),
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def digest(value: object) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def atomic(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as h:
        json.dump(value, h, ensure_ascii=False, indent=2, sort_keys=True)
        h.write("\n")
        temp = Path(h.name)
    temp.replace(path)


def main() -> int:
    source_reports = {}
    for name, path in SOURCES.items():
        if not path.is_file():
            source_reports[name] = {"path": str(path.relative_to(ROOT)), "exists": False}
            continue
        rows = 0
        keys: set[str] = set()
        field_counts = {field: 0 for field in REQUIRED}
        samples = {}
        with path.open() as handle:
            for line in handle:
                if not line.strip():
                    continue
                row = json.loads(line)
                rows += 1
                keys.update(row)
                for field, alternatives in REQUIRED.items():
                    present = next((key for key in alternatives if key in row and row[key] is not None), None)
                    if present:
                        field_counts[field] += 1
                        samples.setdefault(field, present)
        source_reports[name] = {
            "path": str(path.relative_to(ROOT)), "exists": True, "rows": rows,
            "sha256": sha(path), "field_counts": field_counts, "field_presence_fraction": {k: v / rows if rows else 0.0 for k, v in field_counts.items()},
            "selected_field_aliases": samples,
            "all_required_fields_present": all(v == rows for v in field_counts.values()),
            "missing_required_fields": [k for k, v in field_counts.items() if v < rows],
        }
    common_complete = all(item.get("all_required_fields_present", False) for item in source_reports.values())
    report = {
        "schema_version": "c3g_phase0_p04_recovery_set_availability_v1",
        "status": "P0_4_UNIFIED_DATASET_CONTRACT_INCOMPLETE_FAIL_CLOSED" if not common_complete else "P0_4_INPUT_CONTRACT_COMPLETE_ANALYSIS_PENDING",
        "read_only": True,
        "zero_simulation": True,
        "simulator_started": False,
        "provider_requests": 0,
        "candidate_executions": 0,
        "target_outcome_reads": 0,
        "automatic_retry": False,
        "required_schema": REQUIRED,
        "sources": source_reports,
        "analysis": {
            "unified_dataset_built": False,
            "s1_amplitude_monotonicity_fit": "NOT_RUN_MISSING_COMMON_PERTURBATION_FIELDS",
            "s2_direction_residual_fit": "NOT_RUN_MISSING_COMMON_OBSERVABLE_RESIDUAL_VECTOR_AND_CONTACT_FEATURE_CONTRACT",
            "s1_vs_s2_decision": "UNRESOLVED",
            "reason": "R6/S4 contain perturbation vectors, but F4/F5 do not expose the same perturbation coordinate contract; none of the four frozen schemas exposes a common observable residual vector for cosine fitting.",
        },
        "decision": "Do not reduce Phase 2 scanning or claim S-1/S-2 separation. A versioned outcome-blind schema/adapter must be frozen before any further fit.",
    }
    report["report_sha256"] = digest(report)
    atomic(OUT, report)
    print(json.dumps({"status": report["status"], "common_complete": common_complete, "output": str(OUT.relative_to(ROOT))}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
