#!/usr/bin/env python3
"""Publish the canonical M1 matrix only from a validated 72+188+28 recovery."""
from __future__ import annotations

import json
import os
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from c3g.utils.hashing import sha256_file, sha256_json

BASE = ROOT / "outputs/c3g_q2_r1_v1/m1_fixed_duration_k8"
RECOVERY = BASE / "recovery_attempt_2"
EX = RECOVERY / "execution"


def load(path: Path):
    return json.loads(path.read_text())


def lines(path: Path):
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def atomic_json(path: Path, value: dict) -> None:
    tmp = path.with_name("." + path.name + ".tmp")
    tmp.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")
    os.replace(tmp, path)


def compute(protocol: dict, rows: list[dict]):
    groups = defaultdict(list)
    for row in rows:
        groups[(int(row["canonical_row"]), int(row["candidate_index"]))].append(row)
    arms, parent_summary = [], {}
    for parent in protocol["parent_inventory"]["parents"]:
        side = "BASE_FAILURE" if parent in protocol["parent_inventory"]["base_failure"] else "BASE_SUCCESS"
        parent_arms = []
        base_success = sum(bool(row["terminal_success"]) for row in groups[(parent, 0)]) == 3
        for candidate in range(8):
            repeats = sorted(groups[(parent, candidate)], key=lambda row: row["repeat"])
            successes = sum(bool(row["terminal_success"]) for row in repeats)
            stable = successes in (0, 3)
            truth = "STABLE_SUCCESS" if successes == 3 else "STABLE_FAILURE" if successes == 0 else "UNSTABLE"
            label = (
                "UNSTABLE" if not stable else
                "BASE_ANCHOR" if candidate == 0 else
                "RESCUE" if not base_success and successes == 3 else
                "SAME_FAILURE" if not base_success else
                "SAME_SUCCESS" if successes == 3 else "HARM"
            )
            arm = {
                "canonical_row": parent,
                "base_side": side,
                "candidate_index": candidate,
                "repeats": 3,
                "successes": successes,
                "stable": stable,
                "truth": truth,
                "base_relative_label": label,
                "terminal_outcomes": [bool(row["terminal_success"]) for row in repeats],
                "evidence_modes": sorted({row["evidence_mode"] for row in repeats}),
            }
            arms.append(arm)
            parent_arms.append(arm)
        successful = [arm["candidate_index"] for arm in parent_arms[1:] if arm["truth"] == "STABLE_SUCCESS"]
        failed = [arm["candidate_index"] for arm in parent_arms[1:] if arm["truth"] == "STABLE_FAILURE"]
        parent_summary[str(parent)] = {
            "base_side": side,
            "base_truth": parent_arms[0]["truth"],
            "stable_successful_candidates": successful,
            "stable_failed_candidates": failed,
            "oracle_success": bool(successful) or parent_arms[0]["truth"] == "STABLE_SUCCESS",
            "candidate_dependent": bool(successful and failed),
            "parent_specific_alternative": side == "BASE_FAILURE" and parent_arms[1]["truth"] == "STABLE_FAILURE" and any(candidate in successful for candidate in range(2, 8)),
            "slot1_truth": parent_arms[1]["truth"],
        }
    stable_arms = sum(arm["stable"] for arm in arms)
    rescue = [parent for parent in protocol["parent_inventory"]["base_failure"] if parent_summary[str(parent)]["stable_successful_candidates"]]
    alternatives = [parent for parent in protocol["parent_inventory"]["base_failure"] if parent_summary[str(parent)]["parent_specific_alternative"]]
    dependent = [parent for parent in protocol["parent_inventory"]["parents"] if parent_summary[str(parent)]["candidate_dependent"]]
    slot1_harm = [parent for parent in protocol["parent_inventory"]["base_success"] if parent_summary[str(parent)]["slot1_truth"] == "STABLE_FAILURE"]
    clauses = {
        "all_96_arms_stable": stable_arms == 96,
        "minimum_stable_rescue_parents": len(rescue) >= protocol["m2_gate"]["minimum_stable_rescue_parents"],
        "minimum_parent_specific_alternative_parents": len(alternatives) >= protocol["m2_gate"]["minimum_parent_specific_alternative_parents"],
        "minimum_candidate_dependent_parents": len(dependent) >= protocol["m2_gate"]["minimum_candidate_dependent_parents"],
    }
    m2 = all(clauses.values())
    fixed = stable_arms == 96 and all(parent_summary[str(parent)]["slot1_truth"] == "STABLE_SUCCESS" for parent in rescue) and not slot1_harm
    no_opportunity = stable_arms == 96 and not rescue
    route = (
        "M1_PARENT_SPECIFIC_ALTERNATIVES_PASS_M2_AUTHORIZED_NOT_RUN" if m2 else
        "M1_FIXED_RULE_DOMINATES_SELECTOR_NOT_NECESSARY" if fixed else
        "M1_NO_FIXED_DURATION_OPPORTUNITY" if no_opportunity else
        "M1_MATRIX_UNSTABLE_FAIL_CLOSED"
    )
    return arms, parent_summary, stable_arms, rescue, alternatives, dependent, slot1_harm, clauses, m2, fixed, no_opportunity, route


def main() -> None:
    targets = [
        BASE / "C3G_Q2_R1_M1_OPPORTUNITY_MATRIX.json",
        BASE / "C3G_Q2_R1_M1_GATE.json",
        BASE / "C3G_Q2_R1_M1_ROUTE.json",
        BASE / "C3G_Q2_R1_M1_REPORT.md",
        BASE / "C3G_Q2_R1_M1_PUBLICATION_MANIFEST.json",
    ]
    if any(path.exists() for path in targets):
        raise RuntimeError("canonical M1 publication already exists")
    protocol = load(BASE / "C3G_Q2_R1_M1_PROTOCOL.json")
    recovery_protocol = load(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL.json")
    completion_path = EX / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_COMPLETION.json"
    validation_path = RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_COMPLETION_INDEPENDENT_VALIDATION.json"
    completion, validation = load(completion_path), load(validation_path)
    if validation["status"] != "PASS" or validation["checks_passed"] != validation["checks_total"]:
        raise RuntimeError("recovery completion is not independently valid")
    if completion["formal"] != 288 or completion["attempt_1_reruns"] != 0 or completion["automatic_retry"]:
        raise RuntimeError("recovery completion lineage mismatch")
    rows_path = EX / "C3G_Q2_R1_M1_FORMAL_ROWS.jsonl"
    rows = lines(rows_path)
    values = compute(protocol, rows)
    arms, parent_summary, stable_arms, rescue, alternatives, dependent, slot1_harm, clauses, m2, fixed, no_opportunity, route = values
    if route not in protocol["route_precedence"]:
        raise RuntimeError("computed route is outside frozen precedence")
    matrix = {
        "schema_version": "c3g_q2_r1_m1_matrix_v1",
        "status": "C3G_Q2_R1_M1_MATRIX_PUBLISHED",
        "parents": 12,
        "arms_per_parent": 8,
        "formal_branches": 288,
        "historical_reuse_branches": 72,
        "attempt_1_read_only_prefix_branches": 188,
        "attempt_2_new_branches": 28,
        "unified_new_branches": 216,
        "attempt_1_reruns": 0,
        "formal_fraction": 0.5,
        "arms": arms,
        "parent_summary": parent_summary,
        "formal_rows_sha256": sha256_file(rows_path),
    }
    matrix["matrix_sha256"] = sha256_json(matrix)
    atomic_json(targets[0], matrix)
    gate = {
        "schema_version": "c3g_q2_r1_m1_gate_v1",
        "status": "C3G_Q2_R1_M1_GATE_COMPLETE",
        "stable_arms": stable_arms,
        "stable_rescue_parents": rescue,
        "stable_rescue_parent_count": len(rescue),
        "parent_specific_alternative_parents": alternatives,
        "parent_specific_alternative_parent_count": len(alternatives),
        "candidate_dependent_parents": dependent,
        "candidate_dependent_parent_count": len(dependent),
        "slot1_harm_success_parents": slot1_harm,
        "m2_clauses": clauses,
        "m2_authorized": m2,
        "fixed_rule_dominates": fixed,
        "no_fixed_duration_opportunity": no_opportunity,
        "selected_route": route,
    }
    gate["gate_sha256"] = sha256_json(gate)
    atomic_json(targets[1], gate)
    route_object = {
        "schema_version": "c3g_q2_r1_m1_route_v1",
        "status": route,
        "unique_route": route,
        "route_precedence": protocol["route_precedence"],
        "matrix_sha256": sha256_file(targets[0]),
        "gate_sha256": sha256_file(targets[1]),
        "next": "M2_BASE_ANCHORED_SELECTOR_FEASIBILITY_AUTHORIZED_NOT_RUN" if m2 else "STOP_BEFORE_M2",
        "publication_execution_counters": {"simulator_resets": 0, "env_steps": 0, "provider_requests": 0, "training": 0, "generator_mutation": 0, "calibration": 0, "locked": 0},
    }
    route_object["route_sha256"] = sha256_json(route_object)
    atomic_json(targets[2], route_object)
    report = f"""# C3G-Q2-R1 M1 Fixed-Duration K8 Opportunity Matrix\n\n- Formal matrix: 12 parents × K8 arms × 3 repeats = 288.\n- Lineage: 72 historical reuse + 188 attempt-1 read-only prefix + 28 attempt-2 new; attempt-1 reruns=0.\n- Fraction: 0.50; stable arms: {stable_arms}/96.\n- Stable Rescue parents: {rescue}.\n- Parent-specific alternatives: {alternatives}.\n- Candidate-dependent parents: {dependent}.\n- Slot-1 Harm Base-success parents: {slot1_harm}.\n- Completion validation: {validation['checks_passed']}/{validation['checks_total']} PASS.\n\nUnique route: `{route}`\n\nNo M2 model is trained by this publication. Calibration and Locked remain untouched.\n"""
    tmp = targets[3].with_name("." + targets[3].name + ".tmp")
    tmp.write_text(report)
    os.replace(tmp, targets[3])
    manifest = {
        "schema_version": "c3g_q2_r1_m1_recovery_publication_manifest_v1",
        "status": "PASS",
        "files_sha256": {path.name: sha256_file(path) for path in targets[:4]},
        "sources": {
            "original_protocol": sha256_file(BASE / "C3G_Q2_R1_M1_PROTOCOL.json"),
            "recovery_protocol": sha256_file(RECOVERY / "C3G_Q2_R1_M1_RECOVERY_ATTEMPT_2_PROTOCOL.json"),
            "recovery_completion": sha256_file(completion_path),
            "recovery_completion_validation": sha256_file(validation_path),
        },
    }
    manifest["manifest_sha256"] = sha256_json(manifest)
    atomic_json(targets[4], manifest)
    print(json.dumps({"status": route, "stable_arms": stable_arms, "rescue_parents": rescue, "alternatives": alternatives, "candidate_dependent": dependent}, sort_keys=True))


if __name__ == "__main__":
    main()
