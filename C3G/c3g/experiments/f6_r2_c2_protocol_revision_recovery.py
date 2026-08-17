"""Single authorized recovery for the F6-R2 C2 outcome-blind protocol revision."""

from __future__ import annotations

import copy
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from c3g.utils.hashing import sha256_file, sha256_json


OUT_NAME = "f6_r2_task5_geometry_generalization"
SOURCE_REVISION = "c2_outcome_blind_protocol_revision_v1"
RECOVERY_REVISION = "c2_outcome_blind_protocol_revision_recovery_attempt_2"
OC = "OBJECT_CENTRIC_GEOMETRY_K8"
WORLD = "WORLD_FRAME_GEOMETRY_K8"
BLIND = "MAGNITUDE_MATCHED_BLIND_K8"
RESIDUAL = "OLD_TEMPORAL_RESIDUAL_K8"
FAMILIES = (OC, WORLD, BLIND, RESIDUAL)


class RecoveryError(RuntimeError):
    pass


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise RecoveryError(f"JSON object required: {path}")
    return value


def _source_hashes(root: Path) -> dict[str, str]:
    paths = (
        "c3g/experiments/f6_r2_c2_protocol_revision_recovery.py",
        "scripts/run_f6_r2_c2_protocol_revision_recovery_attempt_2.py",
        "scripts/validate_f6_r2_c2_protocol_revision_recovery_attempt_2.py",
        "tests/test_f6_r2_c2_protocol_revision_recovery.py",
    )
    return {name: sha256_file(root / name) for name in paths}


def recovery_route(metrics: Mapping[str, Mapping[str, float | int]], integrity: bool) -> str:
    if not integrity:
        return "F6_R2_C2_PIPELINE_VALIDATION_FAIL"
    oc, world, blind, residual = (metrics[name] for name in FAMILIES)
    if residual["stable_rescue_geometries"] >= oc["stable_rescue_geometries"] and residual["stable_successful_pairs"] >= oc["stable_successful_pairs"]:
        return "F6_R2_C2_GENERATOR_REVISION_REQUIRED_RESIDUAL_PARITY_OR_STRONGER"
    if blind["stable_rescue_geometries"] == oc["stable_rescue_geometries"] and abs(blind["stable_successful_pairs"] - oc["stable_successful_pairs"]) <= 2:
        return "F6_R2_C2_GENERIC_PERTURBATION_EXPLANATION"
    if oc["opportunity_at_8"] < 0.25 or oc["stable_rescue_geometries"] < 2:
        return "F6_R2_C2_LOW_OPPORTUNITY_STOP"
    if (
        oc["opportunity_at_8"] >= 0.25 and oc["stable_rescue_geometries"] >= 3
        and oc["stable_rescue_geometries"] - blind["stable_rescue_geometries"] >= 1
        and oc["stable_successful_pairs"] - blind["stable_successful_pairs"] >= 3
        and (oc["stable_rescue_geometries"] - world["stable_rescue_geometries"] >= 1 or oc["stable_successful_pairs"] - world["stable_successful_pairs"] >= 2)
    ):
        return "F6_R2_C2_OBJECT_CENTRIC_DISCOVERY_PASS"
    if world["opportunity_at_8"] >= 0.25 and world["stable_rescue_geometries"] >= 2:
        return "F6_R2_C2_STRUCTURED_GEOMETRY_NOT_OC_UNIQUE"
    return "F6_R2_C2_SCIENTIFIC_GATE_FAIL"


def build(root: Path) -> dict[str, Any]:
    root = root.resolve()
    output = root / "outputs" / OUT_NAME
    source_dir = output / SOURCE_REVISION
    final = output / RECOVERY_REVISION
    temporary = output / f".{RECOVERY_REVISION}.tmp"
    if final.exists() or temporary.exists():
        raise RecoveryError("recovery revision path is not fresh")
    source_path = source_dir / "F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION.json"
    source = _json(source_path)
    failure_path = output / "F6_R2_C2_PROTOCOL_REVISION_VALIDATION_FAILURE.json"
    failure = _json(failure_path)
    if sha256_file(source_path) != "ffbc965aafd07674cd9af7bfa079bc4463c516d910794b1e2838c4afe35937f4":
        raise RecoveryError("attempt-1 revision drift")
    if sha256_file(failure_path) != "d556af5a69de3520730cdcfd8d64f41a9fb287e704373a888db987846dd96544" or failure["failed_check"] != "independent_truth_table_recompute":
        raise RecoveryError("attempt-1 failure disposition drift")
    if any((output / name).exists() for name in ("c2_world_branch_rows.jsonl", "c2_residual_branch_rows.jsonl", "discovery_aggregate.json", "d_calibration_branch_rows.jsonl", "calibration_aggregate.json", "F6_R2_C2_T0_REAUTHORIZATION_ROUTE.json")):
        raise RecoveryError("recovery must remain outcome-blind and pre-reauthorization")
    recovered = copy.deepcopy(source)
    recovered.pop("revision_sha256")
    recovered["schema_version"] = "c3g_f6_r2_c2_outcome_blind_protocol_revision_recovery_v2"
    recovered["task_id"] = "F6-R2-C2-PR-R2"
    recovered["status"] = "F6_R2_C2_PROTOCOL_REVISION_RECOVERY_ATTEMPT_2_READY_VALIDATION_PENDING"
    recovered["created_at_utc"] = datetime.now(timezone.utc).isoformat()
    recovered["recovery"] = {
        "attempt_index": 2,
        "authorized_once": True,
        "automatic_retry": False,
        "source_revision_sha256": sha256_file(source_path),
        "source_validation_failure_sha256": sha256_file(failure_path),
        "only_scientific_logic_delta": "STRUCTURED_GEOMETRY_NOT_OC_UNIQUE requires WORLD_FRAME_GEOMETRY_K8 to meet the unchanged structured minimums; OC alone no longer makes SCIENTIFIC_GATE_FAIL unreachable.",
        "numeric_threshold_changes": 0,
    }
    recovered["discovery_gate"]["structured_geometry_not_oc_unique"]["eligible_families"] = [WORLD]
    recovered["discovery_gate"]["structured_geometry_not_oc_unique"]["trigger_semantics"] = "WORLD_FRAME_GEOMETRY_K8 must independently meet both unchanged structured minimums"
    recovered["source_sha256"] = _source_hashes(root)
    recovered["revision_sha256"] = sha256_json(recovered)
    temporary.mkdir(parents=True)
    try:
        revision_name = "F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION_RECOVERY_ATTEMPT_2.json"
        (temporary / revision_name).write_text(json.dumps(recovered, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (temporary / "F6_R2_C2_OUTCOME_BLIND_PROTOCOL_REVISION_RECOVERY_ATTEMPT_2.md").write_text(
            "# F6-R2 C2 protocol-revision recovery attempt 2\n\n"
            "The only gate-logic change makes `STRUCTURED_GEOMETRY_NOT_OC_UNIQUE` require World-frame evidence at the existing thresholds. All numeric thresholds, inventories, metrics, calibration rules, and claim boundaries are unchanged. No outcome artifact was read.\n",
            encoding="utf-8",
        )
        files = {path.name: sha256_file(path) for path in sorted(temporary.iterdir())}
        manifest = {"schema_version": "c3g_f6_r2_c2_protocol_revision_recovery_manifest_v1", "status": recovered["status"], "files_sha256": files, "source_sha256": recovered["source_sha256"], "automatic_retry": False}
        manifest["manifest_sha256"] = sha256_json(manifest)
        (temporary / "F6_R2_C2_PROTOCOL_REVISION_RECOVERY_MANIFEST.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        temporary.replace(final)
    except Exception:
        failed = output / f".{RECOVERY_REVISION}.failed"
        if temporary.exists() and not failed.exists():
            temporary.replace(failed)
        raise
    return recovered
