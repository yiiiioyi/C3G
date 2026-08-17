#!/usr/bin/env python3
"""Final independent validator for every F6-R1 invariant and formal artifact."""

from __future__ import annotations

import hashlib
import inspect
import json
import math
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import torch


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs/f6_r1_task5_geometry_expansion"
INIT = Path("/home/yixiuhong/c3g_benchmarks/LIBERO-PRO-DATA/init_files/libero_spatial_swap/pick_up_the_black_bowl_on_the_ramekin_and_place_it_on_the_plate.pruned_init")
SERVICE = "ad2269205a3ee48f361b9581ea08f56eeef9c502bd30b85241dab22da9b3ee64"
TASK = "0c63b5ce16374ff83d2b46f9a06e4406cfb1386927e6288f514e878d80c23dd0"
WORKSPACE = (-0.42, 0.21, -0.28, 0.33)


def chash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def fhash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024): digest.update(chunk)
    return digest.hexdigest()


def ahash(value: Any) -> str:
    array = np.ascontiguousarray(np.asarray(value)); digest = hashlib.sha256()
    digest.update(array.dtype.str.encode("ascii")); digest.update(str(array.shape).encode("ascii")); digest.update(array.tobytes())
    return digest.hexdigest()


def j(name: str) -> Any:
    return json.loads((OUT / name).read_text())


def jl(name: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in (OUT / name).read_text().splitlines() if line.strip()]


def rounded(value: Any) -> Any:
    result = np.round(np.asarray(value, dtype=np.float64), 6)
    return float(result) if result.ndim == 0 else result.tolist()


def margins(position: np.ndarray) -> dict[str, float]:
    xmin, xmax, ymin, ymax = WORKSPACE; x, y = float(position[0]), float(position[1])
    result = {"to_x_min_m": x-xmin, "to_x_max_m": xmax-x, "to_y_min_m": y-ymin, "to_y_max_m": ymax-y}
    result["minimum_signed_margin_m"] = min(result.values()); return result


def fingerprint(record: dict[str, Any]) -> tuple[str, tuple[float, float, float]]:
    bowl, ramekin, plate, eef = (np.asarray(record[key], dtype=np.float64) for key in ("T_world_bowl", "T_world_ramekin", "T_world_plate", "T_world_eef"))
    source = (bowl[:3, 3] + ramekin[:3, 3]) / 2; target = plate[:3, 3]; translation = target-source
    sm, tm, em = margins(source), margins(target), margins(eef[:3, 3])
    representation = {
        "source_assembly_center_xyz_m": rounded(source), "target_center_xyz_m": rounded(target),
        "source_to_target_translation_xyz_m": rounded(translation), "source_to_target_xy_distance_m": rounded(np.linalg.norm(translation[:2])),
        "source_to_target_height_relation_m": rounded(translation[2]), "T_bowl_ramekin": rounded(np.linalg.inv(bowl)@ramekin),
        "T_eef_bowl": rounded(np.linalg.inv(eef)@bowl), "T_eef_plate": rounded(np.linalg.inv(eef)@plate),
        "workspace_margins": {"source_assembly": {k: rounded(v) for k,v in sm.items()}, "target": {k: rounded(v) for k,v in tm.items()}, "eef": {k: rounded(v) for k,v in em.items()}},
    }
    metrics = (float(np.linalg.norm(translation[:2])), float(np.linalg.norm(eef[:3,3]-bowl[:3,3])), float(min(sm["minimum_signed_margin_m"],tm["minimum_signed_margin_m"],em["minimum_signed_margin_m"])))
    return chash(representation), metrics


def rotation_distance(a: np.ndarray, b: np.ndarray) -> float:
    relative=a[:3,:3].T@b[:3,:3]; return math.acos(float(np.clip((np.trace(relative)-1)/2,-1,1)))


def transform_valid(value: Any) -> bool:
    t=np.asarray(value,dtype=np.float64); r=t[:3,:3]
    return bool(t.shape==(4,4) and np.isfinite(t).all() and np.allclose(t[3],[0,0,0,1],atol=1e-9,rtol=0) and np.allclose(r.T@r,np.eye(3),atol=1e-6,rtol=0) and abs(float(np.linalg.det(r))-1)<=1e-6)


def mechanism(success: bool, termination: str, contact: bool, stable: bool, lost: bool, lift: bool) -> str | None:
    if success: return None
    if not contact: return "NO_CONTACT"
    if not stable: return "FAILED_GRASP"
    if lost and not lift: return "POLICY_REVERSION"
    if termination=="TIME_LIMIT" and (stable or lift): return "TIME_LIMIT_AFTER_PARTIAL_PROGRESS"
    return "OTHER"


def first_true(t: np.ndarray, values: np.ndarray) -> int | None:
    indices=np.flatnonzero(values); return None if not len(indices) else int(t[int(indices[0])])


def stable_onset(t: np.ndarray, values: np.ndarray) -> int | None:
    for index in range(2,len(values)):
        if bool(values[index-2]) and bool(values[index-1]) and bool(values[index]): return int(t[index-2])
    return None


def main() -> None:
    required = {
        "canonical_init_inventory.jsonl", "historical_used_rows.json", "geometry_fingerprint_rows.jsonl",
        "geometry_duplicate_groups.json", "geometry_bin_protocol.json", "geometry_bin_assignments.jsonl",
        "preregistered_split.json", "preregistered_split_manifest.json", "base_screen_branch_rows.jsonl",
        "base_screen_state_summary.json", "stable_success_geometry_inventory.json", "stable_failure_geometry_inventory.json",
        "recoverable_failure_readiness.json", "teacher_readiness.json", "geometry_expansion_gate.json",
        "F6_R1_REPORT.json", "F6_R1_REPORT.md", "F6_R1_MANIFEST.json", "F6_R1_EXECUTION.log",
    }
    checks: dict[str,bool] = {"all_required_pre_validation_artifacts_present": all((OUT/name).is_file() for name in required)}
    inventory={row["canonical_row"]:row for row in jl("canonical_init_inventory.jsonl")}; geometries={row["canonical_row"]:row for row in jl("geometry_fingerprint_rows.jsonl")}
    groups=j("geometry_duplicate_groups.json"); bins=j("geometry_bin_protocol.json"); assignments={row["canonical_row"]:row for row in jl("geometry_bin_assignments.jsonl")}
    split=j("preregistered_split.json"); prereg=j("preregistered_split_manifest.json"); branches=jl("base_screen_branch_rows.jsonl"); summary=j("base_screen_state_summary.json")
    success_doc=j("stable_success_geometry_inventory.json"); failure_doc=j("stable_failure_geometry_inventory.json"); readiness=j("recoverable_failure_readiness.json"); teachers=j("teacher_readiness.json")
    gate=j("geometry_expansion_gate.json"); report=j("F6_R1_REPORT.json"); manifest=j("F6_R1_MANIFEST.json")
    kwargs={"map_location":"cpu"}
    if "weights_only" in inspect.signature(torch.load).parameters: kwargs["weights_only"]=False
    table=np.asarray(torch.load(INIT,**kwargs))  # nosec B614: pinned authoritative benchmark file
    checks["canonical_init_inventory_complete"] = tuple(table.shape)==(50,92) and sorted(inventory)==list(range(50)) and all(inventory[i]["initial_state_array_identity_sha256"]==ahash(table[i]) for i in range(50))
    historical=j("historical_used_rows.json")
    checks["historical_rows_preserved"] = historical["rows"]==list(range(6)) and all(inventory[i]["history_status"]=="HISTORICAL_USED_REFERENCE" for i in range(6)) and all(inventory[i]["history_status"]=="UNUSED_CANONICAL_INIT_STATE" for i in range(6,50))
    recomputed={i:fingerprint(inventory[i]) for i in range(50)}
    checks["geometry_fingerprints_recomputed"] = all(recomputed[i][0]==geometries[i]["state_geometry_fingerprint"]==geometries[i]["geometry_fingerprint"] for i in range(50))
    all_unique=True
    for a in range(50):
        for b in range(a+1,50):
            close=True
            for key in ("T_world_bowl","T_world_ramekin","T_world_plate","T_world_eef"):
                x,y=np.asarray(inventory[a][key]),np.asarray(inventory[b][key])
                close &= np.linalg.norm(x[:3,3]-y[:3,3])<=1e-4 and rotation_distance(x,y)<=1e-4
            all_unique &= not close
    checks["duplicate_grouping_recomputed"] = all_unique and groups["unique_group_count"]==50 and groups["unique_unused_group_count"]==44 and all(group["member_count"]==1 for group in groups["groups"])
    unused=list(range(6,50)); order=sorted(unused,key=lambda i:(recomputed[i][1][0],recomputed[i][1][1],-recomputed[i][1][2],geometries[i]["geometry_fingerprint"]))
    expected_bins={row:("NEAR_GEOMETRY" if rank<15 else "MID_GEOMETRY" if rank<30 else "FAR_GEOMETRY") for rank,row in enumerate(order)}
    checks["geometry_bin_boundaries_and_assignments_recomputed"] = bins["near_end_exclusive"]==15 and bins["mid_end_exclusive"]==30 and all(assignments[row]["geometry_bin"]==expected_bins[row] for row in unused)
    fps=sorted(geometries[i]["geometry_fingerprint"] for i in unused); expected_split={"discovery":fps[:26],"calibration":fps[26:35],"locked_geometry_test":fps[35:]}
    checks["split_fixed_no_leakage_recomputed"] = split["geometry_fingerprints"]==expected_split and len(set(sum(expected_split.values(),[])))==44
    log=(OUT/"F6_R1_EXECUTION.log").read_text()
    checks["bin_and_split_fixed_before_base_outcomes"] = prereg["zero_execution_counts"]["base_rollouts"]==0 and log.index("completed_at_utc=") < log.index("base_screen_started_at_utc=") and all(fhash(OUT/name)==value for name,value in prereg["files_sha256"].items())
    checks["base_branch_count_exact"] = len(branches)==105 and len({row["branch_id"] for row in branches})==105
    by_state=defaultdict(list)
    for branch in branches: by_state[branch["canonical_row"]].append(branch)
    for values in by_state.values(): values.sort(key=lambda x:x["repeat_index"])
    checks["repeat_outcomes_and_stable_classification_recomputed"] = len(by_state)==35 and all([v["repeat_index"] for v in values]==[0,1,2] and len({v["terminal_success"] for v in values})==1 for values in by_state.values()) and summary["counts"]=={"stable_success":18,"stable_failure":17,"unstable":0,"stable_recoverable_failure":13}
    raw_classification=True; identity_terminal=True; recomputed_mechanisms=Counter()
    for branch in branches:
        path=OUT/"base_branches"/f"row-{branch['canonical_row']:02d}"/f"repeat-{branch['repeat_index']}"/"step_evidence.npz"
        with np.load(path,allow_pickle=False) as data:
            t=np.asarray(data["environment_timestep"]); contact=np.asarray(data["object_contact"],dtype=bool); grasp=np.asarray(data["bilateral_grasp"],dtype=bool); lift=np.asarray(data["lift"],dtype=bool); success=np.asarray(data["task_success"],dtype=bool)
            onset=stable_onset(t,grasp); lost=bool(onset is not None and np.any((t>onset+1)&~grasp)); label=mechanism(branch["terminal_success"],branch["termination_reason"],bool(np.any(contact)),onset is not None,lost,bool(np.any(lift)))
            raw_classification &= label==branch["failure_mechanism"] and first_true(t,contact)==branch["first_object_attributed_contact_timestep"] and onset==branch["stable_grasp_evidence"]["onset_timestep"] and first_true(t,lift)==branch["lift_evidence"]["onset_timestep"]
            identity_terminal &= bool(success[-1])==branch["terminal_success"] and int(t[-1])==branch["terminal_timestep"]
        if label: recomputed_mechanisms[label]+=1
        identity_terminal &= branch["service_identity_sha256"]==SERVICE and branch["task_definition_identity_sha256"]==TASK and branch["provider_calls_after_terminal"]==0 and branch["post_terminal_step_attempts"]==0 and branch["automatic_retry"] is False
    checks["failure_mechanisms_recomputed"] = raw_classification and recomputed_mechanisms==Counter({"NO_CONTACT":30,"TIME_LIMIT_AFTER_PARTIAL_PROGRESS":12,"POLICY_REVERSION":6,"FAILED_GRASP":3})
    checks["environment_service_and_terminal_identity_exact"] = identity_terminal and len({row["environment_contract_identity_sha256"] for row in branches})==1
    stable_success_rows=sorted(row for row,values in by_state.items() if values[0]["terminal_success"]); stable_failure_rows=sorted(set(by_state)-set(stable_success_rows))
    checks["stable_success_and_failure_inventories_exact"] = success_doc["count"]==18 and sorted(row["canonical_row"] for row in success_doc["rows"])==stable_success_rows and failure_doc["count"]==17 and sorted(row["canonical_row"] for row in failure_doc["rows"])==stable_failure_rows and failure_doc["failure_mechanism_counts"]=={"FAILED_GRASP":1,"NO_CONTACT":10,"POLICY_REVERSION":2,"TIME_LIMIT_AFTER_PARTIAL_PROGRESS":4}
    recoverable_rows=sorted(row for row,values in by_state.items() if not values[0]["terminal_success"] and all(v["recoverable_failure_readiness"]["recoverable_approach_contact_grasp_failure"] for v in values))
    checks["recoverable_failure_readiness_exact"] = readiness["stable_recoverable_failure_count"]==13 and sorted(row["canonical_row"] for row in readiness["rows"] if row["future_ocbs_parent_source_ready"])==recoverable_rows and readiness["candidate_parent_selection_performed"] is False and readiness["generator_executed"] is False
    teacher_valid=True
    for row in teachers["rows"]:
        teacher_valid &= row["canonical_row"] in stable_success_rows and all(row["checks"].values()) and all(transform_valid(inventory[row["canonical_row"]][key]) for key in ("T_world_bowl","T_world_ramekin","T_world_plate","T_world_eef"))
    checks["teacher_readiness_exact_without_recollection"] = teachers["stable_success_count"]==teachers["future_teacher_ready_count"]==18 and teachers["teacher_trajectory_recollection_performed"] is False and teacher_valid
    bin_counts=defaultdict(Counter); split_counts=defaultdict(Counter)
    for row,values in by_state.items():
        outcome="success" if values[0]["terminal_success"] else "failure"; bin_counts[values[0]["geometry_bin"]][outcome]+=1; split_counts[values[0]["split"]][outcome]+=1
    expected_bin={"FAR_GEOMETRY":{"failure":8,"success":4},"MID_GEOMETRY":{"failure":7,"success":5},"NEAR_GEOMETRY":{"failure":2,"success":9}}
    expected_split_counts={"calibration":{"failure":4,"success":5},"discovery":{"failure":13,"success":13}}
    checks["geometry_expansion_hard_gate_recomputed"] = gate["status"]=="F6_R1_TASK5_GEOMETRY_EXPANSION_PASS" and gate["all_hard_gates_pass"] and all(gate["checks"].values()) and gate["metrics"]["geometry_bin_outcomes"]==expected_bin and gate["metrics"]["split_outcomes"]==expected_split_counts and gate["metrics"]["stable_recoverable_failure_geometries"]==13 and gate["metrics"]["locked_geometry_test_unique_geometries"]==9
    checks["environment_contract_drift_false"] = gate["environment_contract_drift"] is False and report["environment_contract_drift"] is False
    checks["automatic_retry_and_forbidden_counts_zero"] = report["automatic_retry"] is False and all(v==0 for v in gate["zero_execution_counts"].values()) and gate["f6_r2_executed"] is False and report["locked_geometry_test_executed"] is False
    checks["final_route_stops_before_f6_r2"] = report["status"]=="F6_R1_TASK5_GEOMETRY_EXPANSION_PASS" and report["next_route"]=="F6_R2_TASK5_GEOMETRY_GENERALIZATION_AUTHORIZED_NOT_RUN" and report["f6_r2_executed"] is False
    checks["manifest_canonical_and_all_registered_hashes_exact"] = chash({k:v for k,v in manifest.items() if k!="manifest_sha256"})==manifest["manifest_sha256"] and all(fhash(OUT/name)==value for name,value in manifest["files_sha256"].items()) and manifest["branch_manifest_count"]==105 and all(fhash(OUT/name)==value for name,value in manifest["branch_manifest_files_sha256"].items())
    branch_bundles=True
    for name in manifest["branch_manifest_files_sha256"]:
        mp=OUT/name; bm=json.loads(mp.read_text()); branch_bundles &= chash({k:v for k,v in bm.items() if k!="manifest_sha256"})==bm["manifest_sha256"] and all(fhash(mp.parent/file)==value for file,value in bm["files_sha256"].items())
    checks["all_branch_bundle_sha256_exact"] = branch_bundles
    source_paths={"C3G_OCBS_METHOD_LOCK.json":ROOT/"C3G_OCBS_METHOD_LOCK.json","F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json":ROOT/"F2_R2_OBSERVABILITY_CANDIDATE_TRUTH_PROTOCOL.json","F5_TASK5_FAMILY_MANIFEST.json":ROOT/"outputs/f5_task5_generator_family_evaluation/F5_TASK5_FAMILY_MANIFEST.json","F6_MULTITASK_SELECTION_BLOCKED.json":ROOT/"F6_MULTITASK_SELECTION_BLOCKED.json"}
    checks["historical_f5_f6_source_hashes_preserved"] = all(fhash(path)==manifest["preserved_source_sha256"][name] for name,path in source_paths.items())
    checks["all_checks_pass"] = all(checks.values())
    result={
        "schema_version":"c3g_f6_r1_final_independent_validation_v1","created_at_utc":datetime.now(timezone.utc).isoformat(),
        "status":"F6_R1_INDEPENDENT_VALIDATION_PASS" if checks["all_checks_pass"] else "F6_R1_INDEPENDENT_VALIDATION_FAIL",
        "validator_imports_builder_runner_or_aggregation":False,"checks":checks,
        "passed_check_count":sum(checks.values()),"total_check_count":len(checks),
        "validated_route":report["status"],"validation_sha256_policy":"hash of this object excluding validation_sha256",
    }
    result["validation_sha256"]=chash(result)
    (OUT/"F6_R1_INDEPENDENT_VALIDATION.json").write_text(json.dumps(result,indent=2,sort_keys=True)+"\n")
    print(result["status"],result["passed_check_count"],result["total_check_count"])
    if not checks["all_checks_pass"]:
        print([key for key,value in checks.items() if not value]); raise SystemExit(1)


if __name__=="__main__": main()
