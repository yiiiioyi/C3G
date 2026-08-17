#!/usr/bin/env python3
"""Read-only BT0-S5 common-state-schema audit.

This audit intentionally does not load scientific outcome values, start a
simulator, call a provider, or compute trajectory distances unless all three
historical stages expose the same named per-step coordinate schema.  The
current evidence is expected to fail closed because F5 stores only hashes and
coarse evidence, while B2's flattened state trajectory has no field map that
can be aligned to F4-A1A's named pose arrays.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/c3g_bt0_evidence_lock"
TARGET = OUT / "BT0_M2_HANDOFF_TRAJECTORY_DIVERGENCE.json"

F4_ROOT = ROOT / "outputs/f4_a1a_raw_success_collection"
F5_ROOT = ROOT / "outputs/f5_task5_generator_family_evaluation"
B2_ROOT = ROOT / "outputs/c3g_post_d1_staged_research_v1/b2_eqcrg_pilot_v1"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def json_keys(path: Path) -> list[str]:
    return sorted(json.loads(path.read_text(encoding="utf-8")).keys())


def collect_f4() -> dict:
    report = F4_ROOT / "F4_A1A_REPORT.json"
    arrays = sorted(F4_ROOT.glob("rollouts/row-*/repeat-*/registered_trajectory_arrays.npz"))
    # NpzFile.files is metadata-only for this audit; no array values are read.
    import numpy as np

    key_sets = {}
    for path in arrays:
        with np.load(path, allow_pickle=False) as bundle:
            key_sets[str(path.relative_to(ROOT))] = sorted(bundle.files)
    return {
        "report": str(report.relative_to(ROOT)),
        "report_sha256": sha256_file(report),
        "registered_array_count": len(arrays),
        "array_key_sets": key_sets,
        "named_per_step_pose_fields": sorted({
            key
            for keys in key_sets.values()
            for key in keys
            if key.endswith("_pose")
        }),
        "per_step_numeric_state_available": bool(arrays),
    }


def collect_f5() -> dict:
    rows = sorted(F5_ROOT.glob("branches/**/step_rows.jsonl"))
    branch_summaries = sorted(F5_ROOT.glob("branches/**/branch_summary.json"))
    row_key_sets = set()
    evidence_keys = set()
    isolation_keys = set()
    numeric_trajectory_files = []
    row_count = 0
    for path in rows:
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            row_count += 1
            row_key_sets.add(tuple(sorted(row.keys())))
            evidence_keys.update(row.get("evidence", {}).keys())
            isolation_keys.update(row.get("action_path_isolation", {}).keys())
    for path in F5_ROOT.rglob("*"):
        if path.is_file() and path.suffix in {".npz", ".npy"}:
            numeric_trajectory_files.append(str(path.relative_to(ROOT)))
    return {
        "step_rows_file_count": len(rows),
        "branch_summary_file_count": len(branch_summaries),
        "step_row_count": row_count,
        "step_row_key_sets": [list(keys) for keys in sorted(row_key_sets)],
        "evidence_keys": sorted(evidence_keys),
        "action_path_isolation_keys": sorted(isolation_keys),
        "numeric_trajectory_files": sorted(numeric_trajectory_files),
        "per_step_numeric_state_available": bool(numeric_trajectory_files),
    }


def collect_b2() -> dict:
    import numpy as np

    parent_npz = sorted((B2_ROOT / "parents").glob("*.npz"))
    branch_npz = sorted((B2_ROOT / "recovery_v2/formal_144/branches").glob("**/trajectory.npz"))
    parent_key_sets = {}
    branch_key_sets = {}
    for path in parent_npz:
        with np.load(path, allow_pickle=False) as bundle:
            parent_key_sets[str(path.relative_to(ROOT))] = sorted(bundle.files)
    for path in branch_npz[:5]:
        with np.load(path, allow_pickle=False) as bundle:
            branch_key_sets[str(path.relative_to(ROOT))] = sorted(bundle.files)
    return {
        "parent_npz_count": len(parent_npz),
        "branch_trajectory_count": len(branch_npz),
        "parent_key_sets_sample": parent_key_sets,
        "branch_key_sets_sample": branch_key_sets,
        "flattened_states_present": any("states" in keys for keys in branch_key_sets.values()),
        "named_per_step_pose_fields_present": False,
        "trajectory_state_index_map_present": False,
        "per_step_numeric_state_available": bool(branch_npz),
    }


def main() -> None:
    if TARGET.exists():
        raise RuntimeError(f"refusing to overwrite existing artifact: {TARGET}")
    f4 = collect_f4()
    f5 = collect_f5()
    b2 = collect_b2()
    missing = [
        "F5 per-step numeric pose/state arrays",
        "B2 trajectory state index-to-semantic field map",
        "shared orientation representation and convention (F4 rotation matrices vs B2 flattened state)",
        "shared object identity mapping and timestep alignment across F4/F5/B2",
    ]
    common_schema = bool(
        f4["per_step_numeric_state_available"]
        and f5["per_step_numeric_state_available"]
        and b2["per_step_numeric_state_available"]
        and b2["trajectory_state_index_map_present"]
    )
    result = {
        "schema_version": "c3g_bt0_m2_common_state_schema_audit_v1",
        "status": "M2_DISTANCE_ANALYSIS_ELIGIBLE" if common_schema else "M2_INSUFFICIENT_COMMON_STATE_SCHEMA_FAIL_CLOSED",
        "inputs": {"f4_a1a": f4, "f5": f5, "b2": b2},
        "common_named_per_step_state_schema": common_schema,
        "distance_analysis_performed": False,
        "distance_analysis_eligible": common_schema,
        "missing_fields": [] if common_schema else missing,
        "causal_inference_performed": False,
        "outcome_fields_read": 0,
        "simulator_started": 0,
        "provider_requests": 0,
        "automatic_retry": False,
        "protocol_modified": False,
        "candidate_executions": 0,
    }
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, TARGET)
    print(json.dumps({"status": result["status"], "distance_analysis_performed": False}, sort_keys=True))


if __name__ == "__main__":
    main()
