#!/usr/bin/env python3
"""Preregister the outcome-blind C3G P1 T0/T1/T2 feasibility protocols."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / "outputs" / "c3g_p1_task_perturbation_feasibility_v1"
GEOMETRY_BINS = ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_bin_assignments.jsonl"
GEOMETRY_ROWS = ROOT / "outputs/f6_r1_task5_geometry_expansion/geometry_fingerprint_rows.jsonl"
SPLIT = ROOT / "outputs/f6_r1_task5_geometry_expansion/preregistered_split.json"
M4_MAPPING = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset/C3G_Q2_R1_M4_MAPPING.jsonl"
O15 = ROOT / "outputs/c3g_q2_r1_v1/o15_candidate_equivalence_audit/C3G_Q2_R1_O15_CANDIDATE_EQUIVALENCE_AUDIT.json"
F6_PROTOCOL = ROOT / "F6_B_MULTITASK_SELECTION_PROTOCOL.json"
F6_INVENTORY = ROOT / "outputs/f6_multitask_selection/candidate_task_inventory.jsonl"

CREATED = "2026-07-23T00:00:00+08:00"
SCHEMA = "c3g_p1_t0_t1_t2_preregistration_v1"
BIN_ORDER = ["FAR_GEOMETRY", "MID_GEOMETRY", "NEAR_GEOMETRY"]
PERTURBATIONS = [
    ("object_translation", "translate bowl only; preserve z and orientation"),
    ("source_support_translation", "translate bowl and ramekin together; preserve T_bowl_ramekin"),
    ("goal_support_translation", "translate plate only; preserve z and orientation"),
]
SEVERITIES = [("mild", 0.01), ("medium", 0.02), ("severe", 0.03)]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def canonical_sha(value: Any) -> str:
    payload = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with path.open() as stream:
        return [json.loads(line) for line in stream if line.strip()]


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in rows))


def select_pilot_parents() -> list[dict[str, Any]]:
    bins = read_jsonl(GEOMETRY_BINS)
    geometry = {r["canonical_row"]: r for r in read_jsonl(GEOMETRY_ROWS)}
    by_bin: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in bins:
        if row["split"] == "discovery" and row["geometry_bin"] in BIN_ORDER:
            by_bin[row["geometry_bin"]].append(row)
    for name in BIN_ORDER:
        by_bin[name].sort(key=lambda x: (x["geometry_fingerprint"], x["canonical_row"]))
        if len(by_bin[name]) < 6:
            raise RuntimeError(f"insufficient Discovery geometry rows in {name}")

    slots = [
        (kind, description, severity, magnitude, sign)
        for kind, description in PERTURBATIONS
        for severity, magnitude in SEVERITIES
        for sign in (-1, 1)
    ]
    used = defaultdict(int)
    rows = []
    for index, (kind, description, severity, magnitude, sign) in enumerate(slots):
        geometry_bin = BIN_ORDER[index % len(BIN_ORDER)]
        source = by_bin[geometry_bin][used[geometry_bin]]
        used[geometry_bin] += 1
        detail = geometry[source["canonical_row"]]
        rounded = detail["canonical_rounded_representation"]
        source_xy = rounded["source_assembly_center_xyz_m"][:2]
        target_xy = rounded["target_center_xyz_m"][:2]
        dx, dy = target_xy[0] - source_xy[0], target_xy[1] - source_xy[1]
        norm = (dx * dx + dy * dy) ** 0.5
        lateral = [-dy / norm, dx / norm]
        vector = [round(sign * magnitude * lateral[0], 9), round(sign * magnitude * lateral[1], 9), 0.0]
        conservative_margin = detail["minimum_workspace_margin_m"] - magnitude
        rows.append(
            {
                "schema_version": SCHEMA,
                "pilot_parent_id": f"P1P-{index:02d}",
                "canonical_row": source["canonical_row"],
                "geometry_fingerprint": source["geometry_fingerprint"],
                "geometry_bin": geometry_bin,
                "source_split": "discovery",
                "selection_rank_within_bin": used[geometry_bin] - 1,
                "selection_key": ["geometry_fingerprint", "canonical_row"],
                "perturbation_type": kind,
                "perturbation_semantics": description,
                "severity": severity,
                "magnitude_m": magnitude,
                "direction_rule": "signed lateral unit vector to source_to_goal XY axis",
                "direction_sign": sign,
                "translation_xyz_m": vector,
                "precheck_minimum_workspace_margin_m": detail["minimum_workspace_margin_m"],
                "conservative_post_translation_margin_lower_bound_m": conservative_margin,
                "candidate_outcome_fields_read": 0,
                "base_outcome_fields_read_for_selection": 0,
                "locked_or_calibration_parent_used": False,
            }
        )
    return rows


def candidate_freeze() -> dict[str, Any]:
    mapping = read_jsonl(M4_MAPPING)
    first: dict[int, dict[str, Any]] = {}
    hashes: dict[int, set[str]] = defaultdict(set)
    for row in mapping:
        idx = row["candidate_index"]
        first.setdefault(idx, row)
        hashes[idx].add(row["descriptor_sha256"])
    if sorted(first) != list(range(8)) or any(len(v) != 1 for v in hashes.values()):
        raise RuntimeError("formal K8 mapping is incomplete or descriptor hashes vary across parents")
    names = {
        0: "Base | frozen-pi0.5-continuation",
        1: "row0_nominal | contact-then-close | fixed-50",
        2: "row4_nominal | preclose-then-contact | fixed-50",
        3: "row0_deeper-contact | fixed-50",
        4: "row4_deeper-contact | preclose | fixed-50",
        5: "row0_positive-wrist | fixed-50",
        6: "row4_negative-wrist | preclose | fixed-50",
        7: "row4_robust-hold-lift | preclose | fixed-50",
    }
    table = []
    for idx in range(8):
        source = first[idx]
        descriptor = source["descriptor"]["source_descriptor"]
        table.append(
            {
                "candidate_index": idx,
                "interpretable_name": names[idx],
                "formal_k_membership": "K8_FIXED_DO_NOT_DELETE_OR_RENUMBER",
                "family": descriptor["family"],
                "mode": descriptor["mode"],
                "source_template": descriptor["source_template"],
                "variant": descriptor["variant"],
                "source_descriptor_fingerprint": descriptor["fingerprint"],
                "descriptor_sha256": source["descriptor_sha256"],
                "formal_fraction": source["formal_fraction"],
                "realized_action_class": "RA2_7" if idx in (2, 7) else f"RA{idx}",
            }
        )
    o15 = json.loads(O15.read_text())
    groups = o15["behavior_equivalence"]["exact_action_sequence_equivalence_groups"]
    if [2, 7] not in groups:
        raise RuntimeError("O1.5 evidence does not establish the required Candidate 2/7 class")
    return {
        "schema_version": SCHEMA,
        "status": "P1_T1_CANDIDATE_SEMANTICS_FROZEN",
        "created_at": CREATED,
        "formal_mapping": {"K": 8, "indices": list(range(8)), "fraction": 0.5, "mutable": False},
        "mandatory_fixed_baseline": {
            "candidate_index": 1,
            "replacement_after_pilot_forbidden": True,
            "reason": "development-selected baseline frozen before perturbation pilot",
        },
        "candidate_naming_table": table,
        "realized_action_equivalence": {
            "exact_class": [2, 7],
            "scope": "fixed-50 realized execution prefix",
            "descriptor_identity_claim": False,
            "formal_K_mapping_unchanged": True,
        },
        "future_tie_break_protocol": [
            "lower integrated control energy (sum over intervention steps)",
            "lower maximum absolute motion action",
            "simpler geometric definition (fewer nonzero offsets/rotations/extra phases)",
            "lower Candidate ID",
        ],
        "tie_break_scope": "future preregistered confidence-bound ties only; never replaces Candidate 1 using pilot outcomes",
        "candidate_outcome_fields_read_for_freeze": 0,
        "forbidden": ["candidate reselection", "K deletion or renumbering", "dynamic handoff", "Generator expansion"],
    }


def task_protocol_and_pool() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    inventory = read_jsonl(F6_INVENTORY)
    compatible = [
        r for r in inventory
        if r["candidate_key"].startswith("position::") and not r["reference_task5"]
    ]
    semantics = {
        ("libero_spatial_swap", 0): ("SOURCE_LAYOUT", True, "black-bowl object-centric pick/place"),
        ("libero_spatial_swap", 1): ("SOURCE_LAYOUT", True, "black-bowl object-centric pick/place"),
        ("libero_spatial_swap", 2): ("SOURCE_LAYOUT", True, "black-bowl object-centric pick/place"),
        ("libero_spatial_swap", 3): ("SOURCE_LAYOUT", True, "black-bowl object-centric pick/place from cookie box"),
        ("libero_spatial_swap", 4): ("SOURCE_LAYOUT", True, "black-bowl object-centric pick/place from drawer"),
        ("libero_goal_swap", 0): ("INCOMPATIBLE", False, "drawer-only task has no transported object"),
        ("libero_goal_swap", 1): ("GOAL_SEMANTICS", True, "black-bowl object-centric pick/place to stove"),
        ("libero_goal_swap", 2): ("INCOMPATIBLE", False, "different transported object lacks frozen adapter"),
        ("libero_goal_swap", 3): ("INCOMPATIBLE", False, "multi-stage drawer opening precedes bowl transport"),
        ("libero_goal_swap", 4): ("GOAL_SEMANTICS", True, "black-bowl object-centric pick/place to cabinet"),
        ("libero_goal_swap", 5): ("INCOMPATIBLE", False, "plate-pushing task is not grasp recovery"),
    }
    suite_order = {"libero_spatial_swap": 0, "libero_goal_swap": 1}
    pool = []
    for row in sorted(compatible, key=lambda r: (suite_order[r["suite"]], r["task_id"])):
        stratum, eligible, rationale = semantics[(row["suite"], row["task_id"])]
        pool.append(
            {
                "schema_version": SCHEMA,
                "candidate_key": row["candidate_key"],
                "suite": row["suite"],
                "task_id": row["task_id"],
                "task_instruction": row["task_instruction"],
                "task_definition_identity_sha256": row["task_definition_identity_sha256"],
                "selection_stratum": stratum,
                "semantic_adapter_precheck": "PASS" if eligible else "INELIGIBLE",
                "semantic_adapter_rationale": rationale,
                "new_base_screen_authorized": eligible,
                "new_base_screen_parent_count": 24 if eligible else 0,
                "repeats_per_parent": 3 if eligible else 0,
                "historical_base_outcome_used_for_order_or_eligibility": False,
                "candidate_outcome_fields_read": 0,
                "generator_outcome_fields_read": 0,
            }
        )
    protocol = {
        "schema_version": SCHEMA,
        "status": "P1_T2_TASK_ELIGIBILITY_PROTOCOL_LOCKED_NOT_RUN",
        "created_at": CREATED,
        "purpose": "select Task B and Task C without candidate or Generator outcomes",
        "historical_route_preserved": {
            "path": "F6_MULTITASK_SELECTION_BLOCKED.json",
            "renamed_or_overwritten": False,
            "old_six_row_screen_not_sufficient_for_P1_selection": True,
        },
        "pool": {
            "inventory_file": "P1_T2_TASK_POOL.jsonl",
            "total_nonreference_tasks": len(pool),
            "base_screen_authorized_tasks": sum(r["new_base_screen_authorized"] for r in pool),
            "preregistered_order": ["suite stratum", "task_id"],
        },
        "base_only_screen": {
            "parents_per_task": 24,
            "repeats_per_parent": 3,
            "parent_selection": "first 24 valid init rows by canonical init-state hash; no outcome balancing",
            "policy": "same frozen pi0.5 checkpoint and Position runtime as Task 5",
            "candidate_rollouts": 0,
            "same_parent_repeat_stability_required": True,
            "exact_restore_required": True,
            "terminal_semantics_required": True,
            "automatic_retry": False,
        },
        "eligibility_gates": {
            "minimum_base_success_rate": 0.2,
            "maximum_base_success_rate": 0.8,
            "minimum_successful_parents": 6,
            "minimum_failure_parents": 6,
            "all_parent_repeat_outcomes_stable": True,
            "all_restore_hashes_exact": True,
            "task_terminal_semantics_validated": True,
            "semantic_adapter_precheck": "PASS",
        },
        "selection": {
            "Task_B": "lowest task_id eligible task in SOURCE_LAYOUT stratum",
            "Task_C": "lowest task_id eligible task in GOAL_SEMANTICS stratum",
            "candidate_outcomes_used": False,
            "outcome_guided_threshold_relaxation": False,
        },
        "routes": {
            "two_tasks": "P1_MULTITASK_ELIGIBILITY_PASS",
            "fewer_than_two": "P1_MULTITASK_ELIGIBILITY_BLOCKED",
            "blocked_action": "retain perturbation-group route; no cross-task claim; second frozen VLA requires new authorization",
        },
        "forbidden": ["Candidate outcome access", "Selector", "Opportunity head", "Calibration", "Locked"],
    }
    return protocol, pool


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)

    parents = select_pilot_parents()
    t0 = {
        "schema_version": SCHEMA,
        "status": "P1_T0_PERTURBATION_FEASIBILITY_PROTOCOL_LOCKED_NOT_RUN",
        "created_at": CREATED,
        "scope": "engineering feasibility only; no candidate generalization or method-selection claim",
        "pilot_design": {
            "parent_count": 18,
            "geometry_balance": {name: 6 for name in BIN_ORDER},
            "perturbation_types": [x[0] for x in PERTURBATIONS],
            "severity_m": dict(SEVERITIES),
            "signs": [-1, 1],
            "direction": "lateral to source-to-goal XY axis",
            "inventory": "P1_T0_PARENT_INVENTORY.jsonl",
        },
        "parent_selection": {
            "source_split": "Discovery only",
            "algorithm": "within each geometry bin sort by (geometry_fingerprint, canonical_row), take first six; assign factorial slots round-robin FAR/MID/NEAR",
            "base_outcome_fields_read": 0,
            "candidate_outcome_fields_read": 0,
            "Calibration_or_Locked_access": False,
        },
        "execution_contract_for_later_P1_T4": {
            "K": 8,
            "candidate_indices": list(range(8)),
            "candidate_1_fixed_baseline": True,
            "fraction": 0.5,
            "repeats": 3,
            "same_parent_exact_restore": True,
            "frozen_pi05_via_user_http_service": True,
            "c3g_device": "cpu",
            "automatic_retry": False,
        },
        "physical_legality": [
            "all transformed poses finite and within registered workspace",
            "conservative workspace margin lower bound at least 0.02 m before simulation",
            "object translation must retain bowl-on-ramekin support after settle",
            "source-support translation must preserve T_bowl_ramekin and support after settle",
            "goal-support translation must retain plate-on-table support after settle",
            "no new non-support collision after settle",
            "parent snapshot restore hashes exactly before every branch and repeat",
        ],
        "pilot_observables": [
            "physical validity", "snapshot restorability", "invalid-state prevalence",
            "range feasibility", "rough Base failure prevalence", "all-fail/Harm warning",
            "wall-clock and service budget",
        ],
        "stop_rules": [
            "any provenance, task, policy, descriptor, K, fraction, or parent hash mismatch",
            "any Calibration/Locked access",
            "any non-CPU C3G execution or local pi0.5 load",
            "any automatic retry/backoff or candidate-outcome-guided range change",
            "systematic invalid state or restore mismatch",
        ],
        "range_adjustment_rule": "physical legality and restore evidence only; never Candidate 1/3/6 success",
        "forbidden": ["candidate reselection", "Selector", "Opportunity head", "Generator expansion", "Calibration", "Locked"],
        "next_gate": "P1-T3 T0 after independent protocol validation; P1-T4 still requires T0 pass and execution authority",
    }
    t1 = candidate_freeze()
    t2, task_pool = task_protocol_and_pool()

    write_json(out / "P1_T0_PERTURBATION_FEASIBILITY_PROTOCOL.json", t0)
    write_jsonl(out / "P1_T0_PARENT_INVENTORY.jsonl", parents)
    write_json(out / "P1_T1_CANDIDATE_SEMANTIC_FREEZE.json", t1)
    write_json(out / "P1_T2_TASK_ELIGIBILITY_PROTOCOL.json", t2)
    write_jsonl(out / "P1_T2_TASK_POOL.jsonl", task_pool)

    md = """# C3G P1-T0/T1/T2 preregistration

## Scope

This package freezes an 18-parent perturbation feasibility design, the formal K8
candidate semantics, and an outcome-blind Task B/C eligibility route. It does
not execute the simulator and does not support a generalization claim.

## Frozen perturbation design

- Three perturbations: object, source-support, and goal-support translation.
- Three magnitudes: 1, 2, and 3 cm; two signed lateral directions.
- Six Discovery parents from each of FAR/MID/NEAR geometry, chosen by geometry
  fingerprint only.
- Physical invalidity may repair the range; candidate outcomes may not.

## Candidate freeze

Candidate 1 remains the mandatory fixed baseline. Formal K8 is unchanged.
Candidates 2 and 7 remain distinct descriptors and formal IDs but share one
fixed-50 realized-action class. Future ties use integrated control energy,
maximum action, geometric simplicity, then Candidate ID.

## Task eligibility

The old F6-B blocked route remains historical evidence. A new 24-parent,
three-repeat Base-only screen is required. Task B is the first eligible
SOURCE_LAYOUT task by ID; Task C is the first eligible GOAL_SEMANTICS task by
ID. Each needs 20–80% Base success, at least six successes and failures, stable
repeats, exact restore, valid terminal semantics, and a frozen semantic adapter.
Fewer than two tasks produces a blocker rather than relaxed thresholds.
"""
    (out / "P1_T0_T1_T2_PROTOCOL.md").write_text(md)

    source_paths = [GEOMETRY_BINS, GEOMETRY_ROWS, SPLIT, M4_MAPPING, O15, F6_PROTOCOL, F6_INVENTORY]
    manifest = {
        "schema_version": SCHEMA,
        "status": "P1_T0_T1_T2_PROTOCOL_PACKAGE_WRITTEN_AWAITING_INDEPENDENT_VALIDATION",
        "created_at": CREATED,
        "source_sha256": {str(p.relative_to(ROOT)): sha256(p) for p in source_paths},
        "artifact_sha256": {},
        "simulator_runs": 0,
        "candidate_outcome_fields_read_for_selection": 0,
    }
    for path in sorted(out.iterdir()):
        if path.name != "P1_T0_T1_T2_MANIFEST.json":
            manifest["artifact_sha256"][path.name] = sha256(path)
    manifest["protocol_bundle_sha256"] = canonical_sha(manifest["artifact_sha256"])
    write_json(out / "P1_T0_T1_T2_MANIFEST.json", manifest)
    print(json.dumps({"status": manifest["status"], "output_dir": str(out), "parents": len(parents)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
