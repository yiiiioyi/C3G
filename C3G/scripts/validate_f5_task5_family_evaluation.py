"""Independent validator for F5 task5 family evaluation; does not import the runner."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any, Mapping

import numpy as np

from c3g.data.real_fresh_lineage import action_array_hash
from c3g.experiments.f2_r2_instrumented_replay import _json
from c3g.policy.service_preflight import ExternalPolicyServiceClient, ExternalPolicyServiceConfig
from c3g.utils.hashing import sha256_file, sha256_json


OUT = "outputs/f5_task5_generator_family_evaluation"
PARENTS = (1, 2, 3, 5)
K8 = (
    "FULL_GRAPH_K8", "OBJECT_CENTRIC_GEOMETRY_ONLY_K8",
    "WORLD_FRAME_GEOMETRY_ONLY_K8", "MAGNITUDE_MATCHED_BLIND_K8",
)
ALL_FAMILIES = (*K8, "TIME_MATCHED_HOLD")
ROW_FILES = {
    "OBJECT_CENTRIC_GEOMETRY_ONLY_K8": "oc_geometry_only_branch_rows.jsonl",
    "WORLD_FRAME_GEOMETRY_ONLY_K8": "world_frame_branch_rows.jsonl",
    "MAGNITUDE_MATCHED_BLIND_K8": "blind_branch_rows.jsonl",
    "TIME_MATCHED_HOLD": "hold_branch_rows.jsonl",
}
STABLE_FIELDS = (
    "initial_closure_hash", "initial_observation_tree_hash", "initial_observation_bytes_hash",
    "treatment_fingerprint", "terminal_success", "termination_reason", "environment_step_count",
    "provider_request_count", "action_sequence_hash", "final_closure_hash", "final_observation_hash",
    "maximum_reached_stage", "failure_type", "intervention_duration", "continuation_duration",
    "action_path_object_pose_reads", "action_path_graph_target_reads", "action_path_source_world_target_reads",
)
REQUIRED_FILES = {
    "family_protocol.json", "candidate_family_mapping.jsonl", "full_graph_reuse_inventory.json",
    "oc_geometry_only_branch_rows.jsonl", "world_frame_branch_rows.jsonl", "blind_branch_rows.jsonl",
    "hold_branch_rows.jsonl", "family_pair_summaries.json", "family_parent_summaries.json",
    "family_overlap_analysis.json", "unique_family_rescue.json", "causal_route_decision.json",
    "F5_TASK5_FAMILY_REPORT.json", "F5_TASK5_FAMILY_REPORT.md",
    "F5_TASK5_FAMILY_MANIFEST.json", "F5_TASK5_FAMILY_EXECUTION.log",
}


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def stable_pairs(family: str, branches: list[dict[str, Any]], coordinates: list[tuple[int, int | None]]) -> list[dict[str, Any]]:
    result = []
    for parent, candidate in coordinates:
        repeats = sorted([row for row in branches if row["family_id"] == family and row["parent_id"] == parent and row["candidate_id"] == candidate], key=lambda row: row["repeat"])
        exact = {field: len({json.dumps(row[field], sort_keys=True) for row in repeats}) == 1 for field in STABLE_FIELDS}
        stable = len(repeats) == 3 and [row["repeat"] for row in repeats] == [0, 1, 2] and all(exact.values())
        success = stable and all(row["terminal_success"] for row in repeats)
        result.append({
            "family_id": family, "parent_id": parent, "candidate_id": candidate,
            "repeat_count": len(repeats), "exact_fields": exact, "stable": stable,
            "stable_success": success,
            "truth": "STABLE_SUCCESS" if success else "STABLE_FAILURE" if stable else "NONDETERMINISTIC",
        })
    return result


def metrics(family: str, pairs: list[dict[str, Any]], branches: list[dict[str, Any]], k: int) -> dict[str, Any]:
    successes = [row for row in pairs if row["stable_success"]]
    base = {row["parent_id"]: row["stable_success"] for row in pairs if row["candidate_id"] == 0}
    oracle = {row["parent_id"] for row in successes}
    rescue = {parent for parent in PARENTS if not base.get(parent, False) and any(row["parent_id"] == parent and row["candidate_id"] not in {0, None} and row["stable_success"] for row in pairs)}
    if family == "TIME_MATCHED_HOLD":
        rescue = {row["parent_id"] for row in successes}; oracle = set(rescue); base = {parent: False for parent in PARENTS}
    return {
        "completed_branches": len(branches), "stable_candidate_pairs": sum(row["stable"] for row in pairs),
        "stable_successful_pairs": len(successes), "stable_rescue_parents": len(rescue),
        "rescue_parent_ids": sorted(rescue), "opportunity_at_8": len(rescue) / 4,
        "oracle_at_8": len(oracle) / 4, "oracle_at_8_count": len(oracle),
        "base_success": sum(base.values()) / 4, "base_success_count": sum(base.values()),
        "oracle_minus_base": len(oracle) / 4 - sum(base.values()) / 4,
        "mean_effective_k": float(k),
        "branch_success_rate": sum(row["terminal_success"] for row in branches) / len(branches),
        "mean_intervention_duration": float(np.mean([row["intervention_duration"] for row in branches])),
        "mean_continuation_duration": float(np.mean([row["continuation_duration"] for row in branches])),
    }


def comparison(first: str, second: str, pairs: list[dict[str, Any]]) -> dict[str, Any]:
    a = {(row["parent_id"], row["candidate_id"]): row["stable_success"] for row in pairs if row["family_id"] == first}
    b = {(row["parent_id"], row["candidate_id"]): row["stable_success"] for row in pairs if row["family_id"] == second}
    keys = sorted(set(a) & set(b)); sa = {key for key in keys if a[key]}; sb = {key for key in keys if b[key]}
    pa, pb = {key[0] for key in sa if key[1] != 0}, {key[0] for key in sb if key[1] != 0}
    return {
        "first_family": first, "second_family": second,
        "pair_level": {"first_wins": sum(a[key] and not b[key] for key in keys), "first_losses": sum(not a[key] and b[key] for key in keys), "ties": sum(a[key] == b[key] for key in keys)},
        "parent_level": {"first_wins": len(pa - pb), "first_losses": len(pb - pa), "ties": 4 - len(pa - pb) - len(pb - pa)},
        "success_pair_overlap": [list(key) for key in sorted(sa & sb)],
        "jaccard_overlap": len(sa & sb) / len(sa | sb) if sa | sb else 1.0,
        "first_unique_stable_successful_pairs": [list(key) for key in sorted(sa - sb)],
        "second_unique_stable_successful_pairs": [list(key) for key in sorted(sb - sa)],
        "first_unique_rescue_parents": sorted(pa - pb), "second_unique_rescue_parents": sorted(pb - pa),
    }


def route(family_metrics: Mapping[str, Mapping[str, Any]], pairs: list[dict[str, Any]]) -> dict[str, Any]:
    full, oc, world, blind, hold = (family_metrics[name] for name in ALL_FAMILIES)
    success_set = lambda family: {(row["parent_id"], row["candidate_id"]) for row in pairs if row["family_id"] == family and row["stable_success"]}
    oc_only = sorted(key for key in success_set(K8[1]) - success_set(K8[2]) - success_set(K8[3]) if key[1] != 0)
    event = full["stable_rescue_parents"] >= oc["stable_rescue_parents"] + 1 and full["stable_successful_pairs"] >= oc["stable_successful_pairs"] + 2
    object_advantage = oc["stable_rescue_parents"] >= world["stable_rescue_parents"] + 1 or oc["stable_rescue_parents"] >= blind["stable_rescue_parents"] + 1 or oc["stable_successful_pairs"] >= world["stable_successful_pairs"] + 2 or oc["stable_successful_pairs"] >= blind["stable_successful_pairs"] + 2
    object_centric = oc["stable_rescue_parents"] >= 2 and object_advantage and bool(oc_only)
    close = oc["stable_rescue_parents"] == world["stable_rescue_parents"] and abs(oc["stable_successful_pairs"] - world["stable_successful_pairs"]) <= 1
    structured_above = max(oc["stable_rescue_parents"], world["stable_rescue_parents"]) >= blind["stable_rescue_parents"] + 1 or max(oc["stable_successful_pairs"], world["stable_successful_pairs"]) >= blind["stable_successful_pairs"] + 2
    structured = close and structured_above
    best = max((oc, world), key=lambda row: (row["stable_rescue_parents"], row["stable_successful_pairs"]))
    generic = blind["stable_rescue_parents"] == best["stable_rescue_parents"] and best["stable_successful_pairs"] - blind["stable_successful_pairs"] <= 1
    none = all(family_metrics[name]["stable_rescue_parents"] == 0 for name in (*K8[1:], "TIME_MATCHED_HOLD"))
    primary = (
        "TASK5_FAMILY_LEVEL_RECOVERY_NOT_REPRODUCED" if none else
        "TASK5_GENERIC_PERTURBATION_EXPLANATION_NOT_REJECTED" if generic else
        "TASK5_EVENT_FACTORIZATION_SUPPORTED" if event else
        "TASK5_OBJECT_CENTRIC_BASIN_STEERING_SUPPORTED" if object_centric else
        "TASK5_STRUCTURED_GEOMETRIC_BASIN_STEERING_SUPPORTED" if structured else
        "TASK5_FAMILY_CAUSAL_ATTRIBUTION_INCONCLUSIVE"
    )
    return {
        "primary_route": primary,
        "route_tests": {
            "A_event_factorization_supported": event,
            "B_object_centric_basin_steering_supported": object_centric,
            "C_structured_geometry_supported_object_centric_unsupported": structured,
            "D_generic_perturbation_explanation_not_rejected": generic,
            "E_no_family_level_rescue": none,
        },
        "oc_only_stable_pairs": [list(key) for key in oc_only],
        "event_factorization_removed_from_main_method": not event,
        "object_centric_causal_claim_supported": object_centric,
        "multitask_expansion_authorized_not_run": primary in {"TASK5_OBJECT_CENTRIC_BASIN_STEERING_SUPPORTED", "TASK5_STRUCTURED_GEOMETRIC_BASIN_STEERING_SUPPORTED"},
        "stop_structured_generator_claim": primary == "TASK5_GENERIC_PERTURBATION_EXPLANATION_NOT_REJECTED",
    }


def validate(root: Path) -> dict[str, Any]:
    output = root / OUT
    protocol = _json(output / "family_protocol.json")
    execution = _json(root / "F5_TASK5_FAMILY_EXECUTION_PROTOCOL.json")
    report = _json(output / "F5_TASK5_FAMILY_REPORT.json")
    mapping = jsonl(output / "candidate_family_mapping.jsonl")
    mapping_by = {(row["parent_id"], row["candidate_id"]): row for row in mapping}
    branches = []
    for family, filename in ROW_FILES.items():
        family_rows = jsonl(output / filename)
        branches.extend(family_rows)
    checks: dict[str, bool] = {}
    checks["required_formal_files_present"] = REQUIRED_FILES <= {path.name for path in output.iterdir() if path.is_file()}
    checks["original_f4_files_unchanged"] = all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in protocol["frozen_history_sha256"].items()) and report["frozen_history_before_sha256"] == report["frozen_history_after_sha256"] == protocol["frozen_history_sha256"]
    original_manifest_exact = True
    for relative in ("outputs/f4_task5_generator_go_no_go/F4_TASK5_MANIFEST.json", "outputs/f4_task5_mechanism_attribution/F4_TASK5_MECHANISM_MANIFEST.json"):
        manifest = _json(root / relative); directory = (root / relative).parent
        original_manifest_exact &= sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"}) == manifest["manifest_sha256"]
        original_manifest_exact &= all((directory / path).is_file() and sha256_file(directory / path) == digest for path, digest in manifest["files_sha256"].items())
    checks["original_manifests_canonical_and_files_exact"] = original_manifest_exact
    checks["execution_locked_inputs_exact"] = all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in execution["locked_input_sha256"].items())
    checks["execution_locked_sources_exact"] = all((root / path).is_file() and sha256_file(root / path) == digest for path, digest in execution["locked_source_sha256"].items())
    checks["source_lock_ancestor"] = subprocess.run(["git", "merge-base", "--is-ancestor", execution["source_lock_commit"], "HEAD"], cwd=root).returncode == 0
    coordinates = {(parent, candidate) for parent in PARENTS for candidate in range(8)}
    checks["four_canonical_parents_and_32_coordinates_exact"] = len(mapping) == 32 and set(mapping_by) == coordinates
    checks["candidate_one_to_one_mapping_exact"] = len({row["mapping_fingerprint"] for row in mapping}) == 32 and all(row["mapping_fingerprint"] == sha256_json({key: value for key, value in row.items() if key != "mapping_fingerprint"}) and row["mapping_outcome_fields_read"] == 0 for row in mapping)
    inventory = _json(output / "full_graph_reuse_inventory.json")
    reuse_exact = inventory["branch_count"] == 96 and inventory["formal_full_graph_reruns"] == 0 and len(inventory["rows"]) == 96
    for row in inventory["rows"]:
        path = root / row["branch_manifest_path"]
        manifest = _json(path)
        reuse_exact &= sha256_file(path) == row["branch_manifest_file_sha256"]
        reuse_exact &= manifest["manifest_sha256"] == row["branch_manifest_embedded_sha256"]
    checks["full_graph_96_read_only_reuse_exact"] = reuse_exact and report["formal_full_graph_reused_branches"] == 96 and report["formal_full_graph_reruns"] == 0
    magnitude_exact = True
    for (parent, candidate), item in mapping_by.items():
        for repeat in range(3):
            step_path = root / f"outputs/f4_task5_generator_go_no_go/branches/row-{parent:02d}/candidate-{candidate:02d}/repeat-{repeat}/step_rows.jsonl"
            reference = np.asarray([row["environment_action"] for row in jsonl(step_path) if str(row["phase"]).startswith("skill/")], dtype=np.float64).reshape(-1, 7)
            magnitude_exact &= action_array_hash(reference) == item["full_graph_reference"]["intervention_action_hash"]
            magnitude_exact &= np.allclose(np.linalg.norm(reference[:, :3], axis=1), item["translation_magnitude_sequence"], atol=1e-15)
            magnitude_exact &= np.allclose(np.linalg.norm(reference[:, 3:6], axis=1), item["rotation_magnitude_sequence"], atol=1e-15)
        blind = np.asarray(item["blind_descriptor"]["environment_actions"], dtype=np.float64).reshape(-1, 7)
        magnitude_exact &= np.allclose(np.linalg.norm(blind[:, :3], axis=1), item["translation_magnitude_sequence"], atol=1e-15)
        magnitude_exact &= np.allclose(np.linalg.norm(blind[:, 3:6], axis=1), item["rotation_magnitude_sequence"], atol=1e-15)
        magnitude_exact &= item["translation_magnitude_hash"] == sha256_json(item["translation_magnitude_sequence"])
        magnitude_exact &= item["rotation_magnitude_hash"] == sha256_json(item["rotation_magnitude_sequence"])
        reference_gripper = np.asarray(item["gripper_authority"]["full_graph_commands"], dtype=np.float64)
        blind_gripper = np.asarray(item["gripper_authority"]["blind_commands"], dtype=np.float64)
        magnitude_exact &= np.array_equal(reference_gripper, blind_gripper)
        magnitude_exact &= item["gripper_authority"]["change_magnitude_hash"] == sha256_json([abs(float(reference_gripper[index] - reference_gripper[index - 1])) for index in range(1, len(reference_gripper))])
        magnitude_exact &= int(item["blind_descriptor"]["seed"]) == int.from_bytes(hashlib.sha256(item["blind_descriptor"]["seed_material"].encode()).digest()[:8], "big")
    checks["action_magnitude_and_blind_seed_matching"] = bool(magnitude_exact)
    expected_counts = {K8[1]: 96, K8[2]: 96, K8[3]: 96, "TIME_MATCHED_HOLD": 12}
    checks["exact_300_new_branch_coordinates"] = len(branches) == 300 and all(sum(row["family_id"] == family for row in branches) == count for family, count in expected_counts.items()) and len({row["branch_id"] for row in branches}) == 300
    checks["same_parent_snapshot_identity"] = all(row["initial_closure_hash"] == mapping_by[(row["parent_id"], row["candidate_id"])]["continuation_authority"]["parent_snapshot_closure_sha256"] and row["initial_observation_bytes_hash"] == mapping_by[(row["parent_id"], row["candidate_id"])]["continuation_authority"]["parent_observation_bytes_sha256"] for row in branches if row["candidate_id"] is not None)
    duration_exact = all(row["intervention_duration"] == (mapping_by[(row["parent_id"], row["candidate_id"])]["duration"] if row["candidate_id"] is not None else protocol["hold_duration_authority"]["durations_by_parent"][str(row["parent_id"])]) and row["continuation_start_timestep"] == ({1: 30, 2: 40, 3: 30, 5: 300}[row["parent_id"]] + row["intervention_duration"]) and row["final_environment_timestep"] == row["continuation_start_timestep"] + row["continuation_duration"] for row in branches)
    checks["duration_and_continuation_matching"] = duration_exact
    branch_manifests_exact = True
    isolation_exact = True
    blind_steps_exact = True
    for row in branches:
        slug = {K8[1]: "oc_geometry_only", K8[2]: "world_frame", K8[3]: "blind", "TIME_MATCHED_HOLD": "hold"}[row["family_id"]]
        candidate = f"candidate-{row['candidate_id']:02d}" if row["candidate_id"] is not None else "canonical-hold"
        directory = output / "branches" / slug / f"row-{row['parent_id']:02d}" / candidate / f"repeat-{row['repeat']}"
        manifest = _json(directory / "branch_manifest.json")
        branch_manifests_exact &= sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"}) == manifest["manifest_sha256"]
        branch_manifests_exact &= all(sha256_file(directory / path) == digest for path, digest in manifest["files_sha256"].items())
        steps = jsonl(directory / "step_rows.jsonl")
        intervention = [step for step in steps if step["phase"] == "family_intervention"]
        isolation = [step["action_path_isolation"] for step in intervention]
        if row["family_id"] == K8[1] and row["candidate_id"] != 0:
            isolation_exact &= row["action_path_object_pose_reads"] == row["intervention_duration"] and row["action_path_graph_target_reads"] == row["intervention_duration"] and row["action_path_source_world_target_reads"] == 0 and all(item["object_pose_read"] and item["graph_target_read"] and not item["source_world_target_read"] for item in isolation)
        elif row["family_id"] == K8[2] and row["candidate_id"] != 0:
            isolation_exact &= row["action_path_object_pose_reads"] == row["action_path_graph_target_reads"] == 0 and row["action_path_source_world_target_reads"] == row["intervention_duration"] and all(not item["object_pose_read"] and not item["graph_target_read"] and item["source_world_target_read"] for item in isolation)
        else:
            isolation_exact &= row["action_path_object_pose_reads"] == row["action_path_graph_target_reads"] == row["action_path_source_world_target_reads"] == 0 and all(not item["object_pose_read"] and not item["graph_target_read"] and not item["source_world_target_read"] for item in isolation)
        if row["family_id"] == K8[3]:
            expected = np.asarray(mapping_by[(row["parent_id"], row["candidate_id"])]["blind_descriptor"]["environment_actions"], dtype=np.float64).reshape(-1, 7)
            actual = np.asarray([step["environment_action"] for step in intervention], dtype=np.float64).reshape(-1, 7)
            blind_steps_exact &= actual.shape == expected.shape and np.allclose(actual, expected, atol=1e-15)
        for provider in jsonl(directory / "provider_rows.jsonl"):
            isolation_exact &= provider["privileged_fields_in_request"] == []
    checks["branch_manifests_and_files_exact"] = branch_manifests_exact
    checks["family_action_path_isolation"] = isolation_exact
    checks["blind_executed_actions_exact"] = blind_steps_exact
    full_pairs = [{
        "family_id": K8[0], "parent_id": int(row["parent_row"]), "candidate_id": int(row["candidate_index"]),
        "repeat_count": int(row["repeat_count"]), "exact_fields": row["exact_fields"], "stable": bool(row["stable"]),
        "stable_success": bool(row["stable_success"]), "truth": row["truth"],
    } for row in jsonl(root / "outputs/f4_task5_generator_go_no_go/F4_TASK5_PAIR_STABILITY_ROWS.jsonl")]
    pairs = list(full_pairs)
    for family in K8[1:]:
        pairs.extend(stable_pairs(family, branches, sorted(coordinates)))
    pairs.extend(stable_pairs("TIME_MATCHED_HOLD", branches, [(parent, None) for parent in PARENTS]))
    stored_pairs = _json(output / "family_pair_summaries.json")
    checks["repeat_stability_and_pair_inventory_recomputed"] = stored_pairs["pair_rows"] == pairs and all(row["stable"] for row in pairs)
    original_rows = jsonl(root / "outputs/f4_task5_generator_go_no_go/F4_TASK5_BRANCH_ROWS.jsonl")
    full_branches = []
    for row in original_rows:
        duration = mapping_by[(int(row["parent_row"]), int(row["candidate_index"]))]["duration"]
        full_branches.append({**row, "family_id": K8[0], "parent_id": int(row["parent_row"]), "candidate_id": int(row["candidate_index"]), "repeat": int(row["repeat_index"]), "intervention_duration": duration, "continuation_duration": int(row["final_environment_timestep"]) - int(row["initial_environment_timestep"]) - duration})
    recomputed_metrics = {K8[0]: metrics(K8[0], [row for row in pairs if row["family_id"] == K8[0]], full_branches, 8)}
    for family in K8[1:]:
        recomputed_metrics[family] = metrics(family, [row for row in pairs if row["family_id"] == family], [row for row in branches if row["family_id"] == family], 8)
    recomputed_metrics["TIME_MATCHED_HOLD"] = metrics("TIME_MATCHED_HOLD", [row for row in pairs if row["family_id"] == "TIME_MATCHED_HOLD"], [row for row in branches if row["family_id"] == "TIME_MATCHED_HOLD"], 1)
    checks["family_metrics_and_parent_opportunity_recomputed"] = stored_pairs["family_metrics"] == recomputed_metrics and report["family_metrics"] == recomputed_metrics
    parent_rows = []
    for family in ALL_FAMILIES:
        family_pairs = [row for row in pairs if row["family_id"] == family]
        for parent in PARENTS:
            rows = [row for row in family_pairs if row["parent_id"] == parent]
            parent_rows.append({
                "family_id": family, "parent_id": parent,
                "stable_successful_pairs": sum(row["stable_success"] for row in rows),
                "stable_rescue": any(row["stable_success"] and row["candidate_id"] not in {0, None} for row in rows) if family != "TIME_MATCHED_HOLD" else any(row["stable_success"] for row in rows),
            })
    checks["family_parent_summaries_recomputed"] = _json(output / "family_parent_summaries.json") == {"parent_rows": parent_rows}
    comparisons = [comparison(K8[0], K8[1], pairs), comparison(K8[1], K8[2], pairs), comparison(K8[1], K8[3], pairs), comparison(K8[2], K8[3], pairs)]
    success_sets = {family: {(row["parent_id"], row["candidate_id"]) for row in pairs if row["family_id"] == family and row["stable_success"]} for family in K8}
    overlap = {"comparisons": comparisons, "success_pair_sets": {family: [list(key) for key in sorted(values)] for family, values in success_sets.items()}}
    unique = {"family_unique_stable_successful_pairs": {family: [list(key) for key in sorted(values - set().union(*(other for name, other in success_sets.items() if name != family)))] for family, values in success_sets.items()}, "family_unique_rescue_parents": {}}
    parent_sets = {family: {key[0] for key in values if key[1] != 0} for family, values in success_sets.items()}
    unique["family_unique_rescue_parents"] = {family: sorted(values - set().union(*(other for name, other in parent_sets.items() if name != family))) for family, values in parent_sets.items()}
    checks["paired_comparisons_and_overlap_recomputed"] = _json(output / "family_overlap_analysis.json") == overlap and report["paired_comparisons"] == comparisons
    checks["unique_family_rescue_recomputed"] = _json(output / "unique_family_rescue.json") == unique and report["unique_family_rescue"] == unique
    recomputed_route = route(recomputed_metrics, pairs)
    checks["causal_route_recomputed"] = _json(output / "causal_route_decision.json") == recomputed_route and report["causal_route_decision"] == recomputed_route and report["status"] == recomputed_route["primary_route"]
    checks["terminal_and_no_post_terminal_execution"] = all(row["termination_reason"] in {"SUCCESS", "TIME_LIMIT"} and row["post_terminal_env_step_count"] == row["post_terminal_provider_request_count"] == 0 for row in branches)
    checks["forbidden_runs_and_retry_zero"] = report["formal_full_graph_reruns"] == report["critic_training_runs"] == report["selector_training_runs"] == report["generator_parameter_tuning"] == report["new_task_count"] == report["new_source_trajectory_count"] == report["new_candidate_family_after_result_inspection"] == 0 and report["automatic_retry"] is False
    base_protocol = _json(root / "F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json")
    service = ExternalPolicyServiceClient(ExternalPolicyServiceConfig.from_mapping(_json(root / base_protocol["authority"]["service_config"])))
    health = dict(service.health()); identity_sha = sha256_json(service.identity().to_dict())
    checks["service_identity_exact"] = health.get("status") == "healthy" and identity_sha == report["service_identity_sha256"] == execution["required_service_identity_sha256"]
    manifest = _json(output / "F5_TASK5_FAMILY_MANIFEST.json")
    expected_files = {str(path.relative_to(output)): sha256_file(path) for path in sorted(output.rglob("*")) if path.is_file() and path.name not in {"F5_TASK5_FAMILY_MANIFEST.json", "F5_TASK5_FAMILY_INDEPENDENT_VALIDATION.json"}}
    checks["formal_manifest_canonical_and_files_exact"] = sha256_json({key: value for key, value in manifest.items() if key != "manifest_sha256"}) == manifest["manifest_sha256"] and manifest["files_sha256"] == expected_files
    validation_pass = all(checks.values())
    result = {
        "schema_version": "c3g_f5_task5_family_independent_validation_v1",
        "status": report["status"] if validation_pass else "F5_TASK5_FAMILY_VALIDATION_FAILED",
        "validation_pass": validation_pass, "checks": checks,
        "recomputed": {"family_metrics": recomputed_metrics, "causal_route_decision": recomputed_route},
        "original_f4_unchanged": checks["original_f4_files_unchanged"],
        "formal_full_graph_reruns": 0, "critic_training_runs": 0, "new_task_count": 0,
        "material_passport": {"origin_skill": "academic-research-suite/experiment-agent", "origin_mode": "validate", "verification_status": "VERIFIED" if validation_pass else "RED_FLAG"},
    }
    path = output / "F5_TASK5_FAMILY_INDEPENDENT_VALIDATION.json"
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    temporary.replace(path)
    return result


if __name__ == "__main__":
    result = validate(Path(__file__).resolve().parents[1])
    print(json.dumps(result, sort_keys=True))
    raise SystemExit(0 if result["validation_pass"] else 1)
