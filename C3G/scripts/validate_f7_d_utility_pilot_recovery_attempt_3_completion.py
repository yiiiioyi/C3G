#!/usr/bin/env python3
"""Independent read-only validation of all 180 F7-D attempt-3 branches."""
import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f7_d_counterfactual_utility_graph_pilot_v1"
RUN = OUT / "recovery_attempt_3"
TARGET = RUN / "F7_D_PILOT_RECOVERY_ATTEMPT_3_COMPLETION_INDEPENDENT_VALIDATION.json"

from c3g.sim.libero_state import LiberoStateClosure


def canon(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def jh(value):
    return hashlib.sha256(canon(value)).hexdigest()


def fh(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def lines(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def main():
    if TARGET.exists():
        raise RuntimeError("completion validation exists")
    completion_path = RUN / "F7_D_PILOT_RECOVERY_ATTEMPT_3_COMPLETION.json"
    rows_path = RUN / "F7_D_PILOT_RECOVERY_ATTEMPT_3_BRANCH_ROWS.jsonl"
    completion = load(completion_path)
    rows = lines(rows_path)
    protocol = load(OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_3_PROTOCOL.json")
    t0 = load(OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_3_EXECUTION_T0_V2.json")
    selection = load(OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_2_SELECTION.json")["pairs"]
    mapping = lines(OUT / "F7_D_PILOT_RECOVERY_ATTEMPT_2_MAPPING.jsonl")
    expected = {
        (pair["canonical_row"], pair["family_id"], pair["candidate_index"], fraction, repeat)
        for pair in selection
        for fraction in (0.1, 0.25, 0.5, 0.75, 1.0)
        for repeat in range(3)
    }
    observed = {
        (row["canonical_row"], row["family_id"], row["candidate_index"], float(row["handoff_fraction"]), row["repeat"])
        for row in rows
    }
    branch_checks = []
    outcome_groups = defaultdict(list)
    required_evidence = {
        "object_attributed_collision_pairs",
        "drop_slip_event",
        "maximum_reached_stage",
        "bowl_vertical_displacement_from_initial",
    }
    for row in rows:
        fraction = float(row["handoff_fraction"])
        slug = {"OBJECT_CENTRIC_GEOMETRY_K8": "oc", "OLD_TEMPORAL_RESIDUAL_K8": "residual"}[row["family_id"]]
        branch = RUN / f"branches/fraction-{int(round(fraction * 100)):03d}/branches/{slug}/row-{row['canonical_row']:02d}/candidate-{row['candidate_index']:02d}/repeat-{row['repeat']}"
        summary = load(branch / "branch_summary.json")
        metadata = load(branch / "handoff_snapshot_metadata.json")
        manifest = load(branch / "branch_manifest.json")
        steps = lines(branch / "step_rows.jsonl")
        providers = lines(branch / "provider_rows.jsonl")
        with np.load(branch / "handoff_snapshot.npz", allow_pickle=False) as archive:
            payload = {key: np.asarray(archive[key]).copy() for key in archive.files}
        closure = LiberoStateClosure.from_payload(payload)
        files = {
            path.name: fh(path)
            for path in branch.iterdir()
            if path.is_file() and path.name != "branch_manifest.json"
        }
        request_token = f"f7d-recovery-attempt-3-fraction-{int(round(fraction * 100)):03d}"
        checks = {
            "summary_equal": summary == row,
            "manifest": manifest["status"] == "COMPLETE" and manifest["files_sha256"] == files and jh({k: v for k, v in manifest.items() if k != "manifest_sha256"}) == manifest["manifest_sha256"],
            "snapshot": len(payload) == metadata["snapshot_field_count"] == row["handoff_snapshot_field_count"] == 203 and closure.state_hash == metadata["snapshot_closure_sha256"] == row["handoff_snapshot_closure_sha256"],
            "snapshot_metadata": jh({k: v for k, v in metadata.items() if k != "metadata_sha256"}) == metadata["metadata_sha256"],
            "steps": len(steps) == row["simulator_step_count"] and all(required_evidence <= set(step["evidence"]) for step in steps),
            "providers": len(providers) == row["provider_request_count"] and all(request_token in provider["request_id"] for provider in providers),
            "identity": row["service_identity_sha256"] == t0["service_identity_sha256"] and not row["service_identity_drift"],
            "safety": not row["infrastructure_failure"] and not row["action_rejection"] and row["post_terminal_env_step_count"] == row["post_terminal_provider_request_count"] == 0,
            "launcher": load(branch / "launcher.json")["launcher_exit_code"] == 0,
        }
        branch_checks.append(all(checks.values()))
        outcome_groups[(row["canonical_row"], row["family_id"], row["candidate_index"], fraction)].append(bool(row["terminal_success"]))
    checks = {
        "completion_self_hash": jh({k: v for k, v in completion.items() if k != "completion_sha256"}) == completion["completion_sha256"],
        "branch_rows_hash": fh(rows_path) == completion["branch_rows_sha256"],
        "inventory": len(rows) == len(expected) == 180 and observed == expected and len(mapping) == 60,
        "totals": completion["formal"] == completion["new"] == completion["simulator_resets"] == completion["handoff_snapshots"] == 180 and completion["reuse"] == 0 and completion["simulator_steps"] == sum(row["simulator_step_count"] for row in rows) and completion["provider_requests"] == sum(row["provider_request_count"] for row in rows) and completion["terminal_success_branches"] == sum(row["terminal_success"] for row in rows) == 57,
        "zero_failures": completion["infrastructure_failures"] == completion["action_rejections"] == completion["post_terminal_env_steps"] == 0 and completion["automatic_retry"] is False,
        "all_branches": len(branch_checks) == 180 and all(branch_checks),
        "stable_repeats": len(outcome_groups) == 60 and all(len(values) == 3 and len(set(values)) == 1 for values in outcome_groups.values()),
        "no_failed_temporary": not any(path.name.endswith(".tmp.failed") for path in RUN.rglob("*")),
        "request_namespace": all(f"f7d-recovery-attempt-3-fraction-{int(round(float(row['handoff_fraction']) * 100)):03d}" in provider["request_id"] for row in rows for provider in lines((RUN / f"branches/fraction-{int(round(float(row['handoff_fraction']) * 100)):03d}/branches/{'oc' if row['family_id']=='OBJECT_CENTRIC_GEOMETRY_K8' else 'residual'}/row-{row['canonical_row']:02d}/candidate-{row['candidate_index']:02d}/repeat-{row['repeat']}/provider_rows.jsonl"))),
        "prior_failure_preserved": protocol["failure_scene"]["failure_lock_sha256"] == fh(OUT / "recovery_attempt_2/F7_D_PILOT_RECOVERY_ATTEMPT_2_FAILURE_LOCK.json"),
        "formal_reconstruction_declared": completion["prior_failed_branch_rerun"] == protocol["execution"]["failed_coordinate_formal_reconstruction"] == 1 and protocol["execution"]["diagnostic_partial_prefix_excluded_from_formal"] is True,
    }
    validation = {
        "schema_version": "c3g_f7_d_attempt_3_completion_validation_v1",
        "status": "PASS" if all(checks.values()) else "FAIL",
        "checks_passed": sum(checks.values()),
        "checks_total": len(checks),
        "checks": checks,
        "validated_branches": len(rows),
        "validated_snapshots": len(branch_checks),
        "stable_outcome_cells": len(outcome_groups),
        "simulator_steps": completion["simulator_steps"],
        "provider_requests": completion["provider_requests"],
    }
    validation["validation_sha256"] = jh(validation)
    tmp = TARGET.with_name("." + TARGET.name + ".tmp")
    tmp.write_text(json.dumps(validation, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, TARGET)
    if not all(checks.values()):
        raise RuntimeError([name for name, passed in checks.items() if not passed])
    print(json.dumps({"status": "PASS", "checks": f"{len(checks)}/{len(checks)}", "branches": len(rows), "snapshots": len(branch_checks), "cells": len(outcome_groups)}, sort_keys=True))


if __name__ == "__main__":
    main()
