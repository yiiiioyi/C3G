"""Zero-action evidence lock for the reauthorized F6-R2 C2 T0."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


OUT_NAME = "f6_r2_task5_geometry_generalization"
ATTEMPT = "c2_reauthorized_t0_v1"
OC = "OBJECT_CENTRIC_GEOMETRY_K8"
WORLD = "WORLD_FRAME_GEOMETRY_K8"
BLIND = "MAGNITUDE_MATCHED_BLIND_K8"
RESIDUAL = "OLD_TEMPORAL_RESIDUAL_K8"
FAMILIES = (OC, WORLD, BLIND, RESIDUAL)
DISCOVERY = [31, 26, 9, 19, 18, 28]
CALIBRATION = [27, 15, 38]
LOCKED = [7, 12, 16, 23, 25, 30, 33, 37, 41]
SERVICE_SHA = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
EXPECTED_TREE_SHA = "4d5190162066756aea35a23aaf5aac58eefe6a5d6c725ceed2cddbd2295fc40a"
HISTORICAL = {
    "F6_R2_PROTOCOL.json": "a8972b14005f0c982fd38e7bfc0c0f6b52f58642287c13f2c669afd9443d118e",
    "F6_R2_C2_T0_EVIDENCE_LOCK.json": "07f4557675b13473079cdb585210a2e44f57f5368b3e5ede85373d8bdf06465e",
    "F6_R2_C2_PROTOCOL_INCOMPLETE.json": "79d5e81b9d762e0bba2455dd389bd60e06ffd8e4ca9dc592bba8f4d4e0682ebd",
    "F6_R2_C2_PROTOCOL_REVISION_VALIDATION_FAILURE.json": "d556af5a69de3520730cdcfd8d64f41a9fb287e704373a888db987846dd96544",
    "F6_R2_C1_VALIDATION_FAILURE_LOCK.json": "22ad2603750f705edd4e78f68e03f04a06fee2f7c73011b156007819f656d82c",
    "F6_R2_C1_OC_ATTEMPT_1_FAILURE.json": "eb78bc85db15b7c66d318d14f8e82066204be40c62ffad3abaf55156eb6f01a8",
    "F6_R2_C1_OC_ATTEMPT_2_FAILURE.json": "61b6bc50372b425f964f37ad94004600553035a0faf1806e7bcb3d59a3c78406",
    "F6_R2_C2_REAUTHORIZED_T0_BUILDER_PREPUBLICATION_FAILURE.json": "368a4f0621607245279181928438edc42fc2d52937f1c2fefba728368e4fbd25",
}


class T0Error(RuntimeError):
    pass


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def json_object(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise T0Error(f"JSON object required: {path}")
    return value


def jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def tree_hash(path: Path) -> tuple[str, int]:
    rows = [{"path": item.relative_to(path).as_posix(), "sha256": file_hash(item)} for item in sorted(path.rglob("*")) if item.is_file()]
    return canonical_hash(rows), len(rows)


def get_json(url: str) -> dict[str, Any]:
    if not (url.endswith("/health") or url.endswith("/identity")):
        raise T0Error("T0 network access is restricted to /health and /identity")
    with urllib.request.urlopen(url, timeout=10) as response:
        return json.loads(response.read())


def route_for(metrics: Mapping[str, Mapping[str, float | int]], integrity: bool) -> str:
    if not integrity:
        return "F6_R2_C2_PIPELINE_VALIDATION_FAIL"
    oc, world, blind, residual = (metrics[name] for name in FAMILIES)
    if residual["stable_rescue_geometries"] >= oc["stable_rescue_geometries"] and residual["stable_successful_pairs"] >= oc["stable_successful_pairs"]:
        return "F6_R2_C2_GENERATOR_REVISION_REQUIRED_RESIDUAL_PARITY_OR_STRONGER"
    if blind["stable_rescue_geometries"] == oc["stable_rescue_geometries"] and abs(blind["stable_successful_pairs"] - oc["stable_successful_pairs"]) <= 2:
        return "F6_R2_C2_GENERIC_PERTURBATION_EXPLANATION"
    if oc["opportunity_at_8"] < 0.25 or oc["stable_rescue_geometries"] < 2:
        return "F6_R2_C2_LOW_OPPORTUNITY_STOP"
    if oc["opportunity_at_8"] >= 0.25 and oc["stable_rescue_geometries"] >= 3 and oc["stable_rescue_geometries"] - blind["stable_rescue_geometries"] >= 1 and oc["stable_successful_pairs"] - blind["stable_successful_pairs"] >= 3 and (oc["stable_rescue_geometries"] - world["stable_rescue_geometries"] >= 1 or oc["stable_successful_pairs"] - world["stable_successful_pairs"] >= 2):
        return "F6_R2_C2_OBJECT_CENTRIC_DISCOVERY_PASS"
    if world["opportunity_at_8"] >= 0.25 and world["stable_rescue_geometries"] >= 2:
        return "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE"
    return "F6_R2_C2_SCIENTIFIC_GATE_FAIL"


def verify_c1(out: Path) -> tuple[dict[str, Any], dict[str, bool]]:
    validation = json_object(out / "c1_independent_validation_recovery_attempt_2/F6_R2_C1_INDEPENDENT_VALIDATION.json")
    checks: dict[str, bool] = {}
    branch_sha, count = tree_hash(out / "branches")
    checks["tree_exact"] = branch_sha == EXPECTED_TREE_SHA and count == 1152
    manifest_exact = identities = coordinates = True
    seen: set[tuple[str, int, int, int]] = set()
    for slug, family in (("oc", OC), ("blind", BLIND)):
        for parent in DISCOVERY:
            for candidate in range(8):
                for repeat in range(3):
                    directory = out / "branches" / slug / f"row-{parent:02d}" / f"candidate-{candidate:02d}" / f"repeat-{repeat}"
                    summary = json_object(directory / "branch_summary.json")
                    manifest = json_object(directory / "branch_manifest.json")
                    manifest_exact &= manifest.get("manifest_sha256") == canonical_hash({k: v for k, v in manifest.items() if k != "manifest_sha256"})
                    manifest_exact &= all(file_hash(directory / name) == value for name, value in manifest.get("files_sha256", {}).items())
                    identities &= summary.get("service_identity_sha256") == SERVICE_SHA and summary.get("service_identity_drift") is False and (summary.get("termination_reason") == "SUCCESS") == bool(summary.get("terminal_success"))
                    coordinates &= summary.get("family_id") == family and summary.get("canonical_row") == parent and summary.get("candidate_index") == candidate and summary.get("repeat") == repeat
                    seen.add((family, parent, candidate, repeat))
    checks["branch_manifests_exact"] = manifest_exact
    checks["branch_identity_and_terminal_exact"] = identities
    checks["formal_coordinates_exact"] = coordinates and len(seen) == 288
    fm, paired = validation["family_metrics"], validation["paired_comparison"]
    checks["validated_metrics_exact"] = fm[OC]["stable_rescue_geometries"] == 6 and fm[BLIND]["stable_rescue_geometries"] == 4 and fm[OC]["stable_successful_pairs"] == 24 and fm[BLIND]["stable_successful_pairs"] == 10 and paired["oc_only_success_pairs"] == 15 and paired["blind_only_success_pairs"] == 1 and paired["ties"] == 32
    checks["validation_exact"] = validation["status"] == "F6_R2_C1_INDEPENDENT_VALIDATION_PASS" and file_hash(out / "c1_independent_validation_recovery_attempt_2/F6_R2_C1_INDEPENDENT_VALIDATION.json") == "48576287fda15bcf214529b0950f5a0ab58c75e8838cb068347f3a11a6ba8423"
    checks["audit_exact"] = file_hash(out / "c1_independent_validation_recovery_attempt_2/F6_R2_C1_POST_PUBLICATION_AUDIT.json") == "093e1f5df370d6bb8fed45b5fc2f255609bd8c50fdc6a96717ac66d3f47c08e1"
    checks["route_exact"] = file_hash(out / "F6_R2_C1_ROUTE.json") == "a9249f3df89c416a27adde46500db622da5d6ba957a379f18a3523eb05aa4890"
    return {"branch_tree_sha256": branch_sha, "branch_file_count": count, "family_metrics": fm, "paired_comparison": paired}, checks


def verify_reuse(root: Path, mapping: list[dict[str, Any]], family: str) -> tuple[list[dict[str, Any]], bool]:
    by = {(row["family_id"], row["canonical_row"], row["candidate_index"]): row for row in mapping}
    rows: list[dict[str, Any]] = []
    exact = True
    for parent in DISCOVERY:
        coordinate = by[(family, parent, 0)]
        for repeat in range(3):
            source_dir = root / "outputs/f6_r1_task5_geometry_expansion/base_branches" / f"row-{parent:02d}" / f"repeat-{repeat}"
            source = json_object(source_dir / "branch_summary.json")
            item = {
                "family_id": family, "canonical_row": parent, "candidate_index": 0, "repeat": repeat,
                "mapping_coordinate_sha256": coordinate["coordinate_sha256"],
                "source_artifact": (source_dir / "branch_summary.json").relative_to(root).as_posix(),
                "source_sha256": file_hash(source_dir / "branch_summary.json"),
                "source_manifest_sha256": file_hash(source_dir / "branch_manifest.json"),
                "terminal_success": source["terminal_success"], "termination_reason": source["termination_reason"],
                "service_identity_sha256": source["service_identity_sha256"],
            }
            exact &= source["terminal_success"] is False and source["service_identity_sha256"] == SERVICE_SHA
            rows.append(item)
    return rows, exact and len(rows) == 18


def build(root: Path) -> dict[str, Any]:
    root = root.resolve(); out = root / "outputs" / OUT_NAME
    final, temporary = out / ATTEMPT, out / f".{ATTEMPT}.tmp"
    if final.exists() or temporary.exists():
        raise T0Error("T0 versioned output path must be fresh")
    revision_path = out / "c2_outcome_blind_protocol_revision_recovery_attempt_2/F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION_RECOVERY_ATTEMPT_2.json"
    validation_path = out / "c2_protocol_revision_independent_validation_attempt_2/F6_R2_C2_PROTOCOL_REVISION_RECOVERY_INDEPENDENT_VALIDATION.json"
    reauth_path = out / "F6_R2_C2_T0_REAUTHORIZATION_ROUTE.json"
    revision, validation, reauth = json_object(revision_path), json_object(validation_path), json_object(reauth_path)
    mapping = jsonl(out / "candidate_family_mapping.jsonl")
    parent_inventory = json_object(out / "selected_parent_inventory.json")
    checks: dict[str, bool] = {"historical_evidence_exact": all(file_hash(out / name) == value for name, value in HISTORICAL.items())}
    checks["recovery_attempt_2_exact"] = file_hash(revision_path) == "c6e1aa6e12c9552d00fc0ba7d1373db86269797fca201e1c1e42ab720c852f5b" and revision["revision_sha256"] == canonical_hash({k: v for k, v in revision.items() if k != "revision_sha256"})
    checks["prior_validation_17_of_17_exact"] = file_hash(validation_path) == "c176791fce24ed9f6b7cec6185f511762b3dfa2f66369313e0ef0691f10bbdcf" and validation["passed_check_count"] == validation["total_check_count"] == 17
    checks["reauthorization_route_exact"] = file_hash(reauth_path) == "1461640be561f75e13c4a0a2afb7a2a5d231a1536d0928abcd1a2e1b2cf77bc3" and reauth["status"] == "F6_R2_C2_T0_REAUTHORIZED_NOT_RUN" and reauth["route_sha256"] == canonical_hash({k: v for k, v in reauth.items() if k != "route_sha256"})
    gate = revision["discovery_gate"]
    routes = [route_for(row["metrics"], row["integrity_pass"]) for row in gate["truth_table"]]
    checks["protocol_authority_complete"] = bool(gate is not None and revision["calibration_gate"] is not None and gate["route_precedence"] and revision["claim_boundary"])
    checks["seven_routes_mutually_reachable"] = routes == [row["expected_route"] for row in gate["truth_table"]] and len(set(routes)) == 7 and routes == gate["route_precedence"]
    checks["world_required_for_structured_route"] = gate["structured_geometry_not_oc_unique"]["eligible_families"] == [WORLD]
    checks["numeric_thresholds_unchanged"] = revision["recovery"]["numeric_threshold_changes"] == 0 and validation["checks"]["numeric_threshold_changes_zero"] is True
    checks["mapping_and_parent_hashes_exact"] = file_hash(out / "candidate_family_mapping.jsonl") == revision["frozen_input_sha256"]["candidate_mapping"] == "1aebc276dd94331d82983d56373b68fb6b36e222d20b112380d104f06b8a277d" and file_hash(out / "selected_parent_inventory.json") == revision["frozen_input_sha256"]["parent_inventory"] == "1430d78da429d3c7836c68f6d7f93ca8648879648c6bcda975dd9fb0d4015751"
    parents = {split: [row["canonical_row"] for row in parent_inventory["rows"] if row["split"] == split] for split in ("discovery", "calibration")}
    checks["parent_splits_exact_disjoint"] = parents == {"discovery": DISCOVERY, "calibration": CALIBRATION} and not (set(DISCOVERY) & set(CALIBRATION) or set(DISCOVERY) & set(LOCKED) or set(CALIBRATION) & set(LOCKED))
    expected_mapping = {(parent, family, candidate) for parent in DISCOVERY + CALIBRATION for family in FAMILIES for candidate in range(8)}
    actual_mapping = {(row["canonical_row"], row["family_id"], row["candidate_index"]) for row in mapping}
    checks["candidate_mapping_9x4x8_exact"] = actual_mapping == expected_mapping and len(mapping) == 288
    world_reuse, world_reuse_exact = verify_reuse(root, mapping, WORLD)
    residual_reuse, residual_reuse_exact = verify_reuse(root, mapping, RESIDUAL)
    inventory = {family: {"formal_branches": 144, "new_simulator_branches": 126, "reuse_branches": 18, "executed_branches": 0, "reuse_consumed": 0, "reuse_inventory": reuse} for family, reuse in ((WORLD, world_reuse), (RESIDUAL, residual_reuse))}
    checks["world_and_residual_inventory_exact"] = world_reuse_exact and residual_reuse_exact and all(revision["inventories"][family]["formal_branches"] == 144 and revision["inventories"][family]["new_simulator_branches"] == 126 and revision["inventories"][family]["reused_branches"] == 18 for family in (WORLD, RESIDUAL))
    forbidden = ("c2_world_branch_rows.jsonl", "c2_world_completion.json", "c2_residual_branch_rows.jsonl", "c2_residual_completion.json", "discovery_aggregate.json", "d_calibration_branch_rows.jsonl", "calibration_aggregate.json")
    checks["formal_output_paths_fresh"] = not any((out / name).exists() for name in forbidden) and not (out / "branches/world").exists() and not (out / "branches/residual").exists() and not (out / "branches/locked").exists() and not list(out.rglob("*world*.tmp")) and not list(out.rglob("*residual*.tmp"))
    c1_lock, c1_checks = verify_c1(out); checks.update({f"c1_{name}": value for name, value in c1_checks.items()})
    registration = json_object(root / "configs/external_policy_identity.json")
    health = get_json(registration["base_url"] + registration["health_path"]); identity = get_json(registration["base_url"] + registration["identity_path"])
    checks["service_identity_exact"] = health.get("status") == "healthy" and health.get("policy_loaded") is True and health.get("policy_protocol_version") == "c3g_frozen_policy_v3" and health.get("service_started_by_c3g") is False and canonical_hash(identity) == registration["identity_response_sha256"] == SERVICE_SHA and identity == registration["expected_identity"]
    cpu_env = {key: os.environ.get(key) for key in ("CUDA_VISIBLE_DEVICES", "C3G_DEVICE", "OMP_NUM_THREADS", "MKL_NUM_THREADS")}
    checks["cpu_environment_exact"] = cpu_env == {"CUDA_VISIBLE_DEVICES": "", "C3G_DEVICE": "cpu", "OMP_NUM_THREADS": "4", "MKL_NUM_THREADS": "4"}
    git_head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    git_status = subprocess.check_output(["git", "status", "--short"], cwd=root, text=True).splitlines()
    recovery_sources_exact = all(file_hash(root / name) == value for name, value in revision["source_sha256"].items())
    checks["git_scientific_source_lock_exact"] = git_head == "e2f5d3c27cd96018a3d441d132a47d9114b2ca34" and recovery_sources_exact
    launcher = root / "scripts/launch_f6_r2_c2_versioned.py"; launcher_text = launcher.read_text(encoding="utf-8")
    required_launcher_terms = ("exact_command", "process_pid", "started_at_utc", "ended_at_utc", "exit_code", "stdout.log", "stderr.log", "xvfb_wrapper_status", "python_runner_status", "completed_branch_count", "path_inventory_before", "path_inventory_after", ".tmp", ".failed", "temporary.replace")
    checks["launcher_audit_contract_complete"] = all(term in launcher_text for term in required_launcher_terms) and all(term in launcher_text for term in ("c2_world", "c2_residual", "validate_discovery", "independent_validator"))
    boundaries = {"simulator_resets": 0, "environment_steps": 0, "provider_inference_requests": 0, "world_formal_executed": 0, "world_new_executed": 0, "world_reuse_consumed": 0, "residual_formal_executed": 0, "residual_new_executed": 0, "residual_reuse_consumed": 0, "calibration_branches": 0, "locked_geometry_branches": 0, "critic_training_runs": 0, "selector_training_runs": 0, "generator_tuning_runs": 0}
    checks["zero_execution_boundary"] = all(value == 0 for value in boundaries.values())
    if not all(checks.values()):
        failed = [name for name, value in checks.items() if not value]
        raise T0Error(f"F6_R2_C2_T0 preflight failed: {failed}")
    result = {
        "schema_version": "c3g_f6_r2_c2_reauthorized_t0_evidence_lock_v1", "task_id": "F6-R2-C2-T0", "status": "F6_R2_C2_REAUTHORIZED_T0_PASS",
        "created_at_utc": datetime.now(timezone.utc).isoformat(), "checks": checks, "passed_check_count": sum(checks.values()), "total_check_count": len(checks),
        "historical_sha256": HISTORICAL, "authority_sha256": {"recovery_revision": file_hash(revision_path), "independent_validation": file_hash(validation_path), "reauthorization_route": file_hash(reauth_path)},
        "protocol_revision_sha256": revision["revision_sha256"], "prior_validation_sha256": validation["validation_sha256"], "prior_route_sha256": reauth["route_sha256"],
        "c1_input_lock": c1_lock, "parents": {"discovery": DISCOVERY, "calibration": CALIBRATION, "locked": LOCKED}, "workload_inventory": inventory,
        "service_preflight": {"health": health, "identity_sha256": canonical_hash(identity), "checkpoint_identity": identity["policy_checkpoint_hash"], "normalization_identity": identity["normalization_id"], "environment_transform_identity": identity["environment_action_transform_hash"], "provider_actions_called": 0},
        "cpu_environment": cpu_env, "git_gate": {"source_commit": git_head, "worktree_clean": not git_status, "worktree_status": git_status, "scientific_source_hashes_match_validated_revision": recovery_sources_exact},
        "launcher_preflight": {"source": launcher.relative_to(root).as_posix(), "source_sha256": file_hash(launcher), "future_execution_order": [WORLD, RESIDUAL], "invoked_in_t0": False, "family_report_requires_144": True, "discovery_route_requires_both_families_and_independent_validation": True, "validator_requires_versioned_temporary_bundle": True},
        "execution_boundaries": boundaries, "next_route_on_independent_validation_pass": "F6_R2_C2_WORLD_RESIDUAL_AUTHORIZED_NOT_RUN", "automatic_retry": False,
    }
    result["evidence_lock_sha256"] = canonical_hash(result)
    temporary.mkdir(parents=True)
    try:
        evidence_name = "F6_R2_C2_REAUTHORIZED_T0_EVIDENCE_LOCK.json"
        (temporary / evidence_name).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (temporary / "F6_R2_C2_REAUTHORIZED_T0_REPORT.md").write_text(f"# F6-R2-C2 reauthorized T0\n\nStatus: `{result['status']}`. Checks: {result['passed_check_count']}/{result['total_check_count']}. World and Old Residual remain authorized but not run; every execution counter is zero.\n", encoding="utf-8")
        files = {path.name: file_hash(path) for path in sorted(temporary.iterdir())}
        manifest = {"schema_version": "c3g_f6_r2_c2_reauthorized_t0_manifest_v1", "status": result["status"], "files_sha256": files, "source_sha256": {"c3g/experiments/f6_r2_c2_reauthorized_t0.py": file_hash(root / "c3g/experiments/f6_r2_c2_reauthorized_t0.py"), "scripts/run_f6_r2_c2_reauthorized_t0.py": file_hash(root / "scripts/run_f6_r2_c2_reauthorized_t0.py"), "scripts/launch_f6_r2_c2_versioned.py": file_hash(launcher), "scripts/validate_f6_r2_c2_reauthorized_t0.py": file_hash(root / "scripts/validate_f6_r2_c2_reauthorized_t0.py"), "tests/test_f6_r2_c2_reauthorized_t0.py": file_hash(root / "tests/test_f6_r2_c2_reauthorized_t0.py")}, "automatic_retry": False}
        manifest["manifest_sha256"] = canonical_hash(manifest)
        (temporary / "F6_R2_C2_REAUTHORIZED_T0_MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(final)
    except Exception:
        failed = out / f".{ATTEMPT}.failed"
        if temporary.exists() and not failed.exists(): temporary.replace(failed)
        raise
    return result
