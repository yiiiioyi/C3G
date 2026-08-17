#!/usr/bin/env python3
"""O1.5 read-only candidate equivalence, statistics, and provenance audit."""

from __future__ import annotations

import hashlib
import json
import math
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy.stats import beta, binomtest


ROOT = Path(__file__).resolve().parents[1]
M4 = ROOT / "outputs/c3g_q2_r1_v1/m4_final_v1_discovery_dataset"
OUT = ROOT / "outputs/c3g_q2_r1_v1/o15_candidate_equivalence_audit"
ARMS = M4 / "C3G_Q2_R1_M4_ARM_ROWS.jsonl"
BRANCHES = M4 / "C3G_Q2_R1_M4_BRANCH_ROWS.jsonl"
MAPPING = M4 / "C3G_Q2_R1_M4_MAPPING.jsonl"
ROUTE = M4 / "C3G_Q2_R1_M4_ROUTE.json"


def json_file(path: Path):
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def jsonl(path: Path):
    with path.open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_directory(branch: dict) -> str:
    for key in ("m4_source_directory", "m4_suffix_source_directory"):
        if branch.get(key):
            return branch[key]
    raise KeyError(f"no source directory field for {branch['branch_id']}")


def resample(array: np.ndarray, length: int = 64) -> np.ndarray:
    if len(array) == 1:
        return np.repeat(array, length, axis=0)
    old = np.linspace(0.0, 1.0, len(array))
    new = np.linspace(0.0, 1.0, length)
    return np.stack([np.interp(new, old, array[:, column]) for column in range(array.shape[1])], axis=1)


def rotation_distance(left: np.ndarray, right: np.ndarray) -> float:
    relative = left.T @ right
    cosine = np.clip((np.trace(relative) - 1.0) / 2.0, -1.0, 1.0)
    return float(np.arccos(cosine))


def clopper_pearson(successes: int, total: int) -> dict:
    lower = 0.0 if successes == 0 else float(beta.ppf(0.025, successes, total - successes + 1))
    upper = 1.0 if successes == total else float(beta.ppf(0.975, successes + 1, total - successes))
    one_sided_upper = (
        1.0
        if successes == total
        else float(beta.ppf(0.95, successes + 1, total - successes))
    )
    return {
        "successes": successes,
        "total": total,
        "estimate": successes / total,
        "two_sided_95_ci": [lower, upper],
        "one_sided_95_upper": one_sided_upper,
    }


def main() -> None:
    arms = jsonl(ARMS)
    branches = jsonl(BRANCHES)
    mappings = jsonl(MAPPING)
    route = json_file(ROUTE)
    assert route["unique_route"] == "M4_OPPORTUNITY_INSUFFICIENT"
    assert len(arms) == 208 and len(branches) == 624 and len(mappings) == 208

    arm_by = {(int(row["canonical_row"]), int(row["candidate_index"])): row for row in arms}
    branch_by = {
        (int(row["canonical_row"]), int(row["candidate_index"]), int(row["repeat"])): row
        for row in branches
    }
    mapping_by = {
        (int(row["canonical_row"]), int(row["candidate_index"])): row for row in mappings
    }
    parents = sorted({row for row, _ in arm_by})
    candidates = list(range(1, 8))

    outcome_vectors = {
        candidate: [
            int(arm_by[(parent, candidate)]["terminal_success"]) for parent in parents
        ]
        for candidate in candidates
    }
    hamming = {
        str(left): {
            str(right): sum(
                a != b for a, b in zip(outcome_vectors[left], outcome_vectors[right])
            )
            for right in candidates
        }
        for left in candidates
    }
    outcome_patterns = defaultdict(list)
    for candidate, vector in outcome_vectors.items():
        outcome_patterns[tuple(vector)].append(candidate)

    descriptors = {}
    for candidate in candidates:
        example = mapping_by[(parents[0], candidate)]["descriptor"]["source_descriptor"]
        descriptors[str(candidate)] = {
            "interpretable_name": (
                f"{example['family']} | {example['mode']} | fixed 50% handback"
            ),
            "family": example["family"],
            "mode": example["mode"],
            "source_template": example["source_template"],
            "variant": example["variant"],
        }

    branch_trajectories = {}
    dedicated_quarter_status = defaultdict(int)
    source_files_missing = []
    for parent in parents:
        for candidate in candidates:
            source = ROOT / source_directory(branch_by[(parent, candidate, 0)])
            step_path = source / "step_rows.jsonl"
            summary_path = source / "branch_summary.json"
            if not step_path.exists() or not summary_path.exists():
                source_files_missing.append(str(source))
                continue
            steps = jsonl(step_path)
            intervention = [row for row in steps if row["phase"] == "family_intervention"]
            actions = np.asarray([row["environment_action"] for row in intervention], dtype=float)
            evidence = [row["evidence"] for row in intervention]
            branch_trajectories[(parent, candidate)] = {
                "actions": resample(actions),
                "vertical": resample(
                    np.asarray(
                        [[row.get("bowl_vertical_displacement_from_initial", 0.0)] for row in evidence],
                        dtype=float,
                    )
                )[:, 0],
                "contact": resample(
                    np.asarray(
                        [[float(row.get("gripper_to_bowl_contact", False))] for row in evidence],
                        dtype=float,
                    )
                )[:, 0],
                "grasp": resample(
                    np.asarray(
                        [[float(row.get("bowl_grasp_state", False))] for row in evidence],
                        dtype=float,
                    )
                )[:, 0],
                "closure_hashes": [row["post_step_closure_hash"] for row in intervention],
                "raw_intervention_steps": len(intervention),
            }
            dedicated_quarter_status[
                branch_by[(parent, candidate, 0)]["quarter_checkpoint_status"]
            ] += 1
    assert not source_files_missing

    action_pairwise = {}
    for left in candidates:
        action_pairwise[str(left)] = {}
        for right in candidates:
            motion_rmse = []
            full_rmse = []
            gripper_disagreement = []
            vertical_rmse = []
            contact_disagreement = []
            grasp_disagreement = []
            exact_closure_fraction = []
            for parent in parents:
                lhs = branch_trajectories[(parent, left)]
                rhs = branch_trajectories[(parent, right)]
                delta = lhs["actions"] - rhs["actions"]
                motion_rmse.append(float(np.sqrt(np.mean(delta[:, :6] ** 2))))
                full_rmse.append(float(np.sqrt(np.mean(delta**2))))
                gripper_disagreement.append(
                    float(np.mean(np.sign(lhs["actions"][:, 6]) != np.sign(rhs["actions"][:, 6])))
                )
                vertical_rmse.append(float(np.sqrt(np.mean((lhs["vertical"] - rhs["vertical"]) ** 2))))
                contact_disagreement.append(
                    float(np.mean((lhs["contact"] >= 0.5) != (rhs["contact"] >= 0.5)))
                )
                grasp_disagreement.append(
                    float(np.mean((lhs["grasp"] >= 0.5) != (rhs["grasp"] >= 0.5)))
                )
                common = min(len(lhs["closure_hashes"]), len(rhs["closure_hashes"]))
                exact_closure_fraction.append(
                    sum(
                        lhs["closure_hashes"][index] == rhs["closure_hashes"][index]
                        for index in range(common)
                    )
                    / common
                )
            action_pairwise[str(left)][str(right)] = {
                "mean_motion_action_rmse": float(np.mean(motion_rmse)),
                "mean_full_action_rmse": float(np.mean(full_rmse)),
                "mean_gripper_sign_disagreement": float(np.mean(gripper_disagreement)),
                "mean_vertical_displacement_rmse_m": float(np.mean(vertical_rmse)),
                "mean_contact_sequence_disagreement": float(np.mean(contact_disagreement)),
                "mean_grasp_sequence_disagreement": float(np.mean(grasp_disagreement)),
                "mean_exact_step_closure_fraction": float(np.mean(exact_closure_fraction)),
            }

    descriptor_pairwise = {}
    for left in candidates:
        descriptor_pairwise[str(left)] = {}
        for right in candidates:
            translations, rotations = [], []
            for parent in parents:
                left_targets = {
                    row["node"]: np.asarray(row["target_T_bowl_eef"], dtype=float)
                    for row in mapping_by[(parent, left)]["descriptor"]["geometric_targets"]
                }
                right_targets = {
                    row["node"]: np.asarray(row["target_T_bowl_eef"], dtype=float)
                    for row in mapping_by[(parent, right)]["descriptor"]["geometric_targets"]
                }
                for node in sorted(set(left_targets) & set(right_targets)):
                    lhs, rhs = left_targets[node], right_targets[node]
                    translations.append(float(np.linalg.norm(lhs[:3, 3] - rhs[:3, 3])))
                    rotations.append(rotation_distance(lhs[:3, :3], rhs[:3, :3]))
            descriptor_pairwise[str(left)][str(right)] = {
                "mean_target_translation_distance_m": float(np.mean(translations)),
                "mean_target_rotation_distance_rad": float(np.mean(rotations)),
            }

    energy = {}
    fingerprints = []
    for candidate in candidates:
        candidate_arrays = [branch_trajectories[(parent, candidate)]["actions"] for parent in parents]
        concatenated = np.concatenate(candidate_arrays, axis=0)
        fingerprints.append(concatenated[:, :6].reshape(-1))
        energy[str(candidate)] = {
            "mean_squared_motion_action": float(np.mean(concatenated[:, :6] ** 2)),
            "mean_absolute_motion_action": float(np.mean(np.abs(concatenated[:, :6]))),
            "mean_intervention_steps": float(
                np.mean(
                    [
                        branch_trajectories[(parent, candidate)]["raw_intervention_steps"]
                        for parent in parents
                    ]
                )
            ),
        }
    fingerprint_matrix = np.stack(fingerprints)
    centered_fingerprint_matrix = fingerprint_matrix - fingerprint_matrix.mean(axis=0, keepdims=True)
    gram = centered_fingerprint_matrix @ centered_fingerprint_matrix.T
    eigenvalues = np.clip(np.linalg.eigvalsh(gram), 0.0, None)
    normalized_eigenvalues = eigenvalues / eigenvalues.sum()
    action_effective_rank = float(
        np.exp(-sum(value * math.log(value) for value in normalized_eigenvalues if value > 0))
    )
    action_hash_patterns = defaultdict(list)
    for candidate in candidates:
        action_hash_patterns[
            tuple(arm_by[(parent, candidate)]["branch_action_sequence_hashes"][0] for parent in parents)
        ].append(candidate)
    descriptive_near_behavior_pairs = [
        [left, right]
        for left in candidates
        for right in candidates
        if left < right
        and action_pairwise[str(left)][str(right)]["mean_motion_action_rmse"] < 0.002
        and action_pairwise[str(left)][str(right)]["mean_gripper_sign_disagreement"] == 0.0
    ]

    restore_checks = {
        "all_208_arms_stable": all(row["stable"] for row in arms),
        "all_repeat_action_hashes_identical_within_arm": all(
            len(set(row["branch_action_sequence_hashes"])) == 1 for row in arms
        ),
        "all_repeat_outcomes_identical_within_arm": all(
            len(set(row["repeat_outcomes"])) == 1 for row in arms
        ),
        "parent_state_hash_constant_across_all_arms_and_repeats": all(
            len(
                {
                    branch_by[(parent, candidate, repeat)]["parent_state_closure_sha256"]
                    for candidate in range(8)
                    for repeat in range(3)
                }
            )
            == 1
            for parent in parents
        ),
        "parent_observation_hash_constant_across_all_arms_and_repeats": all(
            len(
                {
                    branch_by[(parent, candidate, repeat)]["parent_observation_sha256"]
                    for candidate in range(8)
                    for repeat in range(3)
                }
            )
            == 1
            for parent in parents
        ),
        "service_identity_constant": len(
            {row["service_identity_sha256"] for row in branches}
        )
        == 1,
        "no_service_identity_drift": not any(row["service_identity_drift"] for row in branches),
        "no_automatic_retry": not any(row["automatic_retry"] for row in branches),
    }

    harm_cases = []
    for parent in [24, 49]:
        source = ROOT / source_directory(branch_by[(parent, 5, 0)])
        summary = json_file(source / "branch_summary.json")
        steps = jsonl(source / "step_rows.jsonl")
        first_drop = next(
            (row["environment_timestep"] for row in steps if row["evidence"].get("drop_slip_event")),
            None,
        )
        first_grasp = next(
            (row["environment_timestep"] for row in steps if row["evidence"].get("bowl_grasp_state")),
            None,
        )
        last_grasp = next(
            (
                row["environment_timestep"]
                for row in reversed(steps)
                if row["evidence"].get("bowl_grasp_state")
            ),
            None,
        )
        collision_objects = sorted(
            {
                pair.get("object_a")
                for row in steps
                for pair in row["evidence"].get("object_attributed_collision_pairs", [])
            }
            | {
                pair.get("object_b")
                for row in steps
                for pair in row["evidence"].get("object_attributed_collision_pairs", [])
            }
        )
        harm_cases.append(
            {
                "canonical_row": parent,
                "failure_type": summary["failure_type"],
                "maximum_reached_stage": summary["maximum_reached_stage"],
                "first_grasp_timestep": first_grasp,
                "last_grasp_timestep": last_grasp,
                "first_drop_slip_timestep": first_drop,
                "terminal_vertical_displacement_m": steps[-1]["evidence"][
                    "bowl_vertical_displacement_from_initial"
                ],
                "collision_objects": collision_objects,
                "physical_interpretation": (
                    "Candidate 5 reached transport, then lost the bowl during frozen-policy "
                    "continuation; the bowl subsequently collided with the table/scene."
                ),
            }
        )

    base_vector = [int(arm_by[(parent, 0)]["terminal_success"]) for parent in parents]
    candidate_one = outcome_vectors[1]
    rescue = sum(base == 0 and candidate == 1 for base, candidate in zip(base_vector, candidate_one))
    harm = sum(base == 1 and candidate == 0 for base, candidate in zip(base_vector, candidate_one))
    oracle_vector = [max(int(arm_by[(parent, candidate)]["terminal_success"]) for candidate in range(8)) for parent in parents]
    oracle_improvement = sum(
        oracle == 1 and candidate == 0 for oracle, candidate in zip(oracle_vector, candidate_one)
    )
    oracle_degradation = sum(
        oracle == 0 and candidate == 1 for oracle, candidate in zip(oracle_vector, candidate_one)
    )

    report = {
        "schema_version": "c3g_q2_r1_o15_candidate_equivalence_audit_v1",
        "status": "ANALYZED_READ_ONLY_PENDING_INDEPENDENT_VALIDATION",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "material_passport": {
            "experiment_id": "C3G-Q2-R1-O1.5",
            "sample_unit": "parent",
            "source_route_preserved": route["unique_route"],
            "candidate_selection_status": (
                "Candidate 1 and the {1,3,6} safe set were identified using M4 outcomes; "
                "M4 is development/hypothesis-generation evidence, not held-out validation."
            ),
        },
        "boundaries": {
            "simulator_reset": 0,
            "env_step": 0,
            "provider_inference": 0,
            "candidate_generation": 0,
            "selector_training": 0,
            "generator_mutation": 0,
            "calibration": 0,
            "locked": 0,
        },
        "source_sha256": {
            "arms": sha256(ARMS),
            "branches": sha256(BRANCHES),
            "mapping": sha256(MAPPING),
            "route": sha256(ROUTE),
        },
        "candidate_descriptors": descriptors,
        "outcome_equivalence": {
            "hamming_distance_parent_count": hamming,
            "unique_outcome_pattern_count": len(outcome_patterns),
            "outcome_equivalence_groups": list(outcome_patterns.values()),
            "candidate_1_3_6_missed_failure_parents": {
                str(candidate): [
                    parent
                    for parent in parents
                    if arm_by[(parent, 0)]["base_side"] == "BASE_FAILURE"
                    and not arm_by[(parent, candidate)]["terminal_success"]
                ]
                for candidate in [1, 3, 6]
            },
        },
        "behavior_equivalence": {
            "action_and_state_pairwise": action_pairwise,
            "descriptor_se3_pairwise": descriptor_pairwise,
            "candidate_control_effort": energy,
            "exact_action_sequence_equivalence_groups": list(action_hash_patterns.values()),
            "descriptive_near_behavior_pairs_at_motion_rmse_lt_0_002": descriptive_near_behavior_pairs,
            "action_fingerprint_effective_rank": action_effective_rank,
            "interpretation": (
                "Candidates 1 and 3 form a near-behavior pair (5 mm descriptor change and very "
                "small action distance) but are not exact duplicates and miss different parents. "
                "Candidate 6 is behaviorally distinct. Candidates 2 and 7 are exact realized-"
                "behavior duplicates under the fixed 50% execution window despite distinct "
                "descriptors; the candidate-7 hold/lift variant does not change the executed prefix."
            ),
        },
        "effective_candidate_count": {
            "formal_nonbase_k": 7,
            "unique_parent_outcome_patterns": len(outcome_patterns),
            "exact_action_sequence_classes": len(action_hash_patterns),
            "continuous_action_fingerprint_effective_rank": action_effective_rank,
            "warning": (
                "The centered-motion continuous effective rank and 0.002 near-pair threshold are "
                "descriptive sensitivity analyses, not preregistered hard gates."
            ),
        },
        "checkpoint_audit": {
            "dedicated_quarter_checkpoint_status_counts": dict(dedicated_quarter_status),
            "reconstructed_relative_snapshots_available": len(branch_trajectories),
            "limitation": (
                "Most historical exact-reuse arms lack the dedicated 25% checkpoint. Relative "
                "25%/50% values can be reconstructed from step rows but are not equivalent to "
                "the preregistered checkpoint artifact."
            ),
        },
        "candidate_5_harm_mechanism": harm_cases,
        "exact_restore_replay_audit": {
            "checks": restore_checks,
            "passed": sum(restore_checks.values()),
            "total": len(restore_checks),
        },
        "parent_level_statistics": {
            "candidate_1_vs_base": {
                "rescue_discordant": rescue,
                "harm_discordant": harm,
                "exact_mcnemar_two_sided_p": float(
                    binomtest(rescue, rescue + harm, 0.5).pvalue
                ),
                "rescue_rate_failure_parents": clopper_pearson(12, 13),
                "harm_rate_success_parents": clopper_pearson(0, 13),
                "claim_boundary": (
                    "No Harm was observed in 13 M4 Base-success parents; this does not establish "
                    "a near-zero population Harm rate."
                ),
            },
            "oracle_vs_candidate_1": {
                "oracle_only_success": oracle_improvement,
                "candidate_1_only_success": oracle_degradation,
                "exact_mcnemar_two_sided_p": float(
                    binomtest(
                        oracle_improvement,
                        oracle_improvement + oracle_degradation,
                        0.5,
                    ).pvalue
                ),
            },
            "independent_unit": "parent; deterministic repeats verify stability and are not independent samples",
        },
        "split_and_selection_provenance": {
            "m4_role": "development_and_hypothesis_generation",
            "candidate_1_selected_after_m4_outcomes": True,
            "candidate_1_m4_25_of_26_is_not_held_out": True,
            "future_tie_break_requirement": (
                "Freeze a non-outcome tie-break before any perturbation or held-out run: "
                "control effort, action magnitude, geometric simplicity, then candidate ID."
            ),
            "population_and_diagnostic_cohorts_must_be_separate": True,
        },
        "recommendation": {
            "o15_disposition": "CANDIDATE_2_7_EXACT_DUPLICATES_CANDIDATE_1_3_NEAR_PAIR_CANDIDATE_6_DISTINCT",
            "next_authorized_stage": (
                "Protocol-only design for a 12-18 parent perturbation feasibility/range pilot; "
                "no generalization claim and no candidate reselection."
            ),
            "forbidden_next": [
                "Selector training",
                "Opportunity head",
                "Generator expansion",
                "Calibration",
                "Locked",
            ],
        },
    }

    OUT.mkdir(parents=True, exist_ok=True)
    json_path = OUT / "C3G_Q2_R1_O15_CANDIDATE_EQUIVALENCE_AUDIT.json"
    md_path = OUT / "C3G_Q2_R1_O15_CANDIDATE_EQUIVALENCE_AUDIT.md"
    json_path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    md_path.write_text(
        f"""# C3G-Q2-R1 O1.5 Candidate Equivalence Audit

Status: `{report['status']}`

- Outcome-effective K: `{len(outcome_patterns)}/7`
- Exact action-sequence classes: `{len(action_hash_patterns)}/7`
- Continuous action-fingerprint effective rank: `{action_effective_rank:.3f}`
- Candidate 1 missed Base-failure parent: `{report['outcome_equivalence']['candidate_1_3_6_missed_failure_parents']['1']}`
- Candidate 3 missed Base-failure parent: `{report['outcome_equivalence']['candidate_1_3_6_missed_failure_parents']['3']}`
- Candidate 6 missed Base-failure parent: `{report['outcome_equivalence']['candidate_1_3_6_missed_failure_parents']['6']}`
- Candidate 1 vs Base exact McNemar p: `{report['parent_level_statistics']['candidate_1_vs_base']['exact_mcnemar_two_sided_p']:.8f}`
- Candidate 1 Harm: `0/13`; 95% one-sided upper bound `{report['parent_level_statistics']['candidate_1_vs_base']['harm_rate_success_parents']['one_sided_95_upper']:.2%}`
- Exact-restore checks: `{sum(restore_checks.values())}/{len(restore_checks)}`

Candidates 2 and 7 are exact realized-behavior duplicates under the fixed 50%
execution window even though their descriptors differ. Candidates 1 and 3 are a
near-behavior pair: they differ by a 5 mm descriptor variant and very small actions,
but miss different failure parents. Candidate 6 is behaviorally distinct.

Candidate 5's two Harm cases share a physical pattern: transport was reached, the
bowl was later dropped/slipped during frozen-policy continuation, and the bowl
collided with the table/scene.

M4 is development evidence because its outcomes were used to identify Candidate 1.
The next step is a perturbation feasibility/range pilot with Candidate 1 frozen and
no candidate reselection; it is not a generalization experiment.
""",
        encoding="utf-8",
    )
    print(json.dumps({"status": report["status"], "json": str(json_path), "markdown": str(md_path)}))


if __name__ == "__main__":
    main()
