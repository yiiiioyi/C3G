#!/usr/bin/env python3
"""Execute the single authorized R4 field-level closure diagnosis."""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from c3g.utils.hashing import sha256_file, sha256_json


ROOT = Path(__file__).resolve().parents[1]
P1 = ROOT / "outputs/c3g_p1_task_perturbation_feasibility_v1"
OUT = P1 / "p1_s3_s6_r4_exact_closure_diagnosis_v1"
T0 = OUT / "P1_S3_S6_R4_T0_EVIDENCE_LOCK.json"
LOCK = OUT / "P1_S3_S6_R4_SINGLE_RUN_LOCK.json"
ROWS = OUT / "P1_S3_S6_R4_FIELD_ROWS.jsonl"
INVENTORY = OUT / "P1_S3_S6_R4_FIELD_INVENTORY.json"
PROBES = OUT / "P1_S3_S6_R4_PROBE_EVIDENCE.json"
REPORT_MD = OUT / "P1_S3_S6_R4_REPORT.md"
LOG = OUT / "P1_S3_S6_R4_EXECUTION.log"
MANIFEST = OUT / "P1_S3_S6_R4_MANIFEST.json"
STAGES = OUT / "closure_stages"
DIAGNOSTIC = ROOT / "scripts/diagnose_c3g_p1_s3_s6_r0_closure.py"
R0_T0 = (
    P1
    / "p1_s3_s6_r0_exact_closure_recovery_v1"
    / "P1_S3_S6_R0_T0_EVIDENCE_LOCK.json"
)


def load(path: Path) -> dict:
    return json.loads(path.read_text())


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        json.dump(value, handle, indent=2, sort_keys=True)
        handle.write("\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_jsonl(path: Path, values: list[dict]) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        for value in values:
            handle.write(json.dumps(value, sort_keys=True) + "\n")
        temporary = Path(handle.name)
    temporary.replace(path)


def atomic_text(path: Path, value: str) -> None:
    with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False) as handle:
        handle.write(value)
        temporary = Path(handle.name)
    temporary.replace(path)


class Tee:
    def __init__(self, stream, handle):
        self.stream = stream
        self.handle = handle

    def write(self, value):
        self.stream.write(value)
        self.handle.write(value)
        self.handle.flush()
        return len(value)

    def flush(self):
        self.stream.flush()
        self.handle.flush()


def main() -> int:
    if load(T0)["status"] != "P1_S3_S6_R4_T0_EVIDENCE_LOCK_PASS":
        raise SystemExit("P1_S3_S6_R4_T0_NOT_PASS")
    existing = [
        path
        for path in OUT.iterdir()
        if path.name != T0.name
    ]
    if existing:
        raise SystemExit("P1_S3_S6_R4_OUTPUT_NOT_FRESH")
    if os.environ.get("C3G_DEVICE") != "cpu" or os.environ.get(
        "CUDA_VISIBLE_DEVICES"
    ) != "":
        raise SystemExit("P1_S3_S6_R4_CPU_GUARD_FAIL")
    t0 = load(T0)
    if (
        sha256_file(DIAGNOSTIC) != t0["source_sha256"]["serialization_patch"]
        or sha256_file(ROOT / "c3g/sim/libero_state.py")
        != t0["source_sha256"]["restore_implementation"]
        or sha256_file(ROOT / "c3g/sim/libero.py")
        != t0["source_sha256"]["exact_gate_implementation"]
        or sha256_file(ROOT / "c3g/experiments/c3g_p1_s3_parent.py")
        != t0["source_sha256"]["parent_adapter"]
    ):
        raise SystemExit("P1_S3_S6_R4_AUTHORITY_DRIFT_BLOCKED")
    atomic_json(
        LOCK,
        {
            "schema_version": "c3g_p1_s3_s6_r4_single_run_lock_v1",
            "status": "P1_S3_S6_R4_SINGLE_RUN_STARTED",
            "started_at_utc": datetime.now(timezone.utc).isoformat(),
            "execution_count": 1,
            "parent_id": "P1S3P-046",
            "probe_order": [
                "A_s3_authoritative_snapshot",
                "B_s3_validation_restored_closure",
                "C_s4_reconstruction_input_closure",
                "D_perturbation_applied_expected_closure",
                "E_s4_expected_closure_authority",
                "F_post_restore_captured_closure",
                "G_corresponding_observation_identity",
            ],
            "field_traversal_order": "stage_order_then_sorted_union_field_path",
            "canonical_serializer": "diagnostic_json_value_numpy_integer_to_python_int",
            "automatic_retry": False,
            "root_cause_classification_authorized_in_r4": False,
            "source_sha256": {
                "t0": sha256_file(T0),
                "diagnostic": sha256_file(DIAGNOSTIC),
                "r0_t0": sha256_file(R0_T0),
                "runner": sha256_file(Path(__file__)),
            },
        },
    )
    spec = importlib.util.spec_from_file_location("r4_diagnostic", DIAGNOSTIC)
    if spec is None or spec.loader is None:
        raise SystemExit("P1_S3_S6_R4_DIAGNOSTIC_IMPORT_FAIL")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.OUT = OUT
    module.T0 = R0_T0
    module.ROWS = ROWS
    module.REPORT = INVENTORY
    module.STAGES = STAGES
    module.ROOT_CAUSE_CLASSIFICATION_AUTHORIZED = False

    log_temporary = OUT / ".P1_S3_S6_R4_EXECUTION.log.tmp"
    with log_temporary.open("w") as log_handle:
        old_stdout, old_stderr = sys.stdout, sys.stderr
        sys.stdout = Tee(old_stdout, log_handle)
        sys.stderr = Tee(old_stderr, log_handle)
        try:
            result = int(module.main())
        finally:
            sys.stdout = old_stdout
            sys.stderr = old_stderr
    log_temporary.replace(LOG)
    if result != 0:
        return result

    raw_rows = rows(ROWS)
    normalized = []
    for row in raw_rows:
        value = dict(row)
        value["field_path"] = value["key_path"]
        value["expected_source"] = "P1S3P-046 S3 authoritative snapshot"
        value["actual_source"] = value["stage"]
        value["restore_assignment_stage"] = value["assignment_order"]
        core = {key: item for key, item in value.items() if key != "row_sha256"}
        value["row_sha256"] = sha256_json(core)
        normalized.append(value)
    atomic_jsonl(ROWS, normalized)

    inventory = load(INVENTORY)
    categories = defaultdict(Counter)
    totals = Counter()
    for row in normalized:
        exact = bool(row["bytes_exact"])
        missing = row["expected_present"] and not row["actual_present"]
        unexpected = row["actual_present"] and not row["expected_present"]
        dtype_mismatch = (
            row["expected_present"]
            and row["actual_present"]
            and not row["dtype_exact"]
        )
        shape_mismatch = (
            row["expected_present"]
            and row["actual_present"]
            and not row["shape_exact"]
        )
        byte_mismatch = (
            row["expected_present"]
            and row["actual_present"]
            and not row["bytes_exact"]
        )
        for name, flag in (
            ("exact_fields", exact),
            ("mismatching_fields", not exact),
            ("missing_fields", missing),
            ("unexpected_fields", unexpected),
            ("dtype_mismatches", dtype_mismatch),
            ("shape_mismatches", shape_mismatch),
            ("byte_mismatches", byte_mismatch),
        ):
            totals[name] += int(flag)
            categories[row["category"]][name] += int(flag)
        totals["total_fields"] += 1
        categories[row["category"]]["total_fields"] += 1
    inventory.update(
        {
            "schema_version": "c3g_p1_s3_s6_r4_field_inventory_v1",
            "status": "P1_S3_S6_R4_FIELD_INVENTORY_COMPLETE",
            "root_cause_classification": "NOT_GENERATED_IN_R4",
            "counts": dict(totals),
            "category_counts": {
                key: dict(value) for key, value in sorted(categories.items())
            },
            "field_inventory_file": str(ROWS.relative_to(ROOT)),
            "field_inventory_sha256": sha256_file(ROWS),
            "execution_count": 1,
        }
    )
    inventory.pop("report_sha256", None)
    inventory["inventory_sha256"] = sha256_json(inventory)
    atomic_json(INVENTORY, inventory)

    stage = inventory["stage_summaries"]
    probes = {
        "schema_version": "c3g_p1_s3_s6_r4_probe_evidence_v1",
        "status": "P1_S3_S6_R4_PROBE_EVIDENCE_COMPLETE",
        "parent_id": "P1S3P-046",
        "probes": {
            "A": stage["s3_authoritative_snapshot"],
            "B": stage["s3_validation_restore_closure"],
            "C": stage["s4_reconstruction_pre_base_closure"],
            "D": stage["s4_perturbation_applied_closure"],
            "E": stage["s4_expected_closure_authority"],
            "F": stage["s4_actual_reconstructed_closure"],
            "G": {
                "authority_observation_sha256": inventory[
                    "authority_observation_sha256"
                ],
                "stage_observation_sha256": {
                    key: value["observation_sha256"]
                    for key, value in stage.items()
                    if value["observation_sha256"] is not None
                },
            },
        },
        "formal_actual_probe_hashes": inventory[
            "formal_actual_probe_hashes"
        ],
        "formal_actual_deterministic": inventory[
            "formal_actual_deterministic"
        ],
        "runtime_identity_exact": inventory["runtime_identity_exact"],
        "simulator_resets": 4,
        "reconstruction_env_steps": inventory["reconstruction_env_steps"],
        "formal_rollout_env_steps": 0,
        "provider_inferences": 0,
        "candidate_executions": 0,
        "outcome_reads": 0,
    }
    probes["probe_evidence_sha256"] = sha256_json(probes)
    atomic_json(PROBES, probes)

    count = inventory["counts"]
    markdown = "\n".join(
        [
            "# C3G-P1-S3-S6-R4 Field-Level Closure Diagnosis",
            "",
            "- Parent: `P1S3P-046`",
            "- Execution count: `1`",
            "- Root-cause classification: `NOT_GENERATED_IN_R4`",
            f"- Total field rows: `{count['total_fields']}`",
            f"- Exact rows: `{count['exact_fields']}`",
            f"- Mismatching rows: `{count['mismatching_fields']}`",
            f"- Missing rows: `{count['missing_fields']}`",
            f"- Unexpected rows: `{count['unexpected_fields']}`",
            f"- Dtype mismatches: `{count['dtype_mismatches']}`",
            f"- Shape mismatches: `{count['shape_mismatches']}`",
            f"- Byte mismatches: `{count['byte_mismatches']}`",
            "",
            "The complete field inventory is in "
            "`P1_S3_S6_R4_FIELD_ROWS.jsonl`. R4 does not classify root cause.",
            "",
        ]
    )
    atomic_text(REPORT_MD, markdown)

    registered = [
        T0,
        LOCK,
        ROWS,
        INVENTORY,
        PROBES,
        REPORT_MD,
        LOG,
        *sorted(STAGES.glob("*.npz")),
    ]
    manifest = {
        "schema_version": "c3g_p1_s3_s6_r4_manifest_v1",
        "status": "P1_S3_S6_R4_ATOMIC_PUBLICATION_COMPLETE",
        "parent_id": "P1S3P-046",
        "execution_count": 1,
        "files": [
            {
                "path": str(path.relative_to(ROOT)),
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
            }
            for path in registered
        ],
        "automatic_retry": False,
        "root_cause_classification_generated": False,
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    atomic_json(MANIFEST, manifest)
    print("P1_S3_S6_R4_FIELD_INVENTORY_COMPLETE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
