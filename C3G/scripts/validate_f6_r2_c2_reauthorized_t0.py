#!/usr/bin/env python3
"""Independent zero-action validator for F6-R2 C2 reauthorized T0.

This validator intentionally imports no C2 runner, aggregator, route builder, or T0
builder. It reconstructs the decisive locks directly from immutable artifacts.
"""

from __future__ import annotations

import hashlib
import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r2_task5_geometry_generalization"
T0_DIR = OUT / "c2_reauthorized_t0_v1"
VALIDATION_NAME = "c2_reauthorized_t0_independent_validation_v1"
RESULT_NAME = "F6_R2_C2_REAUTHORIZED_T0_INDEPENDENT_VALIDATION.json"
ROUTE_NAME = "F6_R2_C2_EXECUTION_ROUTE.json"
OC = "OBJECT_CENTRIC_GEOMETRY_K8"
WORLD = "WORLD_FRAME_GEOMETRY_K8"
BLIND = "MAGNITUDE_MATCHED_BLIND_K8"
RESIDUAL = "OLD_TEMPORAL_RESIDUAL_K8"
FAMILIES = (OC, WORLD, BLIND, RESIDUAL)
DISCOVERY = [31, 26, 9, 19, 18, 28]
CALIBRATION = [27, 15, 38]
LOCKED = [7, 12, 16, 23, 25, 30, 33, 37, 41]
SERVICE_SHA = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"


def h(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def f(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def j(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise TypeError(f"JSON object required: {path}")
    return value


def jl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def th(path: Path) -> tuple[str, int]:
    rows = [{"path": item.relative_to(path).as_posix(), "sha256": f(item)} for item in sorted(path.rglob("*")) if item.is_file()]
    return h(rows), len(rows)


def get(url: str) -> dict[str, Any]:
    if not (url.endswith("/health") or url.endswith("/identity")):
        raise RuntimeError("only health and identity endpoints are permitted")
    with urllib.request.urlopen(url, timeout=10) as response:
        return json.loads(response.read())


def route(metrics: Mapping[str, Mapping[str, float | int]], integrity: bool) -> str:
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


def independent_reuse(mapping: list[dict[str, Any]], family: str) -> list[dict[str, Any]]:
    by = {(row["family_id"], row["canonical_row"], row["candidate_index"]): row for row in mapping}
    rows = []
    for parent in DISCOVERY:
        coordinate = by[(family, parent, 0)]
        for repeat in range(3):
            source_dir = ROOT / "outputs/f6_r1_task5_geometry_expansion/base_branches" / f"row-{parent:02d}" / f"repeat-{repeat}"
            source = j(source_dir / "branch_summary.json")
            rows.append({
                "family_id": family, "canonical_row": parent, "candidate_index": 0, "repeat": repeat,
                "mapping_coordinate_sha256": coordinate["coordinate_sha256"],
                "source_artifact": (source_dir / "branch_summary.json").relative_to(ROOT).as_posix(),
                "source_sha256": f(source_dir / "branch_summary.json"), "source_manifest_sha256": f(source_dir / "branch_manifest.json"),
                "terminal_success": source["terminal_success"], "termination_reason": source["termination_reason"], "service_identity_sha256": source["service_identity_sha256"],
            })
    return rows


def main() -> None:
    final, temporary = OUT / VALIDATION_NAME, OUT / f".{VALIDATION_NAME}.tmp"
    route_path, route_tmp = OUT / ROUTE_NAME, OUT / f".{ROUTE_NAME}.tmp"
    if final.exists() or temporary.exists() or route_path.exists() or route_tmp.exists():
        raise RuntimeError("validation and execution route paths must be fresh")
    evidence_path = T0_DIR / "F6_R2_C2_REAUTHORIZED_T0_EVIDENCE_LOCK.json"
    evidence, manifest = j(evidence_path), j(T0_DIR / "F6_R2_C2_REAUTHORIZED_T0_MANIFEST.json")
    revision_path = OUT / "c2_outcome_blind_protocol_revision_recovery_attempt_2/F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION_RECOVERY_ATTEMPT_2.json"
    prior_path = OUT / "c2_protocol_revision_independent_validation_attempt_2/F6_R2_C2_PROTOCOL_REVISION_RECOVERY_INDEPENDENT_VALIDATION.json"
    reauth_path = OUT / "F6_R2_C2_T0_REAUTHORIZATION_ROUTE.json"
    revision, prior, reauth = j(revision_path), j(prior_path), j(reauth_path)
    mapping, parent_doc = jl(OUT / "candidate_family_mapping.jsonl"), j(OUT / "selected_parent_inventory.json")
    checks: dict[str, bool] = {}
    historical = evidence["historical_sha256"]
    checks["historical_evidence_preserved"] = all(f(OUT / name) == value for name, value in historical.items()) and f(OUT / "F6_R2_PROTOCOL.json") == "a8972b14005f0c982fd38e7bfc0c0f6b52f58642287c13f2c669afd9443d118e"
    checks["t0_bundle_manifest_and_self_hash_exact"] = manifest["manifest_sha256"] == h({k: v for k, v in manifest.items() if k != "manifest_sha256"}) and all(f(T0_DIR / name) == value for name, value in manifest["files_sha256"].items()) and evidence["evidence_lock_sha256"] == h({k: v for k, v in evidence.items() if k != "evidence_lock_sha256"})
    checks["protocol_authority_exact"] = evidence["authority_sha256"] == {"recovery_revision": f(revision_path), "independent_validation": f(prior_path), "reauthorization_route": f(reauth_path)} and reauth["status"] == "F6_R2_C2_T0_REAUTHORIZED_NOT_RUN"
    checks["revision_attempt_2_exact"] = f(revision_path) == "c6e1aa6e12c9552d00fc0ba7d1373db86269797fca201e1c1e42ab720c852f5b" and revision["revision_sha256"] == h({k: v for k, v in revision.items() if k != "revision_sha256"})
    checks["prior_independent_validation_17_of_17_exact"] = f(prior_path) == "c176791fce24ed9f6b7cec6185f511762b3dfa2f66369313e0ef0691f10bbdcf" and prior["status"] == "F6_R2_C2_PROTOCOL_REVISION_RECOVERY_INDEPENDENT_VALIDATION_PASS" and prior["passed_check_count"] == prior["total_check_count"] == 17
    truth = revision["discovery_gate"]["truth_table"]
    actual_routes = [route(row["metrics"], row["integrity_pass"]) for row in truth]
    checks["seven_routes_independently_reachable"] = actual_routes == revision["discovery_gate"]["route_precedence"] == [row["expected_route"] for row in truth] and len(set(actual_routes)) == 7
    checks["structured_route_requires_world"] = revision["discovery_gate"]["structured_geometry_not_oc_unique"]["eligible_families"] == [WORLD]
    checks["numeric_thresholds_unchanged"] = revision["recovery"]["numeric_threshold_changes"] == 0 and prior["checks"]["numeric_threshold_changes_zero"] is True
    checks["c1_tree_exact"] = th(OUT / "branches") == ("4d5190162066756aea35a23aaf5aac58eefe6a5d6c725ceed2cddbd2295fc40a", 1152) and evidence["c1_input_lock"]["family_metrics"][OC]["stable_successful_pairs"] == 24 and evidence["c1_input_lock"]["family_metrics"][BLIND]["stable_successful_pairs"] == 10
    split = {name: [row["canonical_row"] for row in parent_doc["rows"] if row["split"] == name] for name in ("discovery", "calibration")}
    checks["parent_split_exact"] = split == {"discovery": DISCOVERY, "calibration": CALIBRATION} and not (set(DISCOVERY) & set(CALIBRATION) or set(DISCOVERY) & set(LOCKED) or set(CALIBRATION) & set(LOCKED))
    expected = {(parent, family, candidate) for parent in DISCOVERY + CALIBRATION for family in FAMILIES for candidate in range(8)}
    checks["candidate_mapping_exact"] = f(OUT / "candidate_family_mapping.jsonl") == "1aebc276dd94331d82983d56373b68fb6b36e222d20b112380d104f06b8a277d" and {(row["canonical_row"], row["family_id"], row["candidate_index"]) for row in mapping} == expected
    checks["world_inventory_144_126_18"] = evidence["workload_inventory"][WORLD]["formal_branches"] == 144 and evidence["workload_inventory"][WORLD]["new_simulator_branches"] == 126 and evidence["workload_inventory"][WORLD]["reuse_branches"] == 18 and evidence["workload_inventory"][WORLD]["reuse_inventory"] == independent_reuse(mapping, WORLD)
    checks["residual_inventory_144_126_18"] = evidence["workload_inventory"][RESIDUAL]["formal_branches"] == 144 and evidence["workload_inventory"][RESIDUAL]["new_simulator_branches"] == 126 and evidence["workload_inventory"][RESIDUAL]["reuse_branches"] == 18 and evidence["workload_inventory"][RESIDUAL]["reuse_inventory"] == independent_reuse(mapping, RESIDUAL)
    forbidden = ("c2_world_branch_rows.jsonl", "c2_world_completion.json", "c2_residual_branch_rows.jsonl", "c2_residual_completion.json", "discovery_aggregate.json", "d_calibration_branch_rows.jsonl", "calibration_aggregate.json")
    checks["formal_output_paths_fresh"] = not any((OUT / name).exists() for name in forbidden) and not any((OUT / f"branches/{slug}").exists() for slug in ("world", "residual", "locked"))
    registration = j(ROOT / "configs/external_policy_identity.json")
    health, identity = get(registration["base_url"] + registration["health_path"]), get(registration["base_url"] + registration["identity_path"])
    checks["service_identity_exact"] = health.get("status") == "healthy" and health.get("policy_loaded") is True and health.get("policy_protocol_version") == "c3g_frozen_policy_v3" and health.get("service_started_by_c3g") is False and h(identity) == registration["identity_response_sha256"] == SERVICE_SHA and identity == registration["expected_identity"]
    checks["cpu_only_environment_exact"] = {key: os.environ.get(key) for key in ("CUDA_VISIBLE_DEVICES", "C3G_DEVICE", "OMP_NUM_THREADS", "MKL_NUM_THREADS")} == {"CUDA_VISIBLE_DEVICES": "", "C3G_DEVICE": "cpu", "OMP_NUM_THREADS": "4", "MKL_NUM_THREADS": "4"}
    boundaries = evidence["execution_boundaries"]
    checks["provider_actions_zero"] = boundaries["provider_inference_requests"] == 0 and evidence["service_preflight"]["provider_actions_called"] == 0
    checks["simulator_execution_zero"] = boundaries["simulator_resets"] == boundaries["environment_steps"] == boundaries["world_formal_executed"] == boundaries["residual_formal_executed"] == 0
    checks["calibration_zero"] = boundaries["calibration_branches"] == 0
    checks["locked_geometry_zero"] = boundaries["locked_geometry_branches"] == 0
    checks["critic_selector_and_tuning_zero"] = boundaries["critic_training_runs"] == boundaries["selector_training_runs"] == boundaries["generator_tuning_runs"] == 0
    checks["launcher_contract_and_non_invocation"] = evidence["launcher_preflight"]["invoked_in_t0"] is False and evidence["launcher_preflight"]["future_execution_order"] == [WORLD, RESIDUAL] and evidence["checks"]["launcher_audit_contract_complete"] is True
    passed = all(checks.values())
    result = {
        "schema_version": "c3g_f6_r2_c2_reauthorized_t0_independent_validation_v1",
        "status": "F6_R2_C2_REAUTHORIZED_T0_INDEPENDENT_VALIDATION_PASS" if passed else "F6_R2_C2_REAUTHORIZED_T0_INDEPENDENT_VALIDATION_FAIL",
        "created_at_utc": datetime.now(timezone.utc).isoformat(), "checks": checks,
        "passed_check_count": sum(checks.values()), "total_check_count": len(checks),
        "validator_imports_future_c2_runner_aggregation_or_route_builder": False,
        "validated_evidence_sha256": f(evidence_path), "execution_boundaries": boundaries, "automatic_retry": False,
    }
    result["validation_sha256"] = h(result)
    temporary.mkdir(parents=True)
    try:
        (temporary / RESULT_NAME).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (temporary / "F6_R2_C2_REAUTHORIZED_T0_INDEPENDENT_VALIDATION.md").write_text(f"# F6-R2-C2 reauthorized T0 independent validation\n\nStatus: `{result['status']}`. Checks: {result['passed_check_count']}/{result['total_check_count']}. No simulator, provider action, calibration, locked geometry, Critic, or Selector execution occurred.\n", encoding="utf-8")
        files = {path.name: f(path) for path in sorted(temporary.iterdir())}
        validation_manifest = {"schema_version": "c3g_f6_r2_c2_reauthorized_t0_validation_manifest_v1", "status": result["status"], "files_sha256": files, "validator_source_sha256": f(Path(__file__)), "automatic_retry": False}
        validation_manifest["manifest_sha256"] = h(validation_manifest)
        (temporary / "F6_R2_C2_REAUTHORIZED_T0_VALIDATION_MANIFEST.json").write_text(json.dumps(validation_manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(final)
    except Exception:
        failed = OUT / f".{VALIDATION_NAME}.failed"
        if temporary.exists() and not failed.exists(): temporary.replace(failed)
        raise
    if not passed:
        print(result["status"], result["passed_check_count"], result["total_check_count"])
        raise SystemExit(1)
    execution_route = {
        "schema_version": "c3g_f6_r2_c2_execution_route_v1", "status": "F6_R2_C2_WORLD_RESIDUAL_AUTHORIZED_NOT_RUN",
        "t0": "PASS", "world_formal_workload": "AUTHORIZED_NOT_RUN", "old_residual_formal_workload": "AUTHORIZED_NOT_RUN",
        "execution_order": [WORLD, RESIDUAL], "calibration": "NOT_AUTHORIZED_PENDING_DISCOVERY_ROUTE", "locked_geometry": "NOT_AUTHORIZED", "critic": "NOT_AUTHORIZED", "selector": "NOT_AUTHORIZED",
        "t0_evidence": evidence_path.relative_to(ROOT).as_posix(), "t0_evidence_sha256": f(evidence_path),
        "independent_validation": (final / RESULT_NAME).relative_to(ROOT).as_posix(), "independent_validation_sha256": f(final / RESULT_NAME),
        "execution_boundaries": boundaries, "automatic_retry": False,
    }
    execution_route["route_sha256"] = h(execution_route)
    route_tmp.write_text(json.dumps(execution_route, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    route_tmp.replace(route_path)
    print(result["status"], result["passed_check_count"], result["total_check_count"], execution_route["status"])


if __name__ == "__main__":
    main()
